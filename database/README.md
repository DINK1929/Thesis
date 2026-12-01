# Database (PostgreSQL & pgAdmin 4)

This folder contains the database initialization scripts and configuration for the Thesis project.

---

## 🗄️ Services & Access Details

| Service | Host Port | Internal Container Host | Default Database | Credentials |
|---|---|---|---|---|
| **PostgreSQL** | `5432` | `database:5432` | `thesis_db` | User: `thesis_user`<br>Password: `thesis_password` |
| **pgAdmin 4** | `5050` | `http://localhost:5050` | N/A | Email: `admin@thesis.com`<br>Password: `admin123` |

---

## 🚀 How to Access pgAdmin 4

1. Open your web browser and navigate to:
   **[http://localhost:5050](http://localhost:5050)**
2. Log in with:
   - **Email:** `admin@thesis.com`
   - **Password:** `admin123`
3. Expand **Servers** in the left sidebar:
   - You will see **Thesis PostgreSQL** already pre-configured.
   - When prompted for the database password, enter: `thesis_password` (you can check "Save Password").

---

## 📂 Initialization Scripts

Any `.sql` script placed inside the `init/` folder (`01-init.sql`, `02-smart-devices.sql`) is automatically executed when the PostgreSQL container is first initialized. In addition, the FastAPI backend ensures schema tables and columns are synchronized at startup.

---

## 💡 Smart Classroom Device Schema

### 1. `classroom_device_states` (Classroom Control Matrix)
Contains the real-time state for the classroom:
- `id` (SERIAL PRIMARY KEY)
- `room_id` (VARCHAR) - `'classroom-1'`
- `lights_on` (BOOLEAN) - Unified Master Switch for Classroom Lights (ON/OFF)
- `fans_on` (BOOLEAN) - Unified Master Switch for Classroom E-Fans (ON/OFF)
- `light_1`, `light_2` (BOOLEAN) - Front & Rear Light states (synchronized with `lights_on`)
- `fan_1`, `fan_2`, `fan_3`, `fan_4` (BOOLEAN) - All 4 E-Fan states (synchronized with `fans_on`)
- `cctv_always_on` (BOOLEAN) - CCTV video stream stays ALWAYS ON (`TRUE`)
- `cctv_detection_active` (BOOLEAN) - AI/Motion detection state (`TRUE` = Started, `FALSE` = Ended)
- `cctv_detection_target` (VARCHAR) - Detection mode (`'vaping'`, `'phone_use'`, `'both'`)
- `control_mode` (VARCHAR) - `'manual'`, `'automatic'`, `'scheduled'`
- `updated_at` (TIMESTAMP)

### 2. `device_schedules` (Time-Based Auto-Shutoff)
Stores the automated shutoff rules:
- `id` (SERIAL PRIMARY KEY)
- `name` (VARCHAR) - e.g., `'Evening Auto-Shutoff (7:00 PM)'`
- `target_devices` (VARCHAR) - `'LIGHTS_FANS_CCTV_DETECTION'`
- `action` (VARCHAR) - `'OFF'`
- `trigger_time` (VARCHAR) - Default `'19:00:00'` (7:00 PM)
- `enabled` (BOOLEAN) - Whether the time-based switch is enabled (`TRUE`) or disabled (`FALSE`)
- `last_triggered` (TIMESTAMP)

### 3. `smart_devices` (Hardware Relay Mapping)
Individual hardware node record for ESP32 relay wiring:
- `light-1`: Light 1 (Front) (GPIO 18)
- `light-2`: Light 2 (Rear) (GPIO 19)
- `fan-1`: E-Fan 1 (Front Left) (Tapo Smart Wi-Fi Plug)
- `fan-2`: E-Fan 2 (Front Right) (Tapo Smart Wi-Fi Plug)
- `fan-3`: E-Fan 3 (Rear Left) (Tapo Smart Wi-Fi Plug)
- `fan-4`: E-Fan 4 (Rear Right) (Tapo Smart Wi-Fi Plug)

### 4. `device_activity_logs`
Audit log storing every switch toggle, CCTV detection start/end, schedule update, and 7:00 PM auto-shutoff execution.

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
