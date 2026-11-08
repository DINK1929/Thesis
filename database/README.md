# Database (PostgreSQL & pgAdmin 4)

This folder contains the database initialization scripts and configuration for the Thesis project.

---

## 🗄️ Services & Access Details

| Service | Host Port | Internal Container Host | Default Database | Credentials |
|---|---|---|---|---|
| **PostgreSQL** | `5432` | `database:5432` | `thesis_db` | User: `thesis_user`<br>Password: `thesis_password` |
| **pgAdmin 4** | `5050` | `http://localhost:5050` | N/A | Email: `admin@thesis.com`<br>Password: `admin` |

---

## 🚀 How to Access pgAdmin 4

1. Open your web browser and navigate to:
   **[http://localhost:5050](http://localhost:5050)**
2. Log in with:
   - **Email:** `admin@thesis.com`
   - **Password:** `admin`
3. Expand **Servers** in the left sidebar:
   - You will see **Thesis PostgreSQL** already pre-configured.
   - When prompted for the database password, enter: `thesis_password` (you can check "Save Password").

---

## 📂 Initialization Scripts

Any `.sql` script placed inside the `init/` folder (`01-init.sql`) is automatically executed when the PostgreSQL container is first initialized.

