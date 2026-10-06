from flask import Flask, render_template, request, jsonify
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from threading import Lock

app = Flask(__name__)
sheet_lock = Lock()  # stops two simultaneous submissions getting the same S/N

# -----------------------------
# Google Sheets Authentication
# -----------------------------
scope = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/drive"
]
creds = ServiceAccountCredentials.from_json_keyfile_name(
    "attendanceapp-467907-0f2fc3773dd4.json", scope
)
client = gspread.authorize(creds)
sheet = client.open("Attendance").worksheet("Sheet1")

# -----------------------------
# Helper: turn sheet rows into records
# Columns: A = S/N, B = Full Name, C = Matric No, D = Department
# -----------------------------
def build_records(all_values):
    records = []
    for row in all_values[2:]:  # data starts at row 3
        if len(row) >= 4 and any(row):
            records.append({
                "S/N": row[0],
                "Full Name": row[1],
                "Matric No": row[2],
                "Department": row[3],
            })
    return records

# -----------------------------
# FORM PAGE ROUTE
# -----------------------------
@app.route("/", methods=["GET"])
def index():
    records = build_records(sheet.get_all_values())
    return render_template("form.html", records=records)

# -----------------------------
# FORM SUBMISSION ROUTE
# -----------------------------
@app.route("/submit", methods=["POST"])
def submit():
    full_name = request.form.get("full_name", "").strip()
    matric_no = request.form.get("matric_no", "").strip()
    department = request.form.get("department", "").strip()

    if not full_name or not matric_no or not department:
        return jsonify({"status": "error", "message": "❌ All fields are required."})

    with sheet_lock:
        all_values = sheet.get_all_values()

        # Duplicate check (name is column B, matric is column C)
        for row in all_values[2:]:
            if len(row) >= 3:
                if (row[1].strip().lower() == full_name.lower() and
                        row[2].strip().lower() == matric_no.lower()):
                    return jsonify({"status": "error", "message": "❌ Record already exists."})

        # Next S/N = highest existing number + 1
        existing = [int(r[0]) for r in all_values[2:] if r and r[0].strip().isdigit()]
        next_sn = (max(existing) + 1) if existing else 1

        sheet.append_row([next_sn, full_name, matric_no, department])

        all_values = sheet.get_all_values()

    return jsonify({
        "status": "success",
        "message": "✅ Attendance submitted successfully.",
        "records": build_records(all_values)
    })

# -----------------------------
# RUN SERVER
# -----------------------------
if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5000)