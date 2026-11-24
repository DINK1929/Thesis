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

Any `.sql` script placed inside the `init/` folder (`01-init.sql`, `02-smart-devices.sql`) is automatically executed when the PostgreSQL container is first initialized.

---

## 💡 Smart Classroom Device Schema

### 1. `classroom_device_states` (Column Matrix)
Contains dedicated columns for the classroom's smart devices (all binary ON/OFF):
- `id` (SERIAL PRIMARY KEY)
- `room_id` (VARCHAR) - e.g. `'classroom-1'`
- `light_1` (BOOLEAN) - Front Light (ON/OFF)
- `light_2` (BOOLEAN) - Rear Light (ON/OFF)
- `fan_1` (BOOLEAN) - Left E-Fan (ON/OFF)
- `fan_2` (BOOLEAN) - Center E-Fan (ON/OFF)
- `fan_3` (BOOLEAN) - Right E-Fan (ON/OFF)
- `control_mode` (VARCHAR) - `'manual'`, `'automatic'`, `'scheduled'`
- `updated_at` (TIMESTAMP)

### 2. `smart_devices` (Normalized Relational Table)
Individual record for each device with metadata and pin mapping:
- `light-1`: Light 1 (Front) (GPIO 18)
- `light-2`: Light 2 (Rear) (GPIO 19)
- `fan-1`: E-Fan 1 (Left) (GPIO 21)
- `fan-2`: E-Fan 2 (Center) (GPIO 22)
- `fan-3`: E-Fan 3 (Right) (GPIO 23)

### 3. `device_activity_logs`
Audit log storing every state change, toggle, speed adjustment, and triggers from motion or user input.


