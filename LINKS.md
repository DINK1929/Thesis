# 🔗 Quick Links & Services Reference

A handy cheat-sheet for accessing and managing your thesis services.

---

## 🌐 Web Service Links

| Name | Port | Clickable Link | What It Does |
|---|---|---|---|
| **CCTV Website** | `5000` | [http://localhost:5000](http://localhost:5000) | CCTV surveillance dashboard & AI detection |
| **Smart Devices Control** | `5000` | [http://localhost:5000/devices](http://localhost:5000/devices) | 2 Lights & 3 Fans control center |
| **AI Incident Approvals** | `5000` | [http://localhost:5000/incidents](http://localhost:5000/incidents) | Violation notifications, 3-day archive & PDF export |
| **FastAPI Backend** | `8000` | [http://localhost:8000](http://localhost:8000) | Main FastAPI service |
| **Interactive Docs (Swagger)** | `8000` | [http://localhost:8000/docs](http://localhost:8000/docs) | Interactive API explorer & tester |
| **Interactive Docs (ReDoc)** | `8000` | [http://localhost:8000/redoc](http://localhost:8000/redoc) | Alternative API documentation |
| **pgAdmin 4 (Database UI)** | `5050` | [http://localhost:5050](http://localhost:5050) | Open-source PostgreSQL database manager |
| **PostgreSQL Connection** | `5432` | `localhost:5432` | Raw DB connection for code & external tools |

---

## 🩺 Diagnostic & Health Links

- **FastAPI Health Check:** [http://localhost:8000/health](http://localhost:8000/health)
- **FastAPI Versioned Health:** [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health)
- **Flask CCTV Health Check:** [http://localhost:5000/api/health](http://localhost:5000/api/health)
- **Flask-to-FastAPI Connection Test:** [http://localhost:5000/api/backend-status](http://localhost:5000/api/backend-status)
- **CCTV Cameras JSON API:** [http://localhost:5000/api/cameras](http://localhost:5000/api/cameras)

---

## 🔐 Credentials Cheat Sheet

### pgAdmin 4 Web Interface
- **Link:** [http://localhost:5050](http://localhost:5050)
- **Email:** `admin@thesis.com`
- **Password:** `admin123`

### PostgreSQL Server (Pre-configured in pgAdmin)
- **Server Name in pgAdmin:** `Thesis PostgreSQL`
- **Host:** `database` (or `localhost` if connecting from your PC)
- **Port:** `5432`
- **Database:** `thesis_db`
- **Username:** `thesis_user`
- **Password:** `thesis_password`

---

## 💡 Simple Explanation of How Everything Connects

1. **Flask (`cctv-website`)** displays the frontend monitoring UI at `http://localhost:5000`.
2. When Flask needs backend data, it talks directly to **FastAPI (`backend`)** using `http://backend:8000`.
3. **FastAPI (`backend`)** connects to **PostgreSQL (`database`)** to read and write camera information, logs, and events.
4. **pgAdmin 4 (`pgadmin`)** provides a friendly web interface at `http://localhost:5050` where you can view tables, write queries, and manage the database.
5. All 4 services are linked together inside a private Docker bridge network (`thesis_network`).

---

## ⚡ Controls & Startup

- **Auto-Boot:** Enabled via Docker Desktop startup + `restart: always`. When you turn on your PC, all 4 services start automatically.
- **Start Services:** Double-click `start.bat` in the root folder.
- **Stop Services:** Double-click `stop.bat` in the root folder.

