"""
config.py
---------
All database connection details come from environment variables /
a local .env file -- NEVER hardcoded here, and NEVER something to
paste into a chat conversation with anyone, including Claude.

Setup: copy `.env.example` to `.env` in this same folder and fill in
your real values. `.env` should NEVER be committed to version control
or shared -- add it to your .gitignore.

Recommended: ask your database administrator for a READ-ONLY
credential specifically for this dashboard, rather than reusing a
personal login with broader permissions. This app only ever reads
data -- it has no reason to need write access, and a read-only
credential means a bug here can never accidentally modify anything.
"""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()  # loads variables from a local .env file, if present


class ConfigError(Exception):
    """Raised when required configuration is missing, so the app fails
    fast with a clear message instead of a confusing error later."""


@dataclass(frozen=True)
class DBConfig:
    host: str
    port: str
    database: str
    user: str
    password: str

    @classmethod
    def from_env(cls) -> "DBConfig":
        required = {
            "DB_HOST": os.getenv("DB_HOST"),
            "DB_PORT": os.getenv("DB_PORT", "5432"),
            "DB_NAME": os.getenv("DB_NAME"),
            "DB_USER": os.getenv("DB_USER"),
            "DB_PASSWORD": os.getenv("DB_PASSWORD"),
        }
        missing = [k for k, v in required.items() if not v]
        if missing:
            raise ConfigError(
                f"Missing required environment variable(s): {', '.join(missing)}. "
                f"Copy .env.example to .env and fill in your real database "
                f"connection details before running this app."
            )
        return cls(
            host=required["DB_HOST"],
            port=required["DB_PORT"],
            database=required["DB_NAME"],
            user=required["DB_USER"],
            password=required["DB_PASSWORD"],
        )


# # --- Detection logic parameters (safe to tune without touching SQL) ---
# DEVICE_TYPES_IN_SCOPE = ["Dhaara Smart", "Dhaara Connect"]
# ERROR_LOOKBACK_DAYS = 180       # how far back to pull error-14 history
# ONGOING_WINDOW_DAYS = 7          # errored within this many days = "Critical (Ongoing)"
# --- Detection logic parameters (safe to tune without touching SQL) ---
# DEVICE_TYPES_IN_SCOPE = ["Dhaara Smart", "Dhaara Connect"]
# ERROR_LOOKBACK_DAYS = 180       # how far back to pull error-14 history
# ONGOING_WINDOW_DAYS = 7         # errored within this many days = "Critical (Ongoing)"
# SILENT_THRESHOLD_HOURS = 48     6# gap against the fleet's freshest heartbeat to be considered silent
# --- Detection logic parameters (safe to tune without touching SQL) ---
# DEVICE_TYPES_IN_SCOPE = ["Dhaara Smart", "Dhaara Connect"]
# ERROR_LOOKBACK_DAYS = 180       
# ONGOING_WINDOW_DAYS = 7         
# SILENT_THRESHOLD_HOURS = 48     
# POOR_RSSI_THRESHOLD = -101      # -101 dBm or lower is considered a dropped/unstable signal
# --- Detection logic parameters (safe to tune without touching SQL) ---
DEVICE_TYPES_IN_SCOPE = ["Dhaara Smart", "Dhaara Connect"]
ERROR_LOOKBACK_DAYS = 180        # Reduced from 180. Old errors (like April) will be ignored.
ONGOING_WINDOW_DAYS = 7         
SILENT_THRESHOLD_HOURS = 72     # Increased from 48 to allow for minor diagnostic delays.
POOR_RSSI_THRESHOLD = -101