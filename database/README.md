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

### 4. `device_schedules` (Time-based Automation)
Handles the 7:00 PM auto-shutoff routine.

---

## 🚨 CCTV AI Detection Incidents & Approval Schema

### 5. `ai_detection_incidents` (Violation Approvals & 3-Day Archive)
Stores detected violations from the **2 Classroom CCTV Cameras** (`cam-1` Front, `cam-2` Rear):
- `id` (VARCHAR PRIMARY KEY) - e.g. `INC-20261124-001`
- `camera_id` (VARCHAR) - References `cam-1` or `cam-2`
- `camera_name` (VARCHAR)
- `violation_type` (VARCHAR) - `'Vaping'` or `'Unauthorized Use of Smartphone'`
- `confidence` (NUMERIC) - AI vision confidence score (e.g. 95.4%)
- `screenshot_url` (TEXT) - Evidence screenshot with bounding box
- `status` (VARCHAR) - `'PENDING'`, `'APPROVED'`, `'DECLINED'`
- `detected_at` (TIMESTAMP)
- `reviewed_at` (TIMESTAMP)
- `expires_at` (TIMESTAMP) - Automatically set to `approved_at + 3 days`
- `reviewer` (VARCHAR)
- `notes` (TEXT)

#### Retention & Privacy Rules:
- **When Declined**: Deleted permanently and immediately.
- **When Approved**: Saved for **3 days**, exportable as official **PDF Incident Report**, and purged automatically after 3 days.
Automated schedules for smart devices:
- `id`: Primary key
- `name`: e.g. `'Evening Auto-Shutoff (7:00 PM)'`
- `target_devices`: `'ALL'` or specific device ID
- `action`: `'OFF'` or `'ON'`
- `trigger_time`: `'19:00:00'` (7:00 PM)
- `days_of_week`: `'ALL'`
- `enabled`: `TRUE` / `FALSE`



