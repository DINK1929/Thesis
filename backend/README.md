# Thesis Backend API

FastAPI backend service with health check, CORS support, environment configuration, and automated tests.

---

## 📁 Project Structure

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app instance, CORS middleware, lifespan & routes
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes/
│   │       ├── __init__.py
│   │       └── health.py    # Health check endpoint
│   └── core/
│       ├── __init__.py
│       └── config.py        # Pydantic Settings & environment variables
├── tests/
│   ├── __init__.py
│   └── test_health.py       # Automated tests for health check & root endpoints
├── .env.example             # Template for environment variables
├── .gitignore               # Git ignore rules for Python
├── requirements.txt         # Project dependencies
├── run.py                   # Development server runner
└── README.md                # Documentation
```

---

## 🚀 Getting Started

### 1. Prerequisites
- Python 3.10+ (Python 3.12 is already configured in `.venv`)

### 2. Activate Virtual Environment

**Windows (PowerShell):**
```powershell
.\.venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```cmd
.\.venv\Scripts\activate.bat
```

*(Optional)* To reinstall or update dependencies:
```bash
pip install -r requirements.txt
```

---

## 🏃 Running the API

You can start the development server using either of the following commands:

### Option A: Using `run.py`
```bash
python run.py
```

### Option B: Using `uvicorn` directly
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The server will start at `http://localhost:8000`.

---

## 🩺 Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Application health check |
| `GET` | `/api/v1/health` | Versioned health check |
| `GET` | `/` | API welcome & root info |
| `GET` | `/docs` | Swagger interactive API documentation |
| `GET` | `/redoc` | ReDoc interactive API documentation |

### Health Check Response Example
```json
{
  "status": "ok",
  "app": "Thesis Backend API",
  "version": "0.1.0",
  "timestamp": "2026-11-08T10:35:41.839818+00:00"
}
```

---

## 🧪 Running Tests

To run the test suite:
```bash
pytest
```
