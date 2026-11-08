# 🚀 Project Services & Quick Links Guide

A quick reference guide with clickable links and simple explanations for all services running on this computer via Docker Desktop.

---

## 🌐 Quick Access Links

Click any of the links below in your browser while Docker is running:

| Service | Port | Link | Description |
|---|---|---|---|
| 📹 **CCTV Website (Flask)** | `5000` | [http://localhost:5000](http://localhost:5000) | CCTV surveillance web dashboard |
| ⚡ **FastAPI Backend** | `8000` | [http://localhost:8000](http://localhost:8000) | Core backend API welcome page |
| 📖 **FastAPI Swagger Docs** | `8000` | [http://localhost:8000/docs](http://localhost:8000/docs) | Interactive API testing documentation |
| 📑 **FastAPI ReDoc** | `8000` | [http://localhost:8000/redoc](http://localhost:8000/redoc) | Alternative API documentation |
| 🗄️ **pgAdmin 4 (Database UI)** | `5050` | [http://localhost:5050](http://localhost:5050) | Web-based database management interface |
| 🐘 **PostgreSQL Direct Port** | `5432` | `localhost:5432` | Direct database connection for apps/tools |

---

## 🔑 Login & Credentials

### 1. pgAdmin 4 (Web Database Manager)
- **URL:** [http://localhost:5050](http://localhost:5050)
- **Email:** `admin@thesis.com`
- **Password:** `admin123`
- **Connected Database:**
  - The server **`Thesis PostgreSQL`** is already pre-configured in the left panel.
  - When clicking it for the first time, it asks for the database password: enter **`thesis_password`** (check "Save password").

### 2. PostgreSQL Database
- **Host (Inside Docker network):** `database`
- **Host (From your PC / tools like DBeaver or Python):** `localhost`
- **Port:** `5432`
- **Database Name:** `thesis_db`
- **Username:** `thesis_user`
- **Password:** `thesis_password`

---

## 💡 Simple Explanation of the Services

Here is how the system works:

```
                  +--------------------------------+
                  |          Your Browser          |
                  +---------------+----------------+
                                  |
         +------------------------+------------------------+
         | (Port 5000)            | (Port 8000)            | (Port 5050)
         v                        v                        v
+-----------------+      +-----------------+      +-----------------+
|   cctv-website  | ---> |     backend     |      |     pgadmin     |
|     (Flask)     |      |    (FastAPI)    |      |    (pgAdmin 4)  |
+-----------------+      +--------+--------+      +--------+--------+
                                  |                        |
                                  | (Internal Network)     |
                                  v                        v
                         +----------------------------------+
                         |             database             |
                         |           (PostgreSQL)           |
                         +----------------------------------+
```

1. **`cctv-website` (Flask)**:
   - Runs the user-facing web dashboard on [http://localhost:5000](http://localhost:5000).
   - Shows live camera channels, motion logs, and system statuses.
   - Automatically talks to the FastAPI backend over Docker's internal network at `http://backend:8000`.

2. **`backend` (FastAPI)**:
   - High-performance API running on [http://localhost:8000](http://localhost:8000).
   - Provides REST endpoints, camera feeds, and health checks.
   - Connects to the PostgreSQL database using `postgresql://thesis_user:thesis_password@database:5432/thesis_db`.

3. **`database` (PostgreSQL)**:
   - Relational database storing camera definitions, recorded logs, and detection events.
   - Automatically initializes with initial tables and 4 CCTV cameras from `database/init/01-init.sql`.
   - Data is persisted in a Docker volume (`thesis_postgres_data`), so data is never lost when restarting.

4. **`pgadmin` (pgAdmin 4)**:
   - Open-source database management tool accessible via your browser at [http://localhost:5050](http://localhost:5050).
   - Allows you to view tables, run SQL queries, inspect records, and manage backups without needing terminal commands.

---

## 🔄 How Auto-Start on Computer Boot Works

You don't need to manually type commands every time you restart your PC:

1. **Docker Desktop starts with Windows:**
   - Docker Desktop is configured with `AutoStart: true` and is registered in Windows startup.
2. **Containers automatically start:**
   - All 4 containers have `restart: always` configured in `docker-compose.yml`.
3. Whenever your computer turns on and logs in, Docker automatically boots and starts `database`, `pgadmin`, `backend`, and `cctv-website`.

---

## 🛠️ Handy Double-Click Scripts

Located directly in this folder:

- **`start.bat`**: Double-click anytime you want to start or restart all containers.
- **`stop.bat`**: Double-click if you ever want to temporarily stop all containers.

---

## 🩺 Health Check Links

To test that everything is working properly:

- **Backend Health:** [http://localhost:8000/health](http://localhost:8000/health)
- **Flask Health:** [http://localhost:5000/api/health](http://localhost:5000/api/health)
- **Flask-to-Backend Status:** [http://localhost:5000/api/backend-status](http://localhost:5000/api/backend-status)
- **Camera List API:** [http://localhost:5000/api/cameras](http://localhost:5000/api/cameras)
