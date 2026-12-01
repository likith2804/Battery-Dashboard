# Battery Health Dashboard

A live, read-only dashboard showing battery risk status (Critical /
Resolved / Healthy) for the Dhaara Smart and Dhaara Connect fleet,
based on Error Code 14 patterns -- reads directly from your
PostgreSQL database, no data copying or manual export needed.

## Before you run this

**Ask for a read-only database credential.** This app never writes
to the database -- every query is a plain `SELECT` -- but it's still
good practice to run it with a database user that has no write
permission at all, rather than reusing a personal login. Worth a
quick ask to whoever manages `dhaara_live_architecture`.

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` and fill in your real database
   connection details:
   ```bash
   cp .env.example .env
   ```
   Then edit `.env` with the actual host, port, database name,
   username, and password. **Never commit `.env` to git, never paste
   it into chat/Slack/email** -- it's already in `.gitignore` so a
   normal `git add .` won't pick it up, but worth double-checking.

3. Run it:
   ```bash
   python app.py
   ```

4. Open **http://localhost:5000** in a browser.

## What it shows

- Summary cards: how many devices are Critical (errored in the last
  7 days), Resolved (had an issue, stopped), and Healthy.
- A filterable table of every device with its status, error count,
  and last error date.
- A JSON API at `/api/battery-risk-status` for anything else that
  needs this data programmatically.

## Current scope -- read before showing this to anyone

This is v1, built on your manager's explicit direction to start with
error-code-14 only and fine-tune from there. Known limitations:

1. **Only covers Dhaara Smart and Dhaara Connect devices (~82% of
   the fleet, ~15,900 of ~19,500 total).** Dhaara Digital, Dhaara
   Wired, Dhaara Pulse Lite, and Flowmeter devices are NOT included
   -- they don't appear in the `telemetry_error` table at all, and
   where their data actually lives hasn't been confirmed yet. This
   dashboard will not show a device from those types even if it's
   having real problems -- it simply doesn't have data for them.
2. **No device age or battery-replacement logic yet** -- deferred
   per your manager's direction to validate error-14 detection
   first. `backend_device.replaced_device` and `warranty_start_date`
   / `products.date_of_installation` are the fields to build this on
   when that's the next priority.
3. **"Critical" = errored in the last 7 days** is a simple, tunable
   starting definition (see `ONGOING_WINDOW_DAYS` in `config.py`),
   not the more sophisticated baseline-deviation approach discussed
   earlier -- intentionally simple for v1, easy to change later.
4. **Every device with error-14 in the lookback window is currently
   treated the same weight** -- a device with 1 error and a device
   with 1,726 errors (like FM8091 in the real data) both just show
   up as "Critical." The `total_error14_count` column is there for
   exactly this -- worth sorting/highlighting by severity as a next
   refinement.

## Architecture

```
config.py        Environment-based DB config + tunable detection
                  parameters (device types in scope, time windows).
db.py             Read-only database access. Contains the exact
                  detection query validated in pgAdmin.
app.py            Flask routes: dashboard UI + JSON API.
logger_setup.py   Logging to console + rotating file (logs/).
templates/
  dashboard.html  The UI itself.
```

## Note on testing

This was tested end-to-end with realistic mock data (Flask test
client, verified both the dashboard HTML and JSON API render
correctly, and that missing/wrong credentials produce a clear error
message instead of crashing). **It has not been tested against the
real database** -- I don't have network access to your AWS-hosted
Postgres instance from where this was built. The SQL query itself
is unchanged from the version you already validated manually in
pgAdmin, so the logic should be sound, but the actual live
connection is the one thing to verify first when you run this for
real.
