"""
db.py
-----
Read-only database access. This module NEVER writes to the database --
every function here only ever runs SELECT statements.

Contains the detection query validated manually in pgAdmin
(error-14 based risk classification for Dhaara Smart + Dhaara Connect
devices), updated to include heartbeat monitoring, RSSI checks, 
and 2.5-year predictive surveillance based on deployment dates.
"""

import logging
from typing import Dict, List

import psycopg2
import psycopg2.extras

from config import (
    DBConfig,
    ERROR_LOOKBACK_DAYS,
    ONGOING_WINDOW_DAYS,
    DEVICE_TYPES_IN_SCOPE,
    SILENT_THRESHOLD_HOURS,
    POOR_RSSI_THRESHOLD,
)

logger = logging.getLogger("battery_dashboard.db")


class DatabaseError(Exception):
    """Raised when the database can't be reached or a query fails, so
    the app can show a clear message instead of crashing."""


def get_connection(cfg: DBConfig):
    try:
        return psycopg2.connect(
            host=cfg.host,
            port=cfg.port,
            dbname=cfg.database,
            user=cfg.user,
            password=cfg.password,
            connect_timeout=10,
        )
    except psycopg2.OperationalError as e:
        raise DatabaseError(
            f"Could not connect to the database at {cfg.host}:{cfg.port}/{cfg.database}. "
            f"Check that your .env credentials are correct and that this network can "
            f"reach the database host. Original error: {e}"
        ) from e


_BATTERY_RISK_QUERY = """
WITH raw_devices AS (
    SELECT 
        bd.serial_number, 
        LOWER(bd.serial_number) AS serial_number_lc, 
        bd.type,
        TRIM(SPLIT_PART(pr.date_of_installation, ',', 1)) AS raw_install,
        TRIM(SPLIT_PART(pr.date_of_dispatch, ',', 1)) AS raw_dispatch
    FROM backend_device bd
    LEFT JOIN products pr ON LOWER(pr.device_id) = LOWER(bd.serial_number)
    WHERE bd.type = ANY(%(device_types)s)
      AND bd.is_active = TRUE
),
scoped_devices AS (
    SELECT 
        serial_number, 
        serial_number_lc, 
        type,
        CASE 
            WHEN raw_install = 'N/A' OR raw_install IS NULL OR raw_install = '' THEN NULL
            WHEN raw_install LIKE '%%/%%' THEN TO_DATE(raw_install, 'DD/MM/YYYY')
            WHEN raw_install LIKE '%%-%%' THEN TO_DATE(raw_install, 'YYYY-MM-DD')
            ELSE NULL
        END AS clean_install_date,
        
        CASE 
            WHEN raw_dispatch = 'N/A' OR raw_dispatch IS NULL OR raw_dispatch = '' THEN NULL
            WHEN raw_dispatch LIKE '%%/%%' THEN TO_DATE(raw_dispatch, 'DD/MM/YYYY')
            WHEN raw_dispatch LIKE '%%-%%' THEN TO_DATE(raw_dispatch, 'YYYY-MM-DD')
            ELSE NULL
        END AS clean_dispatch_date
    FROM raw_devices
),
daily_error_counts AS (
    SELECT
        LOWER(t.serial_number) AS serial_number_lc,
        date_trunc('day', t.time) AS day,
        COUNT(*) AS error14_count
    FROM telemetry_error t
    -- Join to our devices to check their deployment timeline
    INNER JOIN scoped_devices sd ON LOWER(t.serial_number) = sd.serial_number_lc
    WHERE t.error_code = 14
      -- Only count errors that happened AFTER the device was dispatched/installed
      AND t.time >= COALESCE(sd.clean_install_date, sd.clean_dispatch_date, '2000-01-01'::date)
    GROUP BY LOWER(t.serial_number), date_trunc('day', t.time)
),
per_device_summary AS (
    SELECT
        serial_number_lc,
        SUM(error14_count) AS total_error14_count,
        MAX(day) AS last_error_day,
        MAX(CASE WHEN day >= CURRENT_DATE - (%(ongoing_days)s || ' days')::interval
                 THEN 1 ELSE 0 END) AS errored_recently,
        -- NEW: Only count errors in the last 180 days to evaluate "Dead" status
        SUM(CASE WHEN day >= CURRENT_DATE - INTERVAL '180 days' THEN error14_count ELSE 0 END) AS recent_error14_count
    FROM daily_error_counts
    GROUP BY serial_number_lc
),
-- (Keep device_latest_diag, device_latest_raw, and device_heartbeats exactly as they are)
device_heartbeats AS (
    SELECT 
        serial_number_lc,
        last_transmission,
        last_rssi
    FROM (
        SELECT 
            LOWER(serial_number) AS serial_number_lc,
            created_at AS last_transmission,
            rssi AS last_rssi,
            ROW_NUMBER() OVER(PARTITION BY LOWER(serial_number) ORDER BY created_at DESC) as rn
        FROM telemetry_diagnostic
        WHERE created_at <= NOW()
          AND created_at >= NOW() - INTERVAL '30 days'
    ) latest_diag
    WHERE rn = 1
)
SELECT
    sd.serial_number,
    sd.type,
    COALESCE(p.total_error14_count, 0) AS total_error14_count,
    p.last_error_day,
    dh.last_transmission,
    dh.last_rssi,
    ROUND((CURRENT_DATE - COALESCE(sd.clean_install_date, sd.clean_dispatch_date))::numeric / 365.25, 1) AS years_in_field,
    
    CASE
        WHEN p.errored_recently = 1 THEN 'Critical (Ongoing)'
        
        -- CHANGED: Now strictly requires a RECENT error to declare it Dead, ignoring 2022 anomalies
        WHEN p.recent_error14_count > 0 AND (
            dh.last_transmission IS NULL OR 
            EXTRACT(EPOCH FROM (NOW() - dh.last_transmission))/3600 > %(silent_hours)s
        ) THEN 
            CASE 
                WHEN dh.last_rssi <= %(poor_rssi)s OR dh.last_rssi IS NULL THEN 'Warning (Signal Loss)'
                ELSE 'Critical (Dead Battery)'
            END
            
        WHEN p.total_error14_count > 0 THEN 'Resolved'
        WHEN COALESCE(sd.clean_install_date, sd.clean_dispatch_date) <= (CURRENT_DATE - INTERVAL '30 months')::date THEN 'Surveillance (2.5+ Yrs)'
        ELSE 'Healthy'
    END AS status
FROM scoped_devices sd
LEFT JOIN per_device_summary p ON p.serial_number_lc = sd.serial_number_lc
LEFT JOIN device_heartbeats dh ON dh.serial_number_lc = sd.serial_number_lc
ORDER BY status, sd.serial_number;
"""

def fetch_battery_risk_status(cfg: DBConfig) -> List[Dict]:
    """Runs the validated detection query and returns one dict per device."""
    params = {
        "device_types": DEVICE_TYPES_IN_SCOPE,
        "lookback_days": str(ERROR_LOOKBACK_DAYS),
        "ongoing_days": str(ONGOING_WINDOW_DAYS),
        "silent_hours": str(SILENT_THRESHOLD_HOURS),
        "poor_rssi": str(POOR_RSSI_THRESHOLD),
    }

    try:
        conn = get_connection(cfg)
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(_BATTERY_RISK_QUERY, params)
                rows = [dict(r) for r in cur.fetchall()]
                logger.info("Fetched battery risk status for %d device(s).", len(rows))
                return rows
        finally:
            conn.close()
    except DatabaseError:
        raise
    except Exception as e:
        raise DatabaseError(f"Query failed: {e}") from e