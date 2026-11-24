-- Smart Classroom Devices Schema & Migration
-- Supports 2 Lights and 3 E-Fans (All binary ON / OFF)

-- 1. Normalized Smart Devices Table (Entity View)
CREATE TABLE IF NOT EXISTS smart_devices (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    device_type VARCHAR(50) NOT NULL, -- 'light', 'fan'
    status VARCHAR(20) DEFAULT 'OFF', -- 'ON', 'OFF'
    is_active BOOLEAN DEFAULT FALSE,  -- TRUE = ON, FALSE = OFF
    power_level INT DEFAULT 0,        -- 0 = OFF, 1 = ON
    pin_gpio INT,                     -- Hardware relay/microcontroller GPIO pin
    location VARCHAR(150),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Direct Column-based Classroom Device State Matrix
-- Dedicated BOOLEAN columns for the 2 Lights and 3 E-Fans (ON / OFF)
CREATE TABLE IF NOT EXISTS classroom_device_states (
    id SERIAL PRIMARY KEY,
    room_id VARCHAR(50) NOT NULL UNIQUE DEFAULT 'classroom-1',
    light_1 BOOLEAN NOT NULL DEFAULT FALSE, -- Light 1 ON / OFF
    light_2 BOOLEAN NOT NULL DEFAULT FALSE, -- Light 2 ON / OFF
    fan_1 BOOLEAN NOT NULL DEFAULT FALSE,   -- E-Fan 1 ON / OFF
    fan_2 BOOLEAN NOT NULL DEFAULT FALSE,   -- E-Fan 2 ON / OFF
    fan_3 BOOLEAN NOT NULL DEFAULT FALSE,   -- E-Fan 3 ON / OFF
    control_mode VARCHAR(20) NOT NULL DEFAULT 'manual', -- 'manual', 'automatic', 'scheduled'
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 3. Device Activity & Audit Logs Table
CREATE TABLE IF NOT EXISTS device_activity_logs (
    id SERIAL PRIMARY KEY,
    device_id VARCHAR(50) REFERENCES smart_devices(id) ON DELETE SET NULL,
    device_name VARCHAR(100),
    action VARCHAR(50) NOT NULL, -- 'TURN_ON', 'TURN_OFF', 'MODE_CHANGE'
    status_after VARCHAR(20),
    power_level_after INT,
    triggered_by VARCHAR(50) DEFAULT 'user', -- 'user', 'cctv_motion', 'automation', 'schedule'
    details TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 4. Seed 2 Lights and 3 E-Fans into smart_devices
INSERT INTO smart_devices (id, name, device_type, status, is_active, power_level, pin_gpio, location)
VALUES
    ('light-1', 'Light 1 (Front)', 'light', 'OFF', FALSE, 0, 18, 'Classroom - Front Board Area'),
    ('light-2', 'Light 2 (Rear)', 'light', 'OFF', FALSE, 0, 19, 'Classroom - Rear Area'),
    ('fan-1', 'E-Fan 1 (Left)', 'fan', 'OFF', FALSE, 0, 21, 'Classroom - Left Wall'),
    ('fan-2', 'E-Fan 2 (Center)', 'fan', 'OFF', FALSE, 0, 22, 'Classroom - Center Ceiling'),
    ('fan-3', 'E-Fan 3 (Right)', 'fan', 'OFF', FALSE, 0, 23, 'Classroom - Right Wall')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    device_type = EXCLUDED.device_type,
    pin_gpio = EXCLUDED.pin_gpio,
    location = EXCLUDED.location;

-- 5. Seed initial classroom state row with column defaults
INSERT INTO classroom_device_states (id, room_id, light_1, light_2, fan_1, fan_2, fan_3, control_mode)
VALUES (1, 'classroom-1', FALSE, FALSE, FALSE, FALSE, FALSE, 'manual')
ON CONFLICT (room_id) DO UPDATE SET
    light_1 = EXCLUDED.light_1,
    light_2 = EXCLUDED.light_2,
    fan_1 = EXCLUDED.fan_1,
    fan_2 = EXCLUDED.fan_2,
    fan_3 = EXCLUDED.fan_3;

-- 6. Seed initial log entry
INSERT INTO device_activity_logs (device_id, device_name, action, status_after, power_level_after, triggered_by, details)
VALUES (NULL, 'System', 'INITIALIZE', 'READY', 0, 'system', 'Smart device control initialized for 2 Lights and 3 E-Fans (ON/OFF).');
