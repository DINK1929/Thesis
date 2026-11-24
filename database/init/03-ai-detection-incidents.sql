-- =============================================================
-- AI DETECTION INCIDENTS & APPROVAL SYSTEM SCHEMA
-- =============================================================
-- Detects violations from 2 CCTV Cameras:
-- 1. 'Vaping'
-- 2. 'Unauthorized Use of Smartphone'
--
-- Lifecycle & Policy:
-- - Detected -> Saved as 'PENDING' with screenshot
-- - When Declined -> Deleted immediately
-- - When Approved -> Saved for 3 days retention, exportable as PDF
-- - After 3 days -> Automatically deleted
-- =============================================================

CREATE TABLE IF NOT EXISTS ai_detection_incidents (
    id VARCHAR(64) PRIMARY KEY,
    camera_id VARCHAR(50) REFERENCES cameras(id) ON DELETE SET NULL,
    camera_name VARCHAR(100) NOT NULL,
    violation_type VARCHAR(100) NOT NULL, -- 'Vaping', 'Unauthorized Use of Smartphone'
    confidence NUMERIC(5, 2) DEFAULT 0.00,
    screenshot_url TEXT NOT NULL,
    status VARCHAR(20) DEFAULT 'PENDING', -- 'PENDING', 'APPROVED', 'DECLINED'
    detected_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE,  -- Current timestamp + 3 days when approved
    reviewer VARCHAR(100),
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_incidents_status ON ai_detection_incidents(status);
CREATE INDEX IF NOT EXISTS idx_incidents_expires ON ai_detection_incidents(expires_at);

-- Cleanup function to purge approved records older than 3 days
CREATE OR REPLACE FUNCTION purge_expired_approved_incidents() 
RETURNS INTEGER AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM ai_detection_incidents
    WHERE status = 'APPROVED'
      AND expires_at IS NOT NULL 
      AND expires_at <= CURRENT_TIMESTAMP;
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$ LANGUAGE plpgsql;
