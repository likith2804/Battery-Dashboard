"""
app.py
------
Flask application serving the battery risk dashboard.

Run locally with:
    python app.py

Then open http://localhost:5000 in a browser.

This app is READ-ONLY end to end -- it only ever runs SELECT queries
against the database (see db.py) and never writes, updates, or
deletes anything.
"""

from datetime import datetime, timedelta

from flask import Flask, jsonify, render_template

from config import DBConfig, ConfigError
from db import fetch_battery_risk_status, DatabaseError
from logger_setup import setup_logger

app = Flask(__name__)
logger = setup_logger()


def _summarize(devices):
    summary = {"Healthy": 0, "Critical (Ongoing)": 0, "Resolved": 0}
    for d in devices:
        summary[d["status"]] = summary.get(d["status"], 0) + 1
    return summary


def _convert_to_ist(devices):
    """Helper to convert AWS UTC timestamps to IST (+5 hours 30 mins)"""
    ist_offset = timedelta(hours=5, minutes=30)
    for d in devices:
        # Shift the last transmission time to IST
        if d.get("last_transmission"):
            d["last_transmission"] += ist_offset
        
        # Shift the last error day (if it is a full datetime object)
        if d.get("last_error_day") and isinstance(d["last_error_day"], datetime):
            d["last_error_day"] += ist_offset
            
    return devices


@app.route("/")
def dashboard():
    try:
        cfg = DBConfig.from_env()
        devices = fetch_battery_risk_status(cfg)
        
        # Convert the raw database UTC times into IST
        devices = _convert_to_ist(devices)
        
        summary = _summarize(devices)
        
        # Priority order updated for the new Surveillance category
        status_priority = {
            "Critical (Ongoing)": 0, 
            "Critical (Dead Battery)": 1, 
            "Warning (Signal Loss)": 2,
            "Resolved": 3, 
            "Surveillance (2.5+ Yrs)": 4, 
            "Healthy": 5
        }
        devices.sort(key=lambda d: (status_priority.get(d["status"], 9), d["serial_number"]))
        
        # Get current time, convert to IST for the dashboard header
        ist_now = datetime.utcnow() + timedelta(hours=5, minutes=30)
        
        return render_template(
            "dashboard.html",
            devices=devices,
            summary=summary,
            total=len(devices),
            generated_at=ist_now.strftime("%Y-%m-%d %H:%M"),
            error=None,
        )
    except (ConfigError, DatabaseError) as e:
        logger.error("Dashboard load failed: %s", e)
        return render_template("dashboard.html", devices=[], summary={}, total=0,
                                generated_at=None, error=str(e)), 500


@app.route("/api/battery-risk-status")
def api_battery_risk_status():
    try:
        cfg = DBConfig.from_env()
        devices = fetch_battery_risk_status(cfg)
        
        # Convert to IST for the API as well
        devices = _convert_to_ist(devices)
        
        ist_now = datetime.utcnow() + timedelta(hours=5, minutes=30)
        
        return jsonify({
            "summary": _summarize(devices),
            "total": len(devices),
            "devices": devices,
            "generated_at": ist_now.isoformat(),
        })
    except (ConfigError, DatabaseError) as e:
        logger.error("API request failed: %s", e)
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(debug=True, use_reloader=False, port=5000)