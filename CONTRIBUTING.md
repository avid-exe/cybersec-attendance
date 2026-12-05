# Contributing to CyberSec Attendance

Contributions should keep registration simple while protecting student records.
For vulnerabilities, follow the private reporting process in [SECURITY.md](SECURITY.md)
instead of opening a public issue.

## Architecture

| Path | Responsibility |
| --- | --- |
| `app.py` | Flask routes, signed confirmations, administrator sessions, Google Sheets access |
| `roster.py` | Header-based roster matching and duplicate/conflict checks |
| `security.py` | Rate limiting, proxy trust, secure-cookie configuration, response protections |
| `templates/form.html` | Server-rendered registration page and dialogs |
| `static/app.js` | Lookup, confirmation, submission, attendance checking, and admin interactions |
| `static/style.css` | Responsive layout, controls, focus states, and motion |
| `static/arc-cursor.js` | Optional cursor module; not loaded by the current page |
| `tests/` | Python `unittest` cases with mocked Sheets and emulated Redis |

The frontend uses plain JavaScript and CSS. There is no npm build pipeline, SQL
database, or migration framework. Google Sheets holds the roster and attendance;
Redis is optional shared rate-limit storage.

## Prerequisites

- Git and Python 3.10 or later with `venv` and `pip`.
- A browser for checking the interface.
- Node.js if changing JavaScript, to run the syntax check below; it is not required
  to serve the application.
- For a running development server: a Google service account, the Google Sheets
  API enabled, and a dedicated spreadsheet containing synthetic records.

Automated tests mock Google access and do not require real credentials, an external
Redis service, or a populated `.env`. Running the application itself connects to
Google Sheets during import and requires valid configuration.

## Fork and install

Fork [the repository](https://github.com/avid-exe/cybersec-attendance), then clone
your fork. Replace `YOUR_USERNAME` in this command:

```bash
git clone https://github.com/YOUR_USERNAME/cybersec-attendance.git
cd cybersec-attendance
git remote add upstream https://github.com/avid-exe/cybersec-attendance.git
python -m venv .venv
```

Activate the environment in PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Or on macOS/Linux:

```bash
source .venv/bin/activate
```

Install application and test dependencies:

```bash
python -m pip install -r requirements-dev.txt
```

This includes `requirements.txt`. Use Flask's local server on Windows; the Gunicorn
deployment command is intended for a compatible production environment such as
Render's Linux runtime.

## Configure a development spreadsheet

Use a spreadsheet you control, with invented names and matric numbers. Do not
connect development or tests to the maintainer's deployment or real student data.
Share only this test spreadsheet with your service account as an editor.

Create two different tabs, for example:

| Tab | Row 1 | Row 2 | Data |
| --- | --- | --- | --- |
| `Roster` | Descriptive title | `Full Name`, `Matric No`, `Department` | From row 3 |
| `Attendance` | Descriptive title | `S/N`, `Full Name`, `Matric No`, `Department`, in that order | From row 3 |

The roster matcher also accepts `Matric Number` as the matric header. It reads
headers from row two, tolerates identical repeated records, and rejects conflicting
matches. Matric numbers must match four digits, a slash, and four digits, such as
the synthetic example `2024/0142`. Keep leading zeroes and store matric values as text.

Create an untracked `.env` at the repository root:

```dotenv
GOOGLE_CREDENTIALS_FILE=service-account.json
GOOGLE_SHEET_URL=https://docs.google.com/spreadsheets/d/YOUR_SPREADSHEET_ID/edit
GOOGLE_WORKSHEET_NAME=Attendance
ROSTER_WORKSHEET_NAME=Roster
ATTENDANCE_SESSION_LABEL=Development session
FLASK_SECRET_KEY=replace-with-a-generated-secret
ADMIN_PIN=replace-with-a-strong-private-access-code
COOKIE_SECURE=false
FLASK_DEBUG=false
RATELIMIT_STORAGE_URI=memory://
TRUSTED_PROXY_FOR=0
TRUSTED_PROXY_PROTO=0
PORT=5000
```

Generate the secret locally and replace the example value:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

`FLASK_SECRET_KEY` must have at least 32 characters and `ADMIN_PIN` at least eight.
Do not reuse the placeholder values. `GOOGLE_CREDENTIALS_JSON` is an alternative
to the key file and takes precedence when present. A relative credentials-file
path resolves from the project root. The two worksheet names must differ; set
both explicitly rather than relying on deployment-specific code defaults.

`PORT` is used by `python app.py`; the Flask CLI command below sets its port
explicitly. Keep forwarded-header trust at zero for direct local access. Redis
can be tested with a dedicated `redis://` or `rediss://` URL, but never use production
rate-limit storage for development. See the [README](README.md) for deployment settings.

## Run and test

```bash
python -m flask --app app run --host 127.0.0.1 --port 5000
```

Open [localhost:5000](http://localhost:5000). Stop the server with Ctrl+C before
restarting it after Python or template changes.

Run the automated suite:

```bash
python -m unittest discover -s tests -v
```

For JavaScript changes:

```bash
node --check static/app.js
```

Before submitting any change:

```bash
git diff --check
git status --short
git diff
```

Add meaningful regression tests for behavior you change. Relevant cases include
invalid or missing CSRF, unknown matric numbers, conflicting roster rows, altered
or expired confirmations, changed roster details, duplicate submissions, current
session isolation, rate limits, private-response caching, and storage failures.
Mock network services; do not write test attendance into a real spreadsheet.

For UI changes, manually check narrow and wide screens, keyboard navigation,
visible focus, dialog behavior, loading/error states, and repeated clicks. Check
the full lookup/confirmation/check-attendance flow using synthetic data. Syntax
checks alone do not establish browser compatibility or visual correctness.

## Coding standards

- Follow existing Python conventions: four-space indentation, descriptive
  `snake_case` names, small functions, and explicit error handling. No formatter
  or linter configuration is currently enforced by the repository.
- Keep roster parsing independent of Flask where possible. Preserve the distinction
  between the read-only roster and the attendance write destination.
- Use the existing plain JavaScript structure and naming conventions. Prefer
  `textContent` for student-facing values; never insert untrusted HTML.
- Keep user-facing messages specific and avoid exposing internal exceptions or
  connection details. Validate on the server even if the form also validates.
- Reuse CSS variables and existing components. Preserve keyboard focus, contrast,
  and readable layouts; avoid introducing a build tool for a small style change.
- Save source and documentation as UTF-8. Check rendered punctuation after edits.
- Keep dependencies justified. Update the appropriate requirements file and document
  any new runtime, service, or configuration requirement.

## Secure development

Never commit `.env`, service-account keys, tokens, session cookies, private Redis
URLs, spreadsheet exports, or real student records. This includes fixtures,
screenshots, logs, issue attachments, and commit messages. `.gitignore` is only a
convenience: inspect the staged diff and do not force-add sensitive files.

Preserve CSRF, rate limits, signed confirmation checks, server-derived identity
fields, safe spreadsheet writes, and admin authorization. Do not bypass failures
with permissive fallbacks or trust arbitrary forwarded headers. Keep tests and
examples synthetic, and follow [SECURITY.md](SECURITY.md) for suspected exposures.

The current submission lock protects only one process. Changes claiming
multi-worker safety need coordination and tests across processes, not just a
Redis rate-limit configuration. Roster confirmation is not student authentication;
do not describe it as proof of identity or attendance.

## Branch, commit, and pull request workflow

Start a focused branch from the current upstream code:

```bash
git fetch upstream
git switch -c fix/short-description upstream/main
```

Make the change, run the relevant checks, and stage only intended files:

```bash
git add path/to/changed-file
git diff --cached
git commit -m "Describe the concrete change"
git push -u origin fix/short-description
```

Open a pull request against upstream `main`. Explain the problem, resulting
behavior, checks performed, and any configuration or deployment impact. Include
synthetic screenshots for visible changes and regression tests for behavior changes.
Keep unrelated refactors separate and respond to review feedback in the same PR.
Do not include private security reports in a public PR.

## Bugs, features, and documentation

Use [GitHub issues](https://github.com/avid-exe/cybersec-attendance/issues) for
non-security bugs and feature requests. Search existing issues first.

For bugs, provide the commit, Python/browser versions, reproduction steps, expected
and actual results, and redacted diagnostic output. Use invented records. For a
feature, describe the user need, proposed behavior, alternatives, and effects on
privacy, accessibility, configuration, and storage. Discuss larger changes before
committing substantial work.

Update the README when routes, setup, worksheet layout, configuration, or user
behavior changes. Update this guide for development workflow changes and the
security policy for changes to trust boundaries or reporting procedures. Keep
examples deployment-neutral and do not claim checks that were not performed.

## Licensing

By submitting a contribution, you agree that it may be distributed under this
project's [MIT License](LICENSE). Submit only material you have the right to
contribute. Preserve required third-party notices and identify any added assets
or dependencies with their source and license.
