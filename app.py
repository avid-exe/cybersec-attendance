
import os
import json
import re
import hashlib
import secrets
import logging
from pathlib import Path
from threading import Lock
from datetime import timedelta
from functools import wraps
from hmac import compare_digest

import gspread
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from flask import (
    Flask,
    render_template,
    request,
    jsonify,
    session,
)
from gspread.exceptions import GSpreadException
from security import configure_security
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from roster import find_student, RosterConflict


# ==========================================
# ENVIRONMENT CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)
app.config["RENDER_GIT_COMMIT"] = os.getenv("RENDER_GIT_COMMIT")
app.config["PUBLIC_SITE_URL"] = os.getenv(
    "PUBLIC_SITE_URL", os.getenv("RENDER_EXTERNAL_URL", "http://127.0.0.1:5000")
)

SECRET_KEY = os.getenv("FLASK_SECRET_KEY")
ADMIN_PIN = os.getenv("ADMIN_PIN")
GOOGLE_SHEET_URL = os.getenv("GOOGLE_SHEET_URL")

if not SECRET_KEY or len(SECRET_KEY) < 32:
    raise RuntimeError(
        "Set FLASK_SECRET_KEY to a strong random value."
    )

if not ADMIN_PIN or len(ADMIN_PIN) < 8:
    raise RuntimeError(
        "ADMIN_PIN must contain at least 8 characters."
    )

if not GOOGLE_SHEET_URL or not GOOGLE_SHEET_URL.startswith(
    "https://docs.google.com/spreadsheets/"
):
    raise RuntimeError(
        "Set a valid GOOGLE_SHEET_URL in your environment."
    )

app.secret_key = SECRET_KEY

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=2),
    MAX_CONTENT_LENGTH=16 * 1024,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

sheet_lock = Lock()
limiter = configure_security(app)

GOOGLE_SHEET_NAME = os.getenv(
    "GOOGLE_SHEET_NAME", "Attendance"
)

GOOGLE_WORKSHEET_NAME = os.getenv(
    "GOOGLE_WORKSHEET_NAME", "Sheet1"
)


# ==========================================
# GOOGLE SHEETS AUTHENTICATION
# ==========================================

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
]


def load_google_credentials():
    credentials_json = os.getenv("GOOGLE_CREDENTIALS_JSON")

    if credentials_json:
        return Credentials.from_service_account_info(
            json.loads(credentials_json),
            scopes=SCOPES,
        )

    filename = os.getenv("GOOGLE_CREDENTIALS_FILE")

    if not filename:
        raise RuntimeError(
            "Set GOOGLE_CREDENTIALS_FILE or "
            "GOOGLE_CREDENTIALS_JSON."
        )

    credentials_path = Path(filename)

    if not credentials_path.is_absolute():
        credentials_path = BASE_DIR / credentials_path

    if not credentials_path.is_file():
        raise FileNotFoundError(
            f"Credentials file not found: {credentials_path}"
        )

    return Credentials.from_service_account_file(
        str(credentials_path),
        scopes=SCOPES,
    )


credentials = load_google_credentials()
client = gspread.authorize(credentials)

workbook = client.open_by_url(GOOGLE_SHEET_URL)
sheet = workbook.worksheet(GOOGLE_WORKSHEET_NAME)
ROSTER_WORKSHEET_NAME = os.getenv("ROSTER_WORKSHEET_NAME", "200L")
SESSION_LABEL = os.getenv("ATTENDANCE_SESSION_LABEL", "300 Level session")
if ROSTER_WORKSHEET_NAME == GOOGLE_WORKSHEET_NAME:
    raise RuntimeError("Roster and attendance must use different worksheets.")
confirmation_signer = URLSafeTimedSerializer(SECRET_KEY, salt="attendance-confirmation-v1")


def roster_student(matric):
    # Read the roster only; never append to or change last year's records.
    return find_student(workbook.worksheet(ROSTER_WORKSHEET_NAME).get_all_values(), matric)


def student_digest(student):
    return hashlib.sha256(json.dumps(student, sort_keys=True).encode()).hexdigest()


def confirmation_context():
    return hashlib.sha256(get_csrf_token().encode()).hexdigest()


def valid_matric(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9]{4}/[0-9]{4}", value.strip()))


def attendance_record(rows, matric):
    return next((r for r in build_records(rows) if r["Matric No"].strip() == matric), None)


def api_error(message, code):
    return jsonify(status="error", message=message), code


def lookup_input():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not valid_matric(data.get("matric_no")):
        return None
    return data["matric_no"].strip()


@app.route("/roster/lookup", methods=["POST"])
@limiter.limit("10 per minute")
def lookup_student():
    if not verify_csrf_token():
        return api_error("Refresh the page and try again.", 403)
    matric = lookup_input()
    if matric is None:
        return api_error("Enter your matric number in the format 2024/0142.", 400)
    try:
        student = roster_student(matric)
        if student is None:
            return api_error("Matric number not found in last year's records. Contact the course rep.", 404)
        token = confirmation_signer.dumps({
            "matric": matric, "record": student_digest(student),
            "browser": confirmation_context(), "worksheet": GOOGLE_WORKSHEET_NAME,
            "spreadsheet": hashlib.sha256(GOOGLE_SHEET_URL.encode()).hexdigest(),
        })
        return jsonify(status="success", student=student, confirmation_token=token, session_label=SESSION_LABEL)
    except RosterConflict:
        return api_error("This student record needs checking. Contact the course rep.", 409)
    except (GSpreadException, OSError, ValueError):
        logger.exception("Roster lookup unavailable")
        return api_error("Unable to check student records right now. Please try again.", 503)


@app.route("/attendance/check", methods=["POST"])
@limiter.limit("10 per minute")
def check_attendance():
    if not verify_csrf_token():
        return api_error("Refresh the page and try again.", 403)
    matric = lookup_input()
    if matric is None:
        return api_error("Enter your matric number in the format 2024/0142.", 400)
    try:
        record = attendance_record(sheet.get_all_values(), matric)
        if record is None:
            return jsonify(status="success", registered=False, session_label=SESSION_LABEL,
                           message="No attendance recorded for this session yet.")
        return jsonify(status="success", registered=True, session_label=SESSION_LABEL,
                       student={"full_name": record["Full Name"], "matric_no": record["Matric No"]},
                       message="You're on the list. Attendance recorded for this session.")
    except (GSpreadException, OSError):
        logger.exception("Attendance check unavailable")
        return api_error("Unable to check attendance right now. Please try again.", 503)


# ==========================================
# SECURITY HELPERS
# ==========================================

def get_csrf_token():
    """Return the active session CSRF token, creating one if absent."""
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def verify_csrf_token():
    """Validate the submitted CSRF token against the session token."""
    expected = session.get("csrf_token", "")
    provided = (
        request.headers.get("X-CSRF-Token")
        or request.form.get("csrf_token")
        or ""
    )
    return bool(expected and provided and compare_digest(provided, expected))


@app.after_request
def add_security_headers(response):
    """Attach baseline HTTP security headers to every response."""
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "object-src 'none'; "
        "style-src 'self' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "script-src 'self'; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )
    return response


# ==========================================
# ATTENDANCE RECORDS HELPER
# ==========================================

def build_records(all_values):
    records = []

    for row in all_values[2:]:
        if len(row) >= 4 and any(row):
            records.append({
                "S/N": row[0],
                "Full Name": row[1],
                "Matric No": row[2],
                "Department": row[3],
            })

    return records


# ==========================================
# ADMIN AUTHENTICATION
# ==========================================

def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("admin_authenticated"):
            return jsonify({
                "status": "error",
                "message": "Unauthorized access."
            }), 401

        return function(*args, **kwargs)

    return wrapper


# ==========================================
# HOME PAGE
# ==========================================

@app.route("/", methods=["GET"])
def index():
    return render_template(
        "form.html",
        records=[],
        csrf_token=get_csrf_token(),
        session_label=SESSION_LABEL,
    )


# ==========================================
# ATTENDANCE SUBMISSION
# ==========================================

@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute")
def submit():
    if not verify_csrf_token():
        return jsonify({
            "status": "error",
            "message": "Invalid or expired session. Refresh the page and try again."
        }), 403

    matric_no = request.form.get("matric_no", "").strip()
    if not valid_matric(matric_no):
        return api_error("Enter your matric number in the format 2024/0142.", 400)
    if request.form.get("confirmed") != "true":
        return api_error("Check your name and confirm it is you before submitting.", 400)
    try:
        proof = confirmation_signer.loads(request.form.get("confirmation_token", ""), max_age=600)
        if not isinstance(proof, dict) or any((
            proof.get("matric") != matric_no,
            proof.get("browser") != confirmation_context(),
            proof.get("worksheet") != GOOGLE_WORKSHEET_NAME,
            proof.get("spreadsheet") != hashlib.sha256(GOOGLE_SHEET_URL.encode()).hexdigest(),
        )):
            return api_error("Look up your matric number again before confirming.", 403)
        student = roster_student(matric_no)
        if student is None or proof.get("record") != student_digest(student):
            return api_error("The student record changed. Look up your matric number again.", 409)
        full_name, department = student["full_name"], student["department"]
    except (BadSignature, SignatureExpired):
        return api_error("Your confirmation expired. Look up your matric number again.", 403)
    except RosterConflict:
        return api_error("This student record needs checking. Contact the course rep.", 409)
    except (GSpreadException, OSError, ValueError):
        logger.exception("Roster verification unavailable")
        return api_error("Unable to verify your name right now. Please try again.", 503)

    try:
        with sheet_lock:
            all_values = sheet.get_all_values()

            # Check duplicate matric numbers.
            for row in all_values[2:]:
                if len(row) >= 3:
                    existing_matric = row[2].strip().casefold()

                    if existing_matric == matric_no.casefold():
                        return jsonify({
                            "status": "error",
                            "message": (
                                "Attendance already recorded for this session."
                            )
                        }), 409

            # Calculate next serial number.
            existing_numbers = [
                int(row[0])
                for row in all_values[2:]
                if row and row[0].strip().isdigit()
            ]

            next_sn = (
                max(existing_numbers) + 1
                if existing_numbers
                else 1
            )

            # Append record to Google Sheets.
            sheet.append_row(
                [
                    next_sn,
                    full_name,
                    matric_no,
                    department,
                ],
                value_input_option="RAW"
            )

        return jsonify({
            "status": "success",
            "message": "Attendance recorded. You are on the list.",
            "student": student,
            "session_label": SESSION_LABEL
        }), 200

    except (GSpreadException, OSError):
        logger.exception("Attendance submission failed")

        return jsonify({
            "status": "error",
            "message": (
                "Unable to submit attendance right now. "
                "Please try again later."
            )
        }), 503


# ==========================================
# ADMIN LOGIN
# ==========================================

@app.route("/admin/login", methods=["POST"])
@limiter.limit("5 per minute")
def admin_login():
    if not verify_csrf_token():
        return jsonify({
            "status": "error",
            "message": "Invalid or expired session. Refresh the page and try again."
        }), 403

    data = request.get_json(silent=True) or {}

    submitted_pin = str(
        data.get("pin", "")
    ).strip()

    if not compare_digest(submitted_pin, ADMIN_PIN):
        return jsonify({
            "status": "error",
            "message": "Incorrect access code."
        }), 401

    session.clear()
    session.permanent = True
    session["admin_authenticated"] = True
    new_csrf = get_csrf_token()

    # Return URL only after successful verification.
    return jsonify({
        "status": "success",
        "message": "Admin login successful.",
        "redirect_url": GOOGLE_SHEET_URL,
        "csrf_token": new_csrf,
    }), 200


# ==========================================
# ADMIN RECORDS API
# ==========================================

@app.route("/admin/records", methods=["GET"])
@admin_required
def admin_records():
    try:
        records = build_records(
            sheet.get_all_values()
        )

        return jsonify({
            "status": "success",
            "total": len(records),
            "records": records
        }), 200

    except (GSpreadException, OSError):
        logger.exception(
            "Failed to fetch attendance records"
        )

        return jsonify({
            "status": "error",
            "message": "Unable to load records."
        }), 503


# ==========================================
# ADMIN LOGOUT
# ==========================================

@app.route("/admin/logout", methods=["POST"])
@admin_required
def admin_logout():
    if not verify_csrf_token():
        return jsonify({
            "status": "error",
            "message": "Invalid or expired session."
        }), 403

    session.clear()

    return jsonify({
        "status": "success",
        "message": "Logged out successfully."
    }), 200


# ==========================================
# HEALTH CHECK
# ==========================================

@app.route("/health", methods=["GET"])
def health():
    details = {"status": "ok", "service": "cybersec-attendance"}
    if app.config["RENDER_GIT_COMMIT"]:
        details["commit"] = app.config["RENDER_GIT_COMMIT"]
    return jsonify(details), 200


# ==========================================
# RUN SERVER
# ==========================================

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))

    debug = (
        os.getenv("FLASK_DEBUG", "false").lower()
        == "true"
    )

    app.run(
        host="0.0.0.0",
        port=port,
        debug=debug
    )
