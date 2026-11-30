-- Thesis Database Initialization Script
-- Automatically executed on first PostgreSQL startup

CREATE TABLE IF NOT EXISTS cameras (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    location VARCHAR(150),
    status VARCHAR(20) DEFAULT 'online',
    fps INT DEFAULT 30,
    resolution VARCHAR(30) DEFAULT '1920x1080',
    stream_url TEXT,
    codec VARCHAR(20) DEFAULT 'H.264',
    recording BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS detection_events (
    id SERIAL PRIMARY KEY,
    camera_id VARCHAR(50) REFERENCES cameras(id) ON DELETE SET NULL,
    event_type VARCHAR(50) NOT NULL, -- e.g. 'motion', 'person', 'vehicle', 'intrusion'
    confidence NUMERIC(5, 2) DEFAULT 0.00,
    snapshot_path TEXT,
    description TEXT,
    detected_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS system_logs (
    id SERIAL PRIMARY KEY,
    source VARCHAR(50) NOT NULL, -- e.g. 'backend', 'cctv-website', 'system'
    level VARCHAR(20) DEFAULT 'INFO',
    message TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Seed initial camera data (CCTV cameras operate Always-On 24/7)
INSERT INTO cameras (id, name, location, status, fps, resolution, stream_url, codec, recording)
VALUES
    ('cam-1', 'Classroom Main View', 'Classroom 1 - Front Ceiling', 'online', 30, '1920x1080', '/static/img/placeholder_feed.svg', 'H.264', TRUE),
    ('cam-2', 'Classroom Rear Angle', 'Classroom 1 - Rear Corner', 'online', 25, '1920x1080', '/static/img/placeholder_feed.svg', 'H.264', TRUE),
    ('cam-3', 'Entrance & Corridor', 'Hallway - Door A', 'online', 30, '2560x1440', '/static/img/placeholder_feed.svg', 'H.265', TRUE),
    ('cam-4', 'Perimeter Monitor', 'Building Exterior - East', 'online', 25, '1920x1080', '/static/img/placeholder_feed.svg', 'H.264', TRUE)
ON CONFLICT (id) DO UPDATE SET
    status = 'online',
    recording = TRUE;

-- Seed sample system log
INSERT INTO system_logs (source, level, message)
VALUES ('system', 'INFO', 'Database initialized successfully for Thesis Smart Classroom & CCTV System.');

-- =============================================================
-- SMART CLASSROOM DEVICES (2 Lights [1 Switch], 4 E-Fans [1 Switch], Always-On CCTV Detection)
-- =============================================================

-- 1. Normalized Smart Devices Table (Hardware Relay Mapping)
CREATE TABLE IF NOT EXISTS smart_devices (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    device_type VARCHAR(50) NOT NULL, -- 'light', 'fan'
    status VARCHAR(20) DEFAULT 'OFF', -- 'ON', 'OFF'
    is_active BOOLEAN DEFAULT FALSE,
    power_level INT DEFAULT 0,        -- 0 = OFF, 1 = ON
    pin_gpio INT,                     -- Microcontroller / relay GPIO pin
    location VARCHAR(150),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Direct Column-based Classroom State Matrix
CREATE TABLE IF NOT EXISTS classroom_device_states (
    id SERIAL PRIMARY KEY,
    room_id VARCHAR(50) NOT NULL UNIQUE DEFAULT 'classroom-1',
    lights_on BOOLEAN NOT NULL DEFAULT FALSE,             -- Master switch for Lights (2 Lights)
    fans_on BOOLEAN NOT NULL DEFAULT FALSE,               -- Master switch for E-Fans (4 E-Fans)
    light_1 BOOLEAN NOT NULL DEFAULT FALSE,               -- Light 1 ON / OFF
    light_2 BOOLEAN NOT NULL DEFAULT FALSE,               -- Light 2 ON / OFF
    fan_1 BOOLEAN NOT NULL DEFAULT FALSE,                 -- E-Fan 1 ON / OFF
    fan_2 BOOLEAN NOT NULL DEFAULT FALSE,                 -- E-Fan 2 ON / OFF
    fan_3 BOOLEAN NOT NULL DEFAULT FALSE,                 -- E-Fan 3 ON / OFF
    fan_4 BOOLEAN NOT NULL DEFAULT FALSE,                 -- E-Fan 4 ON / OFF
    cctv_always_on BOOLEAN NOT NULL DEFAULT TRUE,         -- CCTV camera feed always ON
    cctv_detection_active BOOLEAN NOT NULL DEFAULT FALSE, -- AI/Motion detection Started (TRUE) or Ended (FALSE)
    cctv_detection_target VARCHAR(30) NOT NULL DEFAULT 'both', -- 'vaping', 'phone_use', 'both'
    control_mode VARCHAR(20) NOT NULL DEFAULT 'manual',   -- 'manual', 'automatic', 'scheduled'
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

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

-- 8. Seed initial activity log
INSERT INTO device_activity_logs (device_id, device_name, action, status_after, power_level_after, triggered_by, details)
VALUES (NULL, 'System', 'INITIALIZE', 'READY', 0, 'system', 'Smart Classroom initialized: Single Lights switch, Single E-Fans switch, Always-On CCTV Detection, and 7:00 PM Auto-Shutoff.');
