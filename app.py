
import os
import json
import time
import secrets
import logging
from pathlib import Path
from collections import defaultdict, deque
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


# ==========================================
# ENVIRONMENT CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)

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
    SESSION_COOKIE_SECURE=(
        os.getenv("COOKIE_SECURE", "false").lower() == "true"
    ),
    PERMANENT_SESSION_LIFETIME=timedelta(hours=2),
    MAX_CONTENT_LENGTH=16 * 1024,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

sheet_lock = Lock()
rate_limit_lock = Lock()
rate_limit_buckets = defaultdict(deque)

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

sheet = client.open_by_url(
    GOOGLE_SHEET_URL
).worksheet(
    GOOGLE_WORKSHEET_NAME
)


# ==========================================
# SECURITY HELPERS
# ==========================================

def is_rate_limited(bucket_key, limit, window_seconds):
    """Return True if bucket_key has exceeded limit requests in window_seconds."""
    now = time.monotonic()
    with rate_limit_lock:
        timestamps = rate_limit_buckets[bucket_key]
        while timestamps and now - timestamps[0] >= window_seconds:
            timestamps.popleft()
        if len(timestamps) >= limit:
            return True
        timestamps.append(now)
        return False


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
    )


# ==========================================
# ATTENDANCE SUBMISSION
# ==========================================

@app.route("/submit", methods=["POST"])
def submit():
    client_ip = request.remote_addr or "unknown"
    if is_rate_limited(f"submit:{client_ip}", limit=10, window_seconds=60):
        return jsonify({
            "status": "error",
            "message": "Too many submissions. Wait a minute and try again."
        }), 429

    if not verify_csrf_token():
        return jsonify({
            "status": "error",
            "message": "Invalid or expired session. Refresh the page and try again."
        }), 403

    full_name = request.form.get(
        "full_name", ""
    ).strip()

    matric_no = request.form.get(
        "matric_no", ""
    ).strip()

    department = request.form.get(
        "department", ""
    ).strip()

    if not full_name or not matric_no or not department:
        return jsonify({
            "status": "error",
            "message": "All fields are required."
        }), 400

    if (
        len(full_name) > 120
        or len(matric_no) > 50
        or len(department) > 120
    ):
        return jsonify({
            "status": "error",
            "message": "One or more fields are too long."
        }), 400

    # Prevent spreadsheet formula injection.
    for value in (full_name, matric_no, department):
        if value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
            return jsonify({
                "status": "error",
                "message": "Invalid characters in input."
            }), 400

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
                                "This matric number "
                                "has already registered."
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
            "message": "Attendance recorded."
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
def admin_login():
    client_ip = request.remote_addr or "unknown"
    if is_rate_limited(f"admin_login:{client_ip}", limit=5, window_seconds=60):
        return jsonify({
            "status": "error",
            "message": "Too many attempts. Wait a minute and try again."
        }), 429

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
    return jsonify({
        "status": "ok",
        "service": "cybersec-attendance"
    }), 200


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
