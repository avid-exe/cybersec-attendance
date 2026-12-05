# Security policy

## Supported versions

This project currently has no tagged releases or versioned maintenance branches.
Security fixes target the latest code on `main`. Older commits and forks do not
have a separate backport or support commitment. A supported development branch
does not imply that every deployment is up to date or free of vulnerabilities.

## Report a vulnerability privately

Email the maintainer at [avid.jys@gmail.com](mailto:avid.jys@gmail.com) with a
subject identifying CyberSec Attendance and the security concern. This is the
existing project contact; it is not a public issue tracker.

Include:

- The affected commit, component, and relevant deployment configuration.
- A description of the impact and the access an attacker would need.
- Minimal reproduction steps using invented student records and test credentials.
- Expected and actual behavior, with redacted logs or screenshots if useful.
- Any proposed mitigation and whether the issue has already been disclosed.

Do not post unresolved vulnerabilities, working exploits against deployments,
credentials, session cookies, or student records in public issues or pull requests.
Do not send real student data or active secrets in the initial report. Coordinate
any necessary sensitive evidence privately with the maintainer.

Allow time for investigation and coordinate public disclosure with the maintainer
after a fix or mitigation is available. There is no guaranteed response or resolution
timeline. This policy does not authorize testing someone else's deployment.

## System and trust boundaries

CyberSec Attendance is a Flask application with HTML, CSS, and JavaScript clients.
It reads a student roster from Google Sheets and appends confirmed attendance to
a separate worksheet. Google Sheets is the record store; there is no SQL database.
Optional Redis-compatible storage holds rate-limit counters, not attendance data
or administrator sessions.

Public callers can submit matric numbers, obtain a matching roster name, confirm
attendance, and check a matching current-session record. Administrator routes use
a shared access code and Flask sessions. Deployment operators control the service
account, spreadsheet permissions, application secrets, and trusted proxy settings.

The protected assets are student data, attendance integrity, administrative access,
service-account authority, and application availability. Review `app.py`,
`security.py`, `roster.py`, the templates, browser scripts, dependencies, and
deployment configuration when investigating a report.

## Security expectations

- Derive the submitted name and department from the configured roster, not browser
  fields. Bind confirmation to the requesting session, matric number, roster record,
  and attendance destination; reject invalid or expired confirmations.
- Require administrator authentication before returning the complete attendance
  list or the configured spreadsheet link through admin routes.
- Validate CSRF tokens for protected POST operations and enforce configured limits
  without silently bypassing them when shared storage fails.
- Preserve the roster and previous attendance. Never select a write destination
  from untrusted request data or execute submitted values as spreadsheet formulas.
- Keep credentials and session material out of client responses, repository files,
  public logs, and error messages. Avoid caching responses containing student data.
- Treat forwarded client-IP and protocol headers as untrusted unless the actual
  deployment proxy chain has been verified and explicitly configured.

These are review expectations, not a claim that all risks have been eliminated.
Report broken controls with their prerequisites and concrete impact.

## Student data privacy

Use synthetic data for development, screenshots, bug reports, and automated tests.
Collect only the fields needed for attendance. Operators are responsible for
student notices, access decisions, retention, correction, and deletion procedures
appropriate to their institution. The application does not automate those policies.

Roster lookup and attendance checking intentionally reveal a matching name to a
caller who knows a matric number. Confirmation validates roster membership, not
ownership of that identity or physical presence. Rate limiting and the confirmation
warning reduce casual misuse but do not prevent impersonation. Decide whether this
tradeoff is acceptable before using the application for attendance decisions.

## Authentication and credentials

Use a strong, unique `ADMIN_PIN` and a cryptographically random `FLASK_SECRET_KEY`.
The minimum lengths enforced by the application are not substitutes for entropy.
Keep `.env`, service-account JSON, Redis URLs, and production secrets out of Git.
Use deployment environment variables or secret files and grant the service account
access only to the spreadsheets it needs.

Use HTTPS and `COOKIE_SECURE=true` in production; leave debug mode disabled. Review
administrator session lifetime and revocation requirements for your deployment.
Do not assume changing the access code alone revokes all existing sessions.

If a secret is exposed, revoke or rotate it through the relevant provider, assess
the access it granted, and check repository history and logs. Deleting a file from
the latest commit does not remove previously published copies.

## Record storage and deployment

Restrict Google Sheets sharing to authorized accounts. The application's access
code does not protect a spreadsheet that Google independently makes publicly
accessible. Separate test and production spreadsheets and protect exports and
backups as student data.

Use private Redis connectivity where available, restrict network access, and protect
its connection credentials. `memory://` rate limits are local to each process.
Redis-backed limits can be shared, but the attendance check-and-append lock remains
per-process. Run one worker and one instance until duplicate prevention is
coordinated across processes. Do not assume Redis rate limiting makes spreadsheet
writes transactional.

## Responsible testing and scope

Reproduce issues locally with mocked Sheets or a dedicated synthetic spreadsheet.
Do not enumerate real student identities, guess administrator codes, load-test a
public instance, or modify records without the operator's explicit authorization.

Reports about unauthorized data access, forged or duplicate attendance, credential
exposure, injection, authentication/session failures, and meaningful availability
failures are relevant. Include deployment prerequisites rather than assuming them.
Third-party and configuration issues should describe how this project is affected.
No blanket exclusion applies merely because a control is documented or a request
is authenticated.
