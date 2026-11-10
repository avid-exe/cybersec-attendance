# 🛡️ CyberSec Attendance System

A modern, glassmorphic attendance management web application built with **Python, Flask, and Google Sheets** for students in the Cybersecurity Department.

The system simplifies student attendance registration through a responsive interface, automatically stores submissions in Google Sheets, prevents duplicate registrations, and provides PIN-protected access to the attendance spreadsheet.

## 🎯 Purpose

The **CyberSec Attendance System** was developed to simplify the collection, organization, and management of student attendance records within the Cybersecurity Department.

Instead of manually collecting student information, the application provides a centralized digital platform where students can register their attendance while department representatives manage records through Google Sheets.

The system focuses on simplicity, accessibility, efficient data handling, and secure administrative access.

## ✨ Key Features

### 🎨 Modern User Interface

- **Glassmorphic Design:** A visually appealing interface featuring frosted-glass effects and modern styling.
- **Responsive Layout:** Optimized for desktops, tablets, and smartphones.
- **Interactive Animations:** Custom visual effects, animated notifications, and an interactive ArcCursor.
- **Success Notifications:** Confirmation popup displayed after successful attendance registration.
- **User-Friendly Navigation:** Minimal interface designed for quick and straightforward submissions.
- **WhatsApp Support:** Direct contact option for students experiencing registration issues.

### 📊 Attendance Management

- **Google Sheets Integration:** Attendance submissions are automatically recorded in a connected Google spreadsheet.
- **Immediate Updates:** Successfully submitted records become available in Google Sheets without manual synchronization.
- **Duplicate Prevention:** Checks existing matriculation numbers to prevent repeated registrations.
- **Automatic Serial Numbers:** Generates sequential identification numbers for new attendance records.
- **Input Validation:** Ensures required fields are completed and validates input lengths and potentially unsafe spreadsheet values.
- **Persistent Storage:** Attendance records remain stored in Google Sheets.
- **Centralized Records:** Department representatives can manage and analyze attendance data from one spreadsheet.

### 🔐 Security & Authentication

- **Server-Side PIN Verification:** Administrative access codes are verified by Flask rather than exposed in frontend JavaScript.
- **Environment Variables:** Sensitive configuration values, including authentication credentials and access codes, are managed through environment variables.
- **Google Service Account Authentication:** Uses Google's supported authentication library to connect securely to Google Sheets.
- **Session Management:** Flask sessions maintain authenticated administrative access for a configured duration.
- **Protected Records API:** Attendance records retrieved through the application's administrative API require authentication.
- **Spreadsheet Access Control:** Google Sheets permissions can restrict access to authorized Google accounts.
- **Secure Configuration:** Supports HTTP-only session cookies and HTTPS-only cookies in production.

### 🔗 Protected Google Sheets Redirect

The application provides a **See Attendance List** button that allows authorized users to access the connected spreadsheet.

The process works as follows:

1. A user clicks **See Attendance List**.
2. An access-code popup appears.
3. The user enters the administrative PIN.
4. Flask verifies the PIN against the configured environment variable.
5. If verification succeeds, the Google Sheets URL is returned.
6. The spreadsheet opens in a **new browser tab**, keeping the attendance application open.
7. If verification fails, an error message appears and access is denied.

**Security note:** The PIN protects the application's redirect process, not the Google spreadsheet itself. Google Sheets sharing permissions must be configured separately to prevent unauthorized access through a copied link.

### ⚡ Performance & Reliability

- **Lightweight Backend:** Flask provides efficient request handling.
- **Asynchronous Frontend Requests:** JavaScript Fetch API enables form submissions without reloading the page.
- **Google Sheets API:** Handles spreadsheet reading and writing through `gspread`.
- **Error Handling:** Displays appropriate messages when submissions fail or external services are unavailable.
- **Health Check Endpoint:** Provides a `/health` endpoint for checking application availability.
- **Cloud Deployment:** Supports production hosting on Render using Gunicorn.

## 👥 Target Users

### Students

Students in the Cybersecurity Department can:

- Register attendance using their full name, matriculation number, and department.
- Submit information from mobile phones or computers.
- Receive immediate submission feedback.
- Avoid accidental duplicate registration.
- Contact the department representative when assistance is needed.

### Department Representatives

Authorized representatives can:

- Access attendance records through Google Sheets.
- Review submitted student information.
- Monitor registration activity.
- Organize and analyze attendance data.
- Export records for reporting or administrative purposes.

## 🛠️ Technology Stack

### Frontend

| Technology | Purpose |
|---|---|
| HTML5 | Application structure |
| CSS3 | Glassmorphic styling and responsive design |
| JavaScript | Form interactions, validation feedback, and authentication requests |
| Fetch API | Communication with the Flask backend |
| ArcCursor | Interactive cursor effects |

### Backend

| Technology | Purpose |
|---|---|
| Python | Primary programming language |
| Flask | Web framework and API endpoints |
| gspread | Google Sheets integration |
| google-auth | Google service account authentication |
| python-dotenv | Environment variable configuration |
| Flask Sessions | Administrative authentication state |

### Deployment

| Technology | Purpose |
|---|---|
| Gunicorn | Production WSGI server |
| Render | Cloud application hosting |
| Google Sheets | Attendance database and management interface |
| Google Cloud | API credentials and service account management |

## 📁 Project Structure

```text
cybersec-attendance/
│
├── app.py
├── requirements.txt
├── .env
├── .gitignore
│
├── templates/
│   └── form.html
│
├── static/
│   ├── style.css
│   └── arc-cursor.js
│
└── service-account.json
```

**Important:** The `.env` and service-account JSON files must never be committed to a public repository.

## 🚀 Getting Started

### Prerequisites

Before installation, ensure you have:

- Python 3.9 or newer
- Git
- A Google Cloud project
- Google Sheets API enabled
- A Google service account with spreadsheet access
- A Google spreadsheet for storing attendance records

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/cybersec-attendance.git
cd cybersec-attendance
```

Replace the example URL with your actual repository address.

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
venv\Scripts\activate
```

Or on Linux/macOS:

```bash
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install flask gspread google-auth python-dotenv gunicorn
```

You can also install the project's dependencies using:

```bash
pip install -r requirements.txt
```

Example `requirements.txt`:

```text
Flask
gspread
google-auth
python-dotenv
gunicorn
```

### 4. Configure Google Sheets

1. Open Google Cloud Console.
2. Create or select a project.
3. Enable the Google Sheets API and Google Drive API.
4. Create a service account.
5. Generate and download a JSON service-account key.
6. Store the credentials securely.
7. Share the attendance spreadsheet with the service account's email address, granting the necessary permissions.

The application expects the following worksheet structure:

| S/N | Full Name | Matric No | Department |
|---|---|---|---|
| 1 | Example Student | CSC/2026/001 | CyberSecurity |

The current backend assumes that the first two spreadsheet rows are reserved for headers or other non-student content, with attendance records beginning on row three.

### 5. Configure Environment Variables

Create a `.env` file in the project root.

```env
# Google Sheets
GOOGLE_CREDENTIALS_FILE=service-account.json
GOOGLE_SHEET_NAME=Attendance
GOOGLE_WORKSHEET_NAME=Sheet1
GOOGLE_SHEET_URL=https://docs.google.com/spreadsheets/d/YOUR_SPREADSHEET_ID/edit

# Flask Security
FLASK_SECRET_KEY=your_secure_random_secret
ADMIN_PIN=your_private_admin_access_code

# Application
PORT=5000
FLASK_DEBUG=false
COOKIE_SECURE=false
```

Generate a secure Flask secret:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

For HTTPS production deployments, set:

```env
COOKIE_SECURE=true
```

**Never expose the `.env` file, private access codes, or service-account credentials in GitHub or other public repositories.**

### 6. Run the Application

Start the development server:

```bash
python app.py
```

Open your browser and navigate to:

```text
http://localhost:5000
```

### 7. Production Deployment

The application supports deployment with Gunicorn:

```bash
gunicorn app:app
```

For Render, a suitable start command is:

```bash
gunicorn --bind 0.0.0.0:$PORT app:app
```

Configure the required environment variables in the Render dashboard.

For cloud deployment, `GOOGLE_CREDENTIALS_JSON` can be used to supply service-account credentials securely through environment variables instead of including the credentials file in the deployed repository.

## 📱 How to Use

### Submit Attendance

1. Open the CyberSec Attendance website.
2. Enter your full name.
3. Enter your matriculation number.
4. Confirm your department.
5. Click **Submit**.
6. Wait for the confirmation popup.

Once the submission succeeds, the information is recorded in Google Sheets.

### View Attendance Records

1. Click **See Attendance List**.
2. Enter the administrative access code.
3. Click **Submit**.
4. Wait for verification.
5. If successful, the connected Google Sheet opens in a new browser tab.

The original attendance website remains open.

## 🔧 Environment Configuration

| Variable | Description |
|---|---|
| `GOOGLE_CREDENTIALS_FILE` | Local path to the Google service-account JSON file |
| `GOOGLE_CREDENTIALS_JSON` | Alternative JSON credentials supplied through an environment variable |
| `GOOGLE_SHEET_NAME` | Name of the Google spreadsheet |
| `GOOGLE_WORKSHEET_NAME` | Name of the worksheet |
| `GOOGLE_SHEET_URL` | Spreadsheet URL returned after successful PIN verification |
| `FLASK_SECRET_KEY` | Secret used to sign Flask session cookies |
| `ADMIN_PIN` | Administrative access code |
| `COOKIE_SECURE` | Enables HTTPS-only session cookies |
| `FLASK_DEBUG` | Controls Flask development debugging |
| `PORT` | Application listening port |

## 🌐 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Displays the attendance registration page |
| POST | `/submit` | Validates and submits student attendance |
| POST | `/admin/login` | Verifies the administrative PIN |
| GET | `/admin/records` | Retrieves attendance records for authenticated administrators |
| POST | `/admin/logout` | Clears the administrative session |
| GET | `/health` | Returns application health status |

## 🛡️ Security Considerations

The application implements several basic security measures, but additional protections are recommended for public deployment.

- Apply rate limiting to administrative login attempts to reduce PIN guessing.
- Use strong administrative credentials.
- Keep Google Sheets permissions restricted to authorized users.
- Store credentials securely in environment variables.
- Enable HTTPS and secure session cookies in production.
- Consider CSRF protection for state-changing requests.
- Use an appropriate concurrency strategy if deploying multiple server workers.
- Avoid publicly exposing student attendance records.

## 🔮 Future Improvements

Potential enhancements include:

- Dedicated administrative dashboard
- Attendance search and filtering
- CSV and Excel export options
- Attendance statistics and visualizations
- Date-based attendance sessions
- Role-based administrative accounts
- Audit logs for administrative actions
- Improved login rate limiting and security monitoring

These features are proposed improvements and are not part of the current implementation.

## 📄 License

This project is intended to be distributed under the **MIT License**. See the `LICENSE` file for licensing terms if included in the repository.

## 🤝 Contributing

Contributions, suggestions, and improvements are welcome.

To contribute, fork the repository, create a feature branch, implement your changes, and submit a pull request.

## 📞 Support

For issues, questions, or suggestions, contact:

**Email:** avid.jys@gmail.com

## 🙏 Acknowledgments

- Built for the Cybersecurity Department.
- Designed to simplify student attendance registration.
- Powered by Flask and Google Sheets.
- Developed with an emphasis on accessibility, simplicity, and practical digital solutions.

---

**CyberSec Attendance System — Making student attendance simpler, smarter, and more accessible.**