# Battery Risk & Fleet Dashboard

A live, read-only web dashboard that monitors the battery health of a large fleet of IoT devices. It reads device telemetry straight from PostgreSQL, applies a rule-based risk classification, and shows every device's status in a filterable table, with a JSON API for other tools.

Built during my software internship to help a support team find failing devices early, instead of waiting for customers to report them.

> **Note:** this is a rule-based monitoring system, not a machine-learning model. A predictive ML layer is on the roadmap (see [Roadmap](#roadmap)).

---

## Screenshots

| Overview | Critical (Dead Battery) filter | Surveillance (aging) filter |
|---|---|---|
| ![Overview](docs/screenshots/overview.png) | ![Dead battery view](docs/screenshots/critical-dead.png) | ![Surveillance view](docs/screenshots/surveillance.png) |

---

## Features

- **Six-level risk classification** for every device, computed live in SQL
- **Summary cards** showing how many devices fall in each status
- **Filterable table** with serial number, device type, years in the field, error count, last error, last transmission and signal strength (RSSI)
- **JSON API** at `/api/battery-risk-status` for dashboards, scripts or alerts
- **Read-only by design:** every query is a plain `SELECT`, nothing is ever written to the database
- **Timezone-aware display:** database timestamps are stored in UTC and shown in IST
- **Clear failure handling:** missing credentials or an unreachable database show a readable error instead of crashing
- **Rotating log files** for debugging and auditing

---

## How the classification works

Each device gets exactly one status. The rules are checked in this order, and the first match wins.

| Priority | Status | Rule |
|---|---|---|
| 1 | **Critical (Ongoing)** | Error code 14 was reported in the last 7 days |
| 2 | **Critical (Dead Battery)** | Error 14 in the last 180 days, device silent for more than 72 hours, and its last signal was **good** |
| 3 | **Warning (Signal Loss)** | Same as above, but the last signal was weak (-101 dBm or lower) or unknown, so the device may just be offline |
| 4 | **Resolved** | Had error 14 in the past, none recently |
| 5 | **Surveillance (2.5+ Yrs)** | No errors yet, but installed 30 or more months ago, so it is nearing typical battery end of life |
| 6 | **Healthy** | Everything else |

**Why the signal check matters:** a device that goes silent could have a dead battery *or* just a bad network connection. Checking the last signal strength separates the two, so the team doesn't send a technician to a device that only needs better coverage.

**Other details**
- Errors only count **after** the device's installation date (or dispatch date if installation is missing), so factory-test noise is ignored.
- Heartbeat data is taken from the last 30 days of diagnostic telemetry.
- Messy date formats in the source data (`DD/MM/YYYY` and `YYYY-MM-DD`) are cleaned inside the query.

---

## Architecture

```mermaid
flowchart LR
    DB[(PostgreSQL)] -->|SELECT only| Q[db.py: detection query]
    CFG[.env + config.py] --> Q
    Q --> A[app.py: Flask routes]
    A -->|HTML| UI[Dashboard UI]
    A -->|JSON| API[/api/battery-risk-status]
    A --> L[logger_setup.py: rotating logs]
```

### Project structure

```
.
├── app.py              # Flask routes (dashboard + JSON API), UTC to IST conversion, sorting
├── config.py           # Loads DB settings from .env, holds tunable detection thresholds
├── db.py               # Read-only database access and the risk-classification SQL
├── logger_setup.py     # Console + rotating file logging
├── templates/
│   └── dashboard.html  # Dashboard UI (summary cards, filters, table)
├── requirements.txt
├── .env.example        # Template for your database settings
└── .gitignore
```

---

## Tech stack

- **Python 3**, **Flask** for the web app and API
- **PostgreSQL** with **psycopg2** for data access
- **SQL** (CTEs and window functions) for the classification logic
- **Jinja2 + HTML/CSS/JavaScript** for the UI
- **python-dotenv** for configuration

---

## Getting started

### Prerequisites
- Python 3.10 or newer
- Network access to a PostgreSQL database with the expected tables (device registry, installation records, error telemetry and diagnostic telemetry)
- A **read-only** database user (strongly recommended; the app never needs write access)

### Setup

1. Clone the repo and open the folder:
   ```bash
   git clone https://github.com/likith2804/Battery-Dashboard.git
   cd Battery-Dashboard
   ```

2. (Optional) create a virtual environment:
   ```bash
   python -m venv venv
   # Windows PowerShell
   venv\Scripts\Activate.ps1
   # macOS / Linux
   source venv/bin/activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Create your environment file and fill in your own values:
   ```bash
   cp .env.example .env        # Windows PowerShell: copy .env.example .env
   ```
   ```
   DB_HOST=your-database-host
   DB_PORT=5432
   DB_NAME=your_database_name
   DB_USER=your_read_only_user
   DB_PASSWORD=your_password
   ```
   `.env` is listed in `.gitignore` and must never be committed.

5. Run the app:
   ```bash
   python app.py
   ```

6. Open **http://localhost:5000**.

> If the page shows "Could not connect to the database" with `timeout expired`, your network is not allowed to reach the database server (firewall, IP allow-list or VPN). That is a network setting, not a code problem.

---

## Configuration

Detection thresholds live in `config.py` and can be changed without touching the SQL.

| Setting | Default | Meaning |
|---|---|---|
| `DEVICE_TYPES_IN_SCOPE` | two device models | Which device types are monitored |
| `ONGOING_WINDOW_DAYS` | 7 | An error within this many days means "Critical (Ongoing)" |
| `SILENT_THRESHOLD_HOURS` | 72 | No transmission for this long means the device is silent |
| `POOR_RSSI_THRESHOLD` | -101 dBm | At or below this, the signal counts as weak or unstable |

---

## API

`GET /api/battery-risk-status`

```json
{
  "generated_at": "2026-12-01T15:23:00",
  "total": 3,
  "summary": {
    "Critical (Ongoing)": 1,
    "Critical (Dead Battery)": 1,
    "Healthy": 1
  },
  "devices": [
    {
      "serial_number": "DEV-0001",
      "type": "Model A",
      "status": "Critical (Ongoing)",
      "years_in_field": 3.2,
      "total_error14_count": 22,
      "last_error_day": "2026-11-27T00:00:00",
      "last_transmission": "2026-11-30T00:01:00",
      "last_rssi": -81
    }
  ]
}
```

*(Example values are made up for illustration.)*

---

## Security and design decisions

- **Read-only access:** no `INSERT`, `UPDATE` or `DELETE` anywhere in the code.
- **Parameterized queries:** thresholds are passed as query parameters, not pasted into SQL strings.
- **Secrets stay out of git:** credentials come from environment variables, and `.env` and logs are ignored.
- **Fail fast on bad config:** missing settings raise a clear error at request time.

---

## Known limitations

- **Rule-based only.** It flags problems that already show up in the data and does not predict future failures.
- **Silent devices with no errors are not flagged.** A device that has never reported error 14 and has stopped transmitting is classified as Surveillance or Healthy, because the silence check only applies to devices that had a recent error.
- **`ERROR_LOOKBACK_DAYS` in `config.py` is not wired into the query yet.** The 180-day window is currently fixed inside the SQL.
- **Covers only the configured device types.** Other device families are not included.
- **Missing install dates** show as "Unknown" years in the field, and those devices can't be placed in the aging (Surveillance) category.
- **No caching.** The query runs on every page load.
- **No automated tests yet.**
- **`debug=True` is for local use only.** Use a production server (for example Gunicorn or Waitress) for real deployments.

---

## Roadmap

- [ ] Train an ML model (for example gradient boosting) to predict which devices will fail in the next 30 days, using error counts, signal trends and device age, and compare it against this rule-based baseline
- [ ] Flag silent devices that never reported an error
- [ ] Wire `ERROR_LOOKBACK_DAYS` into the SQL
- [ ] Add result caching or a materialized view
- [ ] Add a demo mode with synthetic data so the project runs without database access
- [ ] Add unit tests and CI
- [ ] Add severity sorting (a device with 1 error and one with 1,000 errors are currently treated the same way)

---

## Author

**Likith**, B.Tech Computer Science student and software intern.
GitHub: [@likith2804](https://github.com/likith2804)