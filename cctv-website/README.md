# CCTV Website (Flask)

A Flask-based CCTV surveillance monitoring web interface designed for the Thesis project.

---

## Project Structure

```text
cctv-website/
├── .venv/               # Python virtual environment (isolated)
├── .env                 # Environment variables
├── .env.example         # Example configuration template
├── .gitignore           # Git ignore rules
├── requirements.txt     # Python package requirements
├── config.py            # Environment-based configuration (Dev / Prod / Test)
├── run.py               # Main application entry point
├── README.md            # Documentation
└── app/
    ├── __init__.py      # Flask application factory (create_app)
    ├── routes/
    │   ├── __init__.py
    │   ├── main.py      # Web page routes (Dashboard, Cameras, Logs, Settings)
    │   └── api.py       # REST API endpoints & backend status proxy
    ├── static/
    │   ├── css/
    │   │   └── style.css # Custom CCTV styling & video feed overlays
    │   └── js/
    │       └── main.js   # Live timestamps & status polling
    └── templates/
        ├── base.html     # Base dashboard layout with Tailwind CSS
        ├── index.html    # Main surveillance dashboard
        ├── cameras.html  # Dedicated camera channel list
        ├── logs.html     # Surveillance event logs
        ├── settings.html # Backend API & system settings
        └── 404.html      # Not found error page
```

---

## Quickstart

### 1. Activate the Virtual Environment

**Windows (PowerShell):**
```powershell
cd cctv-website
.\.venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```cmd
cd cctv-website
.\.venv\Scripts\activate.bat
```

### 2. Install Dependencies (Already installed in `.venv`)

```powershell
pip install -r requirements.txt
```

### 3. Run the Flask Application

```powershell
python run.py
```

The server will be available at:
**[http://127.0.0.1:5000](http://127.0.0.1:5000)**

---

## Available Endpoints

### Web Pages
- `/` - Main Surveillance Monitoring Dashboard
- `/cameras` - CCTV Camera Channels Grid
- `/logs` - Surveillance Event & Motion Detection Logs
- `/settings` - Integration & Connection Settings

### REST API
- `GET /api/health` - Flask service health check
- `GET /api/cameras` - CCTV camera list and stream metadata
- `GET /api/cameras/<camera_id>` - Camera details
- `GET /api/backend-status` - Checks connectivity with the FastAPI backend (`http://localhost:8000`)
