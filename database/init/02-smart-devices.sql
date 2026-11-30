-- Smart Classroom Devices Schema & Migration
-- Supports:
--   - Single Master Switch for Lights (controls 2 Lights: light_1, light_2)
--   - Single Master Switch for E-Fans (controls 4 E-Fans: fan_1, fan_2, fan_3, fan_4)
--   - Always-On CCTV with Start/End Detection (cctv_detection_active)
--   - Enableable/Disableable Time-Based Auto-Shutoff Schedule (default 19:00:00 / 7:00 PM)

-- 1. Normalized Smart Devices Table (Hardware GPIO Nodes)
CREATE TABLE IF NOT EXISTS smart_devices (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    device_type VARCHAR(50) NOT NULL, -- 'light', 'fan'
    status VARCHAR(20) DEFAULT 'OFF', -- 'ON', 'OFF'
    is_active BOOLEAN DEFAULT FALSE,  -- TRUE = ON, FALSE = OFF
    power_level INT DEFAULT 0,        -- 0 = OFF, 1 = ON
    pin_gpio INT,                     -- Hardware relay/ESP32 GPIO pin
    location VARCHAR(150),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Direct Column-based Classroom Device State Matrix
CREATE TABLE IF NOT EXISTS classroom_device_states (
    id SERIAL PRIMARY KEY,
    room_id VARCHAR(50) NOT NULL UNIQUE DEFAULT 'classroom-1',
    lights_on BOOLEAN NOT NULL DEFAULT FALSE,             -- Unified Lights Switch (ON/OFF)
    fans_on BOOLEAN NOT NULL DEFAULT FALSE,               -- Unified E-Fans Switch (ON/OFF)
    light_1 BOOLEAN NOT NULL DEFAULT FALSE,               -- Light 1 ON / OFF
    light_2 BOOLEAN NOT NULL DEFAULT FALSE,               -- Light 2 ON / OFF
    fan_1 BOOLEAN NOT NULL DEFAULT FALSE,                 -- E-Fan 1 ON / OFF
    fan_2 BOOLEAN NOT NULL DEFAULT FALSE,                 -- E-Fan 2 ON / OFF
    fan_3 BOOLEAN NOT NULL DEFAULT FALSE,                 -- E-Fan 3 ON / OFF
    fan_4 BOOLEAN NOT NULL DEFAULT FALSE,                 -- E-Fan 4 ON / OFF
    cctv_always_on BOOLEAN NOT NULL DEFAULT TRUE,         -- CCTV stays ALWAYS ON
    cctv_detection_active BOOLEAN NOT NULL DEFAULT FALSE, -- Detection Started (TRUE) / Ended (FALSE)
    cctv_detection_target VARCHAR(30) NOT NULL DEFAULT 'both', -- 'vaping', 'phone_use', 'both'
    control_mode VARCHAR(20) NOT NULL DEFAULT 'manual',   -- 'manual', 'automatic', 'scheduled'
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Ensure columns exist on upgraded databases
ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS lights_on BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS fans_on BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS fan_4 BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS cctv_always_on BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS cctv_detection_active BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS cctv_detection_target VARCHAR(30) NOT NULL DEFAULT 'both';

-- 3. Time-Based Auto-Shutoff Schedule Table
CREATE TABLE IF NOT EXISTS device_schedules (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL DEFAULT 'Evening Auto-Shutoff (7:00 PM)',
    target_devices VARCHAR(100) NOT NULL DEFAULT 'LIGHTS_FANS_CCTV_DETECTION',
    action VARCHAR(50) NOT NULL DEFAULT 'OFF',
    trigger_time VARCHAR(20) NOT NULL DEFAULT '19:00:00',
    days_of_week VARCHAR(50) NOT NULL DEFAULT 'ALL',
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    last_triggered TIMESTAMP WITH TIME ZONE,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE device_schedules ADD COLUMN IF NOT EXISTS last_triggered TIMESTAMP WITH TIME ZONE;
ALTER TABLE device_schedules ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP;

-- 4. Device Activity & Audit Logs Table
CREATE TABLE IF NOT EXISTS device_activity_logs (
    id SERIAL PRIMARY KEY,
    device_id VARCHAR(50) REFERENCES smart_devices(id) ON DELETE SET NULL,
    device_name VARCHAR(100),
    action VARCHAR(50) NOT NULL,
    status_after VARCHAR(20),
    power_level_after INT,
    triggered_by VARCHAR(50) DEFAULT 'user',
    details TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 4b. Tapo Smart Wi-Fi Plug Configuration Table (Single Plug controlling all 4 E-Fans)
CREATE TABLE IF NOT EXISTS tapo_plug_config (
    id SERIAL PRIMARY KEY,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    plug_ip VARCHAR(64) NOT NULL DEFAULT '',
    username VARCHAR(150) NOT NULL DEFAULT '',
    password VARCHAR(255) NOT NULL DEFAULT '',
    plug_model VARCHAR(32) NOT NULL DEFAULT 'generic',
    plug_name VARCHAR(150),
    mac_address VARCHAR(64),
    last_sync_ok BOOLEAN DEFAULT FALSE,
    last_error TEXT,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO tapo_plug_config (id, enabled, plug_ip, username, password, plug_model)
VALUES (1, FALSE, '', '', '', 'generic')
ON CONFLICT (id) DO NOTHING;

-- 4c. Tuya Wi-Fi Smart Wall Switches Configuration Table (Controls the 2 Classroom Lights)
CREATE TABLE IF NOT EXISTS tuya_lights_config (
    id SERIAL PRIMARY KEY,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    switch_1_id VARCHAR(100) NOT NULL DEFAULT '',
    switch_1_ip VARCHAR(64) NOT NULL DEFAULT '',
    switch_1_key VARCHAR(128) NOT NULL DEFAULT '',
    switch_1_version VARCHAR(16) NOT NULL DEFAULT 'auto',
    switch_1_dps VARCHAR(32) NOT NULL DEFAULT '1',
    switch_1_detected_version VARCHAR(16),
    switch_1_last_sync_ok BOOLEAN DEFAULT FALSE,
    switch_1_last_error TEXT,
    switch_2_id VARCHAR(100) NOT NULL DEFAULT '',
    switch_2_ip VARCHAR(64) NOT NULL DEFAULT '',
    switch_2_key VARCHAR(128) NOT NULL DEFAULT '',
    switch_2_version VARCHAR(16) NOT NULL DEFAULT 'auto',
    switch_2_dps VARCHAR(32) NOT NULL DEFAULT '1',
    switch_2_detected_version VARCHAR(16),
    switch_2_last_sync_ok BOOLEAN DEFAULT FALSE,
    switch_2_last_error TEXT,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO tuya_lights_config (id, enabled)
VALUES (1, FALSE)
ON CONFLICT (id) DO NOTHING;

-- 5. Seed 2 Lights (ESP32 Breaker) and 4 E-Fans (Tapo Smart Wi-Fi Plug) into smart_devices
INSERT INTO smart_devices (id, name, device_type, status, is_active, power_level, pin_gpio, location)
VALUES
    ('light-1', 'Light 1 (Front)', 'light', 'OFF', FALSE, 0, 18, 'Classroom - Front Board Area'),
    ('light-2', 'Light 2 (Rear)', 'light', 'OFF', FALSE, 0, 19, 'Classroom - Rear Area'),
    ('fan-1', 'E-Fan 1 (Front Left)', 'fan', 'OFF', FALSE, 0, NULL, 'Classroom - Front Left Wall'),
    ('fan-2', 'E-Fan 2 (Front Right)', 'fan', 'OFF', FALSE, 0, NULL, 'Classroom - Front Right Wall'),
    ('fan-3', 'E-Fan 3 (Rear Left)', 'fan', 'OFF', FALSE, 0, NULL, 'Classroom - Rear Left Wall'),
    ('fan-4', 'E-Fan 4 (Rear Right)', 'fan', 'OFF', FALSE, 0, NULL, 'Classroom - Rear Right Wall')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    device_type = EXCLUDED.device_type,
    pin_gpio = EXCLUDED.pin_gpio,
    location = EXCLUDED.location;

-- 6. Seed initial classroom state row
INSERT INTO classroom_device_states (
    id, room_id, lights_on, fans_on, light_1, light_2, fan_1, fan_2, fan_3, fan_4,
    cctv_always_on, cctv_detection_active, control_mode
)
VALUES (1, 'classroom-1', FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, TRUE, FALSE, 'manual')
ON CONFLICT (room_id) DO NOTHING;

-- 7. Seed default 7:00 PM Auto-Shutoff schedule
INSERT INTO device_schedules (id, name, target_devices, action, trigger_time, days_of_week, enabled)
VALUES (1, 'Evening Auto-Shutoff (7:00 PM)', 'LIGHTS_FANS_CCTV_DETECTION', 'OFF', '19:00:00', 'ALL', TRUE)
ON CONFLICT (id) DO NOTHING;

-- 8. Seed initial log entry
INSERT INTO device_activity_logs (device_id, device_name, action, status_after, power_level_after, triggered_by, details)
VALUES (NULL, 'System', 'INITIALIZE', 'READY', 0, 'system', 'Smart Classroom initialized: Single Lights switch, Single E-Fans switch, Always-On CCTV Detection, and 7:00 PM Auto-Shutoff.');
