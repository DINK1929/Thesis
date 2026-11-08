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
    recording BOOLEAN DEFAULT FALSE,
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

-- Seed initial camera data matching the CCTV dashboard
INSERT INTO cameras (id, name, location, status, fps, resolution, stream_url, codec, recording)
VALUES 
    ('cam-1', 'Main Entrance', 'Gate A - North', 'online', 30, '1920x1080', '/static/img/placeholder_feed.svg', 'H.264', TRUE),
    ('cam-2', 'Parking Area', 'Lot B - West', 'online', 25, '1920x1080', '/static/img/placeholder_feed.svg', 'H.264', TRUE),
    ('cam-3', 'Lobby & Reception', 'Building 1 - Ground Floor', 'online', 30, '2560x1440', '/static/img/placeholder_feed.svg', 'H.265', TRUE),
    ('cam-4', 'Backyard / Perimeter', 'South Fence', 'standby', 15, '1280x720', '/static/img/placeholder_feed.svg', 'H.264', FALSE)
ON CONFLICT (id) DO NOTHING;

-- Seed sample system log
INSERT INTO system_logs (source, level, message)
VALUES ('system', 'INFO', 'Database initialized successfully for Thesis CCTV System.');

