# CyberSec Attendance

Attendance registration for the Cybersecurity Department. Students submit their name, matriculation number, and department; the Flask backend saves each entry to Google Sheets.

[Open the live app](https://cybersec-attendance-e7cf.onrender.com/)

## How it works

- Students register through a form that works on desktop and mobile.
- Matriculation numbers are checked against existing entries to prevent duplicates.
- Department representatives enter an access code to open the attendance sheet.
- Records contain a serial number, full name, matriculation number, and department.

Built with Python, Flask, plain HTML/CSS/JavaScript, and the Google Sheets API. Hosted on Render.

## Run locally

You need Python 3.9 or later and a Google service account with editor access to an attendance spreadsheet.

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
4. Create a worksheet named `Sheet1`, or set `GOOGLE_WORKSHEET_NAME` to your worksheet's name.

Reserve the first two rows for a title and column headers. The app reads student records from row three, in this order:

| S/N | Full Name | Matric No | Department |
| --- | --- | --- | --- |
| 1 | Example Student | CSC/2026/001 | CyberSecurity |

### Configure the app

Create a `.env` file in the project root:

```dotenv
GOOGLE_CREDENTIALS_FILE=service-account.json
GOOGLE_SHEET_URL=https://docs.google.com/spreadsheets/d/YOUR_SPREADSHEET_ID/edit
GOOGLE_WORKSHEET_NAME=Sheet1
FLASK_SECRET_KEY=replace-with-a-generated-secret
ADMIN_PIN=replace-with-a-private-access-code
COOKIE_SECURE=false
PORT=5000
FLASK_DEBUG=false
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

Open [localhost:5000](http://localhost:5000).

## Deploy on Render

Use these commands for a Python web service:

| Setting | Value |
| --- | --- |
| Build command | `pip install -r requirements.txt` |
| Start command | `gunicorn --workers 1 --bind 0.0.0.0:$PORT app:app` |

Set the environment variables from the local setup in Render. Set `COOKIE_SECURE=true` for HTTPS and leave debug mode disabled. Supply the service-account key as `GOOGLE_CREDENTIALS_JSON` instead of a local file; this takes precedence over `GOOGLE_CREDENTIALS_FILE`.

The submission lock and rate limits are stored in memory within each process. The command above uses one worker; multiple workers or instances need shared coordination to preserve those controls.

## Access and records

The app checks access codes on the server, expires admin sessions after two hours, validates CSRF tokens, and limits login and submission attempts. Duplicate checks apply across the selected worksheet, not to individual dates or sessions.

The access code protects the app's sheet-link and records endpoints. Google Sheets sharing settings control access to the spreadsheet itself; keep those permissions restricted to the people who should see student records.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/` | Attendance form |
| POST | `/submit` | Submit attendance |
| POST | `/admin/login` | Verify the admin access code |
| GET | `/admin/records` | Read records with an authenticated session |
| POST | `/admin/logout` | End the admin session |
| GET | `/health` | Basic application health response |

## Project files

```text
app.py                 Flask routes, validation, and Google Sheets access
requirements.txt       Python dependencies
templates/form.html    Attendance form and admin access dialog
static/style.css       Page styles
static/app.js          Form submission and admin interactions
static/arc-cursor.js   Cursor effect
```

## Contributing

Open an issue or submit a pull request with a description of the change and how you checked it.

Contact: [avid.jys@gmail.com](mailto:avid.jys@gmail.com)
