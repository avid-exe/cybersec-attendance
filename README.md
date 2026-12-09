# CyberSec Attendance

Attendance registration for the Cybersecurity Department. Students enter their matric number, confirm the name found in a configured student roster, and record attendance for the current session in Google Sheets.

[GitHub repository](https://github.com/avid-exe/cybersec-attendance) | [Maintainer: avid-exe](https://github.com/avid-exe)

## How it works

- Students look up their matric number in the configured roster and confirm their recorded name.
- The server uses the roster's name and department; these fields cannot be replaced by the submission.
- Each matric number can register once in the configured current attendance tab.
- **Check attendance** returns only the matching student's record for the current session.
- A warning asks students to confirm only their own record. This checks roster membership, not identity ownership.
- Department representatives enter an access code to open the attendance sheet.
- Records contain a serial number, full name, matriculation number, and department.

Built with Python, Flask, plain HTML/CSS/JavaScript, and the Google Sheets API. Includes deployment instructions for Render.

## Run locally

You need Python 3.10 or later and a Google service account with editor access to an attendance spreadsheet.

```bash
git clone https://github.com/avid-exe/cybersec-attendance.git
cd cybersec-attendance
python -m venv .venv
```

Activate the environment on Windows:

```powershell
.\.venv\Scripts\Activate.ps1
```

On macOS or Linux:

```bash
source .venv/bin/activate
```

Install the pinned dependencies:

```bash
python -m pip install -r requirements.txt
```

### Set up Google Sheets

1. Enable the Google Sheets API in your Google Cloud project.
2. Create a service account and download its JSON key.
3. Save the key locally as `service-account.json` and share the spreadsheet with the service account's email address as an editor.
4. Create separate `Roster` and `Attendance` tabs, or choose your own names and set both worksheet environment variables explicitly.

Use separate tabs for the previous roster and the current attendance list. The roster has a title on row one and `Full Name`, `Matric No`, and `Department` headers on row two. The reader matches these headers rather than assuming the attendance column order. Identical duplicate roster entries are accepted; conflicting or incomplete matches require course-rep review.

In the attendance tab, reserve the first two rows for a title and column headers. The app reads student records from row three, in this order:

| S/N | Full Name | Matric No | Department |
| --- | --- | --- | --- |
| 1 | Example Student | 2024/0142 | CyberSecurity |

### Configure the app

Create a `.env` file in the project root. These worksheet names are examples; create matching tabs or replace them with your own. Set the worksheet names and session label explicitly rather than relying on deployment-specific code defaults:

```dotenv
GOOGLE_CREDENTIALS_FILE=service-account.json
GOOGLE_SHEET_URL=https://docs.google.com/spreadsheets/d/YOUR_SPREADSHEET_ID/edit
GOOGLE_WORKSHEET_NAME=Attendance
ROSTER_WORKSHEET_NAME=Roster
ATTENDANCE_SESSION_LABEL=Current session
FLASK_SECRET_KEY=replace-with-a-generated-secret
ADMIN_PIN=replace-with-a-private-access-code
COOKIE_SECURE=false
PORT=5000
FLASK_DEBUG=false
RATELIMIT_STORAGE_URI=memory://
TRUSTED_PROXY_FOR=0
TRUSTED_PROXY_PROTO=0
```

Generate `FLASK_SECRET_KEY` with the command below. The app requires a secret of at least 32 characters and an admin access code of at least 8 characters.

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Keep `.env` and service-account keys out of Git. The app connects to Google Sheets during startup, so valid credentials and spreadsheet access are required to run it.

Start the local server:

```bash
python -m flask --app app run --host 127.0.0.1 --port 5000
```

Open [localhost:5000](http://localhost:5000). Redis is optional locally: `memory://` keeps rate-limit counters within the running process.

## Deploy on Render

Connect your repository to a Python web service and select the `main` branch. Use these commands:

| Setting | Value |
| --- | --- |
| Build command | `pip install -r requirements.txt` |
| Start command | `gunicorn --workers 1 --bind 0.0.0.0:$PORT app:app` |

In the web service's **Environment** settings, keep your Flask secret, admin access code, spreadsheet URL, and worksheet name. Set `COOKIE_SECURE=true` and `FLASK_DEBUG=false`.

For Google credentials, either set `GOOGLE_CREDENTIALS_JSON` to the service-account JSON or use a Render secret file and point `GOOGLE_CREDENTIALS_FILE` to it. JSON supplied through the environment takes precedence over a file. A credentials-file path on your computer will not work on Render.

Choose **Save, rebuild, and deploy** when installing these changes.

### Rate limits and proxy settings

1. In Render, select **New > Key Value** and choose the same region as the web service.
2. Select a plan and create the instance.
3. Copy its internal connection URL.
4. In the web service's **Environment** settings, set `RATELIMIT_STORAGE_URI` to that URL.
5. Choose **Save and deploy** to apply the setting to an existing build.

The internal URL is for Render services in the same region. Keep it in Render's environment settings, not in this repository or your local development configuration. A non-persistent Key Value instance can lose rate-limit counters on restart; attendance records remain in Google Sheets.

Without this setting, limits remain in memory and the app logs a warning. Once Redis is configured, a Redis outage returns HTTP 503 for limited routes instead of silently bypassing limits. Limits remain 5 admin login attempts and 10 submissions per minute per client IP.

`TRUSTED_PROXY_FOR` and `TRUSTED_PROXY_PROTO` default to `0`, which ignores forwarded IP and protocol headers. Set each to the verified number of trusted values supplied by your deployment's proxy chain. For example, `1` trusts the rightmost value when exactly one trusted proxy adds that header. Do not assume this example matches Render's full chain.

Before enabling proxy trust, compare the request's forwarded header chain with a known client address in private Render logs or its shell. Confirm with a second client and a request containing a forged leftmost `X-Forwarded-For` value. The chosen address must remain the real client address. Do not expose a public diagnostic endpoint or log credentials/cookies. See [Flask's proxy guidance](https://flask.palletsprojects.com/en/stable/deploying/proxy_fix/) and [Render's edge protection guidance](https://render.com/articles/how-render-handles-ddos-attacks).

The Google Sheets submission lock is still per-process. Keep one worker and one instance until duplicate prevention is coordinated across processes, even after enabling Redis rate limits.

### HTTPS and private responses

On Render (`RENDER=true`), secure cookies default to enabled; explicitly setting `COOKIE_SECURE=false` stops startup. The app sends `Strict-Transport-Security: max-age=31536000` on Render and on HTTPS responses elsewhere. Local HTTP development receives no HSTS header.

Admin, roster lookup, attendance check, and submission responses use `Cache-Control: no-store`. The content security policy blocks object embeds with `object-src 'none'`.

### Check a deployment

Open `/health` and confirm HTTP 200. Replace `YOUR_SERVICE` below with your deployment hostname. From PowerShell, inspect the public response headers:

```powershell
curl.exe -s -D - -o NUL https://YOUR_SERVICE.onrender.com/
curl.exe -s -D - -o NUL https://YOUR_SERVICE.onrender.com/admin/records
```

The home page should send HSTS and a CSP containing `object-src 'none'`. Without an admin session, `/admin/records` should return HTTP 401 and `Cache-Control: no-store`.

Verify Redis connectivity and trusted proxy counts separately; a successful health check does not test Redis. Use the admin login flow to exercise the rate limiter, and check Render logs if it returns HTTP 503.

## Session registration

Configure `ROSTER_WORKSHEET_NAME` and `GOOGLE_WORKSHEET_NAME` to select distinct tabs in your spreadsheet. It never writes to the roster or clears existing attendance. Missing matric numbers and conflicting names direct students to the course rep.

Name confirmations expire after ten minutes and are bound to the browser session and attendance worksheet. The server rechecks the roster before writing. Lookup and attendance-check endpoints require CSRF tokens, have per-IP limits, and return `Cache-Control: no-store`.

For a new session, create a separate attendance tab with the same four-column layout, then change `GOOGLE_WORKSHEET_NAME` and `ATTENDANCE_SESSION_LABEL` and redeploy. Do not reuse or clear an old tab. Keep the roster tab separate. Duplicate checks and **Check attendance** always use the configured attendance tab.

A known matric number reveals its matched name through lookup. Rate limits reduce guessing; this flow intentionally does not authenticate the student. Students must confirm only their own record.

## Access and records

The app checks access codes on the server, uses Flask permanent sessions with a two-hour lifetime that refreshes on requests, validates CSRF tokens, and limits login and submission attempts. This is not an absolute two-hour authentication cutoff. Duplicate checks apply across the selected worksheet, not to individual dates or sessions.

The access code protects the app's sheet-link and records endpoints. Google Sheets sharing settings control access to the spreadsheet itself; keep those permissions restricted to the people who should see student records.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/` | Attendance form |
| POST | `/roster/lookup` | Find one roster record and issue a short-lived confirmation |
| POST | `/submit` | Confirm the roster name and record attendance once |
| POST | `/attendance/check` | Check one matric number in the current attendance tab |
| POST | `/admin/login` | Verify the admin access code |
| GET | `/admin/records` | Read records with an authenticated session |
| POST | `/admin/logout` | End the admin session |
| GET | `/health` | Basic application health response |

## Project files

```text
app.py                 Flask routes, validation, and Google Sheets access
security.py            HTTP protections, proxy trust, and rate limiting
roster.py               Read-only roster matching and conflict handling
requirements.txt       Python dependencies
templates/form.html    Attendance form and admin access dialog
static/style.css       Page styles
static/app.js          Form submission and admin interactions
static/arc-cursor.js    Cursor effect
```

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

Tests mock Google Sheets and use an in-process Redis emulator. They cover response headers, cookies, authenticated responses, rate limits shared between app instances, proxy-header spoofing, and Redis outages without touching student records.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, coding standards, tests, and pull request guidance.

Maintained by [avid-exe](https://github.com/avid-exe).

## Security

Read [SECURITY.md](SECURITY.md) for private vulnerability reporting, student-data handling, and deployment responsibilities. Do not report unresolved vulnerabilities in public issues.

## License

Licensed under the [MIT License](LICENSE).

Copyright (c) 2026 Taiwo David Afolabi (avid-exe). Third-party dependencies retain their own licenses.

## Link previews

The home page includes Open Graph and social-card metadata with a PNG preview at
`/static/social-preview.png`. On Render, the public base URL defaults to
`RENDER_EXTERNAL_URL`. For a custom domain or another host, set `PUBLIC_SITE_URL`
to your site's HTTPS origin, without a trailing path. Local development defaults
to `http://127.0.0.1:5000`. Customize the preview text and image when adapting the
project to another department. Messaging apps may cache previews or choose a
different card layout.
