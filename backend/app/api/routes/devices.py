from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any
import asyncio
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
import psycopg
from psycopg.rows import dict_row

from app.core.config import settings
from app.services.camera_stream import camera_stream_manager
from app.services.tapo_plug import TapoPlugService
from app.services.tuya_lights import TuyaLightsService

# Local timezone (UTC+8 / Asia/Manila)
LOCAL_TZ = timezone(timedelta(hours=8))

router = APIRouter(prefix="/devices", tags=["Smart Classroom Devices"])


# -------------------------------------------------------------
# Data Models / Pydantic Schemas
# -------------------------------------------------------------

class SmartDevice(BaseModel):
    id: str = Field(..., description="Unique device identifier (e.g. 'light-1', 'fan-1')")
    name: str = Field(..., description="Human-readable device name")
    device_type: str = Field(..., description="'light' or 'fan'")
    status: str = Field(default="OFF", description="'ON' or 'OFF'")
    is_active: bool = Field(default=False, description="True if powered on, False if off")
    power_level: int = Field(default=0, description="0 = OFF, 1 = ON")
    pin_gpio: Optional[int] = Field(None, description="Microcontroller GPIO / Relay pin number")
    location: Optional[str] = Field(None, description="Physical location in classroom")
    updated_at: str = Field(default_factory=lambda: datetime.now(LOCAL_TZ).isoformat())


class DeviceUpdateRequest(BaseModel):
    status: Optional[str] = Field(None, description="'ON' or 'OFF'")
    is_active: Optional[bool] = Field(None, description="Power state")
    power_level: Optional[int] = Field(None, ge=0, le=1, description="Binary power state (0=OFF, 1=ON)")


class GroupSwitchRequest(BaseModel):
    is_active: Optional[bool] = Field(None, description="Set ON/OFF explicitly; omit to toggle")


DETECTION_TARGET_LABELS: Dict[str, str] = {
    "vaping": "Vaping",
    "phone_use": "Unauthorized Phone Use",
    "both": "Both (Vaping & Phone Use)",
}


def normalize_detection_target(value: str) -> str:
    """Normalizes detection target names to 'vaping', 'phone_use', or 'both'."""
    cleaned = value.strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "vaping": "vaping",
        "vape": "vaping",
        "phone_use": "phone_use",
        "phone": "phone_use",
        "smartphone": "phone_use",
        "unauthorized_phone_use": "phone_use",
        "unautorize_phone_use": "phone_use",
        "both": "both",
        "all": "both",
    }
    if cleaned not in aliases:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid detection target. Choose 'vaping', 'phone_use', or 'both'.",
        )
    return aliases[cleaned]


class CCTVDetectionRequest(BaseModel):
    active: Optional[bool] = Field(None, description="True to Start Detection, False to End Detection")
    target: Optional[str] = Field(None, description="What to detect: 'vaping', 'phone_use', or 'both'")
    mode: Optional[str] = Field(None, description="Alias for target ('vaping', 'smartphone', or 'both')")


class ClassroomDeviceStates(BaseModel):
    room_id: str = Field(default="classroom-1", description="Room identifier")
    lights_on: bool = Field(default=False, description="Unified Lights switch (controls 2 Lights)")
    fans_on: bool = Field(default=False, description="Unified E-Fans switch (controls 4 E-Fans)")
    light_1: bool = Field(default=False, description="Front Light power state (ON/OFF)")
    light_2: bool = Field(default=False, description="Rear Light power state (ON/OFF)")
    fan_1: bool = Field(default=False, description="E-Fan 1 power state (ON/OFF)")
    fan_2: bool = Field(default=False, description="E-Fan 2 power state (ON/OFF)")
    fan_3: bool = Field(default=False, description="E-Fan 3 power state (ON/OFF)")
    fan_4: bool = Field(default=False, description="E-Fan 4 power state (ON/OFF)")
    cctv_always_on: bool = Field(default=True, description="CCTV camera stream is always ON")
    cctv_detection_active: bool = Field(default=False, description="CCTV motion/AI detection active state")
    cctv_detection_target: str = Field(default="both", description="Detection target: 'vaping', 'phone_use', or 'both'")
    cctv_1: bool = Field(default=True, description="Classroom CCTV 1 Power State (ON/OFF)")
    cctv_2: bool = Field(default=True, description="Classroom CCTV 2 Power State (ON/OFF)")
    control_mode: str = Field(default="manual", description="'manual', 'automatic', or 'scheduled'")
    updated_at: str = Field(default_factory=lambda: datetime.now(LOCAL_TZ).isoformat())


class ClassroomStateUpdateRequest(BaseModel):
    lights_on: Optional[bool] = None
    fans_on: Optional[bool] = None
    light_1: Optional[bool] = None
    light_2: Optional[bool] = None
    fan_1: Optional[bool] = None
    fan_2: Optional[bool] = None
    fan_3: Optional[bool] = None
    fan_4: Optional[bool] = None
    cctv_detection_active: Optional[bool] = None
    cctv_detection_target: Optional[str] = None
    cctv_1: Optional[bool] = None
    cctv_2: Optional[bool] = None
    cctv_ai_mode: Optional[str] = None
    cctv_ai_active: Optional[bool] = None
    control_mode: Optional[str] = None


class CCTVMiniPowerRequest(BaseModel):
    camera_id: str = Field(default="ALL", description="'cam-1', 'cam-2', or 'ALL'")
    power: bool = Field(..., description="True=Power ON, False=Power OFF")


class DeviceActivityLog(BaseModel):
    id: int
    device_id: Optional[str]
    device_name: str
    action: str
    status_after: str
    power_level_after: int
    triggered_by: str
    details: Optional[str]
    created_at: str


class DeviceSchedule(BaseModel):
    id: int = 1
    name: str = "Evening Auto-Shutoff (7:00 PM)"
    target_devices: str = "LIGHTS_FANS_CCTV_DETECTION"
    action: str = "OFF"
    trigger_time: str = "19:00:00"
    days_of_week: str = "ALL"
    enabled: bool = True
    last_triggered: Optional[str] = None


class ScheduleUpdateRequest(BaseModel):
    name: Optional[str] = None
    trigger_time: Optional[str] = Field(None, description="HH:MM or HH:MM:SS (e.g. '19:00:00')")
    enabled: Optional[bool] = None


class ESP32HeartbeatRequest(BaseModel):
    ip_address: Optional[str] = Field(None, description="ESP32 local IP address")
    wifi_rssi: Optional[int] = Field(None, description="Wi-Fi RSSI signal strength (dBm)")
    uptime_seconds: Optional[int] = Field(None, description="ESP32 uptime in seconds")
    mac_address: Optional[str] = Field(None, description="ESP32 MAC address")
    firmware_version: Optional[str] = Field(default="1.1.0", description="Firmware version")


class ESP32StatusResponse(BaseModel):
    status: str = "ok"
    server_time: str
    server_time_iso: str
    auto_shutoff_time: str
    auto_shutoff_enabled: bool
    lights_on: bool
    fans_on: bool
    cctv_always_on: bool
    cctv_detection_active: bool
    cctv_detection_target: str
    devices: Dict[str, bool]
    pins: Dict[str, int]
    active_low_pins: Dict[str, int]
    esp32_command: str = "SYNC"


class TapoConfigUpdateRequest(BaseModel):
    enabled: Optional[bool] = None
    plug_ip: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    plug_model: Optional[str] = None
    test_after_save: bool = True


class TapoTestRequest(BaseModel):
    plug_ip: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    plug_model: Optional[str] = None


class TapoScanRequest(BaseModel):
    subnet: str = Field(..., description="IPv4 CIDR to scan, e.g. '192.168.1.0/24' or '172.20.10.0/28'")
    username: Optional[str] = None
    password: Optional[str] = None
    plug_model: str = "generic"


class TuyaSwitchInput(BaseModel):
    device_id: Optional[str] = None
    ip: Optional[str] = None
    local_key: Optional[str] = None
    version: Optional[str] = None
    dps: Optional[str] = None


class TuyaConfigUpdateRequest(BaseModel):
    enabled: Optional[bool] = None
    switch_1: Optional[TuyaSwitchInput] = None
    switch_2: Optional[TuyaSwitchInput] = None
    test_after_save: bool = True


class TuyaTestRequest(BaseModel):
    slot: Optional[str] = None
    device_id: Optional[str] = None
    ip: Optional[str] = None
    local_key: Optional[str] = None
    version: Optional[str] = None
    dps: Optional[str] = None


class TuyaScanRequest(BaseModel):
    subnet: str = Field(..., description="IPv4 CIDR to scan, e.g. '192.168.1.0/24' or '172.20.10.0/28'")


class TuyaCloudDevicesRequest(BaseModel):
    api_region: str = Field(default="us", description="Tuya IoT data center region: us, eu, cn, in, sg")
    api_key: str = Field(..., description="Tuya IoT Project Access ID / Client ID")
    api_secret: str = Field(..., description="Tuya IoT Project Access Secret")
    any_device_id: Optional[str] = Field(None, description="Optional Virtual Device ID from Smart Life app")
# -------------------------------------------------------------
# In-Memory State (Synced with PostgreSQL when available)
# -------------------------------------------------------------

INITIAL_DEVICES: Dict[str, Dict[str, Any]] = {
    "light-1": {
        "id": "light-1",
        "name": "Light 1 (Front)",
        "device_type": "light",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": 18,
        "location": "Classroom - Front Board Area",
        "updated_at": datetime.now(LOCAL_TZ).isoformat(),
    },
    "light-2": {
        "id": "light-2",
        "name": "Light 2 (Rear)",
        "device_type": "light",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": 19,
        "location": "Classroom - Rear Area",
        "updated_at": datetime.now(LOCAL_TZ).isoformat(),
    },
    "fan-1": {
        "id": "fan-1",
        "name": "E-Fan 1 (Front Left)",
        "device_type": "fan",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": None,
        "location": "Classroom - Front Left Wall",
        "updated_at": datetime.now(LOCAL_TZ).isoformat(),
    },
    "fan-2": {
        "id": "fan-2",
        "name": "E-Fan 2 (Front Right)",
        "device_type": "fan",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": None,
        "location": "Classroom - Front Right Wall",
        "updated_at": datetime.now(LOCAL_TZ).isoformat(),
    },
    "fan-3": {
        "id": "fan-3",
        "name": "E-Fan 3 (Rear Left)",
        "device_type": "fan",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": None,
        "location": "Classroom - Rear Left Wall",
        "updated_at": datetime.now(LOCAL_TZ).isoformat(),
    },
    "fan-4": {
        "id": "fan-4",
        "name": "E-Fan 4 (Rear Right)",
        "device_type": "fan",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": None,
        "location": "Classroom - Rear Right Wall",
        "updated_at": datetime.now(LOCAL_TZ).isoformat(),
    },
}

classroom_state = ClassroomDeviceStates()
device_store: Dict[str, Dict[str, Any]] = {k: dict(v) for k, v in INITIAL_DEVICES.items()}
activity_logs: List[DeviceActivityLog] = [
    DeviceActivityLog(
        id=1,
        device_id=None,
        device_name="System",
        action="INITIALIZE",
        status_after="READY",
        power_level_after=0,
        triggered_by="system",
        details="Smart Classroom initialized: Single Lights switch, Single E-Fans switch, Always-On CCTV Detection.",
        created_at=datetime.now(LOCAL_TZ).isoformat(),
    )
]

active_schedule = DeviceSchedule()
last_shutoff_trigger_date: Optional[str] = None
esp32_info: Dict[str, Any] = {
    "online": False,
    "last_seen": None,
    "ip_address": None,
    "wifi_rssi": None,
    "uptime_seconds": None,
    "mac_address": None,
    "firmware_version": "1.1.0",
}

tapo_service = TapoPlugService(
    enabled=settings.TAPO_ENABLED,
    plug_ip=settings.TAPO_PLUG_IP,
    username=settings.TAPO_USERNAME,
    password=settings.TAPO_PASSWORD,
    plug_model=settings.TAPO_PLUG_MODEL,
)

tuya_service = TuyaLightsService(
    enabled=settings.TUYA_LIGHTS_ENABLED,
    switch_1_id=settings.TUYA_SWITCH_1_ID,
    switch_1_ip=settings.TUYA_SWITCH_1_IP,
    switch_1_key=settings.TUYA_SWITCH_1_KEY,
    switch_1_version=settings.TUYA_SWITCH_1_VERSION,
    switch_1_dps=settings.TUYA_SWITCH_1_DPS,
    switch_2_id=settings.TUYA_SWITCH_2_ID,
    switch_2_ip=settings.TUYA_SWITCH_2_IP,
    switch_2_key=settings.TUYA_SWITCH_2_KEY,
    switch_2_version=settings.TUYA_SWITCH_2_VERSION,
    switch_2_dps=settings.TUYA_SWITCH_2_DPS,
)


# -------------------------------------------------------------
# PostgreSQL Persistence Helpers (Fail-safe fallback to memory)
# -------------------------------------------------------------

def _get_db_conn():
    """Returns a short-timeout psycopg connection, or None if database is unavailable."""
    try:
        return psycopg.connect(settings.DATABASE_URL, connect_timeout=2, row_factory=dict_row)
    except Exception:
        return None


def init_db_and_load_state():
    """Ensures updated tables/columns exist in PostgreSQL and loads persisted state."""
    conn = _get_db_conn()
    if conn is None:
        return

    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS classroom_device_states (
                        id SERIAL PRIMARY KEY,
                        room_id VARCHAR(50) NOT NULL UNIQUE DEFAULT 'classroom-1',
                        lights_on BOOLEAN NOT NULL DEFAULT FALSE,
                        fans_on BOOLEAN NOT NULL DEFAULT FALSE,
                        light_1 BOOLEAN NOT NULL DEFAULT FALSE,
                        light_2 BOOLEAN NOT NULL DEFAULT FALSE,
                        fan_1 BOOLEAN NOT NULL DEFAULT FALSE,
                        fan_2 BOOLEAN NOT NULL DEFAULT FALSE,
                        fan_3 BOOLEAN NOT NULL DEFAULT FALSE,
                        fan_4 BOOLEAN NOT NULL DEFAULT FALSE,
                        cctv_always_on BOOLEAN NOT NULL DEFAULT TRUE,
                        cctv_detection_active BOOLEAN NOT NULL DEFAULT FALSE,
                        cctv_detection_target VARCHAR(30) NOT NULL DEFAULT 'both',
                        control_mode VARCHAR(20) NOT NULL DEFAULT 'manual',
                        updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                    );
                """)
                cur.execute("ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS lights_on BOOLEAN NOT NULL DEFAULT FALSE;")
                cur.execute("ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS fans_on BOOLEAN NOT NULL DEFAULT FALSE;")
                cur.execute("ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS fan_4 BOOLEAN NOT NULL DEFAULT FALSE;")
                cur.execute("ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS cctv_always_on BOOLEAN NOT NULL DEFAULT TRUE;")
                cur.execute("ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS cctv_detection_active BOOLEAN NOT NULL DEFAULT FALSE;")
                cur.execute("ALTER TABLE classroom_device_states ADD COLUMN IF NOT EXISTS cctv_detection_target VARCHAR(30) NOT NULL DEFAULT 'both';")

                cur.execute("""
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
                """)
                cur.execute("ALTER TABLE device_schedules ADD COLUMN IF NOT EXISTS last_triggered TIMESTAMP WITH TIME ZONE;")
                cur.execute("ALTER TABLE device_schedules ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP;")

                cur.execute("""
                    INSERT INTO classroom_device_states (
                        id, room_id, lights_on, fans_on, light_1, light_2, fan_1, fan_2, fan_3, fan_4,
                        cctv_always_on, cctv_detection_active, control_mode
                    )
                    VALUES (1, 'classroom-1', FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, FALSE, TRUE, FALSE, 'manual')
                    ON CONFLICT (room_id) DO NOTHING;
                """)

                cur.execute("""
                    DO $$
                    BEGIN
                        IF EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'smart_devices') THEN
                            INSERT INTO smart_devices (id, name, device_type, status, is_active, power_level, pin_gpio, location)
                            VALUES ('fan-4', 'E-Fan 4 (Rear Right)', 'fan', 'OFF', FALSE, 0, NULL, 'Classroom - Rear Right Wall')
                            ON CONFLICT (id) DO NOTHING;
                            UPDATE smart_devices SET pin_gpio = NULL WHERE device_type = 'fan' AND pin_gpio IS NOT NULL;
                        END IF;
                    END $$;
                """)

                cur.execute("""
                    INSERT INTO device_schedules (id, name, target_devices, action, trigger_time, days_of_week, enabled)
                    VALUES (1, 'Evening Auto-Shutoff (7:00 PM)', 'LIGHTS_FANS_CCTV_DETECTION', 'OFF', '19:00:00', 'ALL', TRUE)
                    ON CONFLICT (id) DO NOTHING;
                """)

                cur.execute("""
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
                """)
                cur.execute("""
                    INSERT INTO tapo_plug_config (id, enabled, plug_ip, username, password, plug_model)
                    VALUES (1, FALSE, '', '', '', 'generic')
                    ON CONFLICT (id) DO NOTHING;
                """)

                cur.execute("""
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
                """)
                cur.execute("""
                    INSERT INTO tuya_lights_config (id, enabled)
                    VALUES (1, FALSE)
                    ON CONFLICT (id) DO NOTHING;
                """)

                # Always ensure cameras stay online
                cur.execute("""
                    DO $$
                    BEGIN
                        IF EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'cameras') THEN
                            UPDATE cameras SET status = 'online', recording = TRUE;
                        END IF;
                    END $$;
                """)

                # Load persisted classroom state
                cur.execute("SELECT * FROM classroom_device_states WHERE room_id = 'classroom-1' LIMIT 1;")
                row = cur.fetchone()
                if row:
                    classroom_state.lights_on = bool(row.get("lights_on", row["light_1"] or row["light_2"]))
                    classroom_state.fans_on = bool(row.get("fans_on", row["fan_1"] or row["fan_2"] or row["fan_3"] or row.get("fan_4", False)))
                    classroom_state.light_1 = bool(row["light_1"])
                    classroom_state.light_2 = bool(row["light_2"])
                    classroom_state.fan_1 = bool(row["fan_1"])
                    classroom_state.fan_2 = bool(row["fan_2"])
                    classroom_state.fan_3 = bool(row["fan_3"])
                    classroom_state.fan_4 = bool(row.get("fan_4", False))
                    classroom_state.cctv_always_on = True
                    classroom_state.cctv_detection_active = bool(row.get("cctv_detection_active", False))
                    classroom_state.cctv_detection_target = row.get("cctv_detection_target") or "both"
                    classroom_state.control_mode = row.get("control_mode", "manual")
                    sync_classroom_state_to_devices()

                # Load persisted schedule
                cur.execute("SELECT * FROM device_schedules WHERE id = 1 LIMIT 1;")
                sched = cur.fetchone()
                if sched:
                    active_schedule.id = sched["id"]
                    active_schedule.name = sched["name"]
                    active_schedule.target_devices = sched["target_devices"]
                    active_schedule.action = sched["action"]
                    raw_time = sched["trigger_time"]
                    active_schedule.trigger_time = (
                        raw_time.strftime("%H:%M:%S") if hasattr(raw_time, "strftime") else str(raw_time)
                    )
                    active_schedule.days_of_week = sched["days_of_week"]
                    active_schedule.enabled = bool(sched["enabled"])
                    if sched.get("last_triggered"):
                        active_schedule.last_triggered = sched["last_triggered"].astimezone(LOCAL_TZ).isoformat()

                # Load persisted Tapo plug config (or seed from .env if DB row is empty)
                cur.execute("SELECT * FROM tapo_plug_config WHERE id = 1 LIMIT 1;")
                tapo_row = cur.fetchone()
                if tapo_row and (tapo_row.get("plug_ip") or tapo_row.get("username") or tapo_row.get("enabled")):
                    tapo_service.update_config(
                        enabled=bool(tapo_row["enabled"]),
                        plug_ip=tapo_row.get("plug_ip") or "",
                        username=tapo_row.get("username") or "",
                        password=tapo_row.get("password") or "",
                        plug_model=tapo_row.get("plug_model") or "generic",
                    )
                    tapo_service.plug_name = tapo_row.get("plug_name")
                    tapo_service.mac_address = tapo_row.get("mac_address")
                    tapo_service.last_sync_ok = bool(tapo_row.get("last_sync_ok", False))
                    tapo_service.last_error = tapo_row.get("last_error")
                elif tapo_service.is_configured() or tapo_service.enabled:
                    cur.execute(
                        """
                        UPDATE tapo_plug_config
                        SET enabled = %s, plug_ip = %s, username = %s, password = %s, plug_model = %s,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = 1;
                        """,
                        (
                            tapo_service.enabled,
                            tapo_service.plug_ip,
                            tapo_service.username,
                            tapo_service.password,
                            tapo_service.plug_model,
                        ),
                    )

                # Load persisted Tuya lights config (or seed from .env if DB row is empty)
                cur.execute("SELECT * FROM tuya_lights_config WHERE id = 1 LIMIT 1;")
                tuya_row = cur.fetchone()
                if tuya_row and (
                    tuya_row.get("switch_1_id")
                    or tuya_row.get("switch_1_ip")
                    or tuya_row.get("switch_2_id")
                    or tuya_row.get("switch_2_ip")
                    or tuya_row.get("enabled")
                ):
                    tuya_service.update_config(
                        enabled=bool(tuya_row["enabled"]),
                        switch_1={
                            "device_id": tuya_row.get("switch_1_id") or "",
                            "ip": tuya_row.get("switch_1_ip") or "",
                            "local_key": tuya_row.get("switch_1_key") or "",
                            "version": tuya_row.get("switch_1_version") or "auto",
                            "dps": tuya_row.get("switch_1_dps") or "1",
                        },
                        switch_2={
                            "device_id": tuya_row.get("switch_2_id") or "",
                            "ip": tuya_row.get("switch_2_ip") or "",
                            "local_key": tuya_row.get("switch_2_key") or "",
                            "version": tuya_row.get("switch_2_version") or "auto",
                            "dps": tuya_row.get("switch_2_dps") or "1",
                        },
                    )
                    sw1 = tuya_service.switches["switch_1"]
                    sw1.detected_version = tuya_row.get("switch_1_detected_version")
                    sw1.last_sync_ok = bool(tuya_row.get("switch_1_last_sync_ok", False))
                    sw1.last_error = tuya_row.get("switch_1_last_error")
                    sw2 = tuya_service.switches["switch_2"]
                    sw2.detected_version = tuya_row.get("switch_2_detected_version")
                    sw2.last_sync_ok = bool(tuya_row.get("switch_2_last_sync_ok", False))
                    sw2.last_error = tuya_row.get("switch_2_last_error")
                elif tuya_service.is_configured() or tuya_service.enabled:
                    sw1 = tuya_service.switches["switch_1"]
                    sw2 = tuya_service.switches["switch_2"]
                    cur.execute(
                        """
                        UPDATE tuya_lights_config
                        SET enabled = %s,
                            switch_1_id = %s, switch_1_ip = %s, switch_1_key = %s, switch_1_version = %s, switch_1_dps = %s,
                            switch_2_id = %s, switch_2_ip = %s, switch_2_key = %s, switch_2_version = %s, switch_2_dps = %s,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = 1;
                        """,
                        (
                            tuya_service.enabled,
                            sw1.device_id, sw1.ip, sw1.local_key, sw1.version, sw1.dps,
                            sw2.device_id, sw2.ip, sw2.local_key, sw2.version, sw2.dps,
                        ),
                    )

                # Load latest activity logs
                cur.execute("""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables WHERE table_name = 'device_activity_logs'
                    ) AS exists;
                """)
                if cur.fetchone()["exists"]:
                    cur.execute("""
                        SELECT id, device_id, device_name, action, status_after, power_level_after, triggered_by, details, created_at
                        FROM device_activity_logs
                        ORDER BY id DESC
                        LIMIT 50;
                    """)
                    db_logs = cur.fetchall()
                    if db_logs:
                        activity_logs.clear()
                        for item in db_logs:
                            activity_logs.append(
                                DeviceActivityLog(
                                    id=item["id"],
                                    device_id=item["device_id"],
                                    device_name=item["device_name"] or "System",
                                    action=item["action"],
                                    status_after=item["status_after"] or "",
                                    power_level_after=item["power_level_after"] or 0,
                                    triggered_by=item["triggered_by"] or "system",
                                    details=item["details"],
                                    created_at=item["created_at"].astimezone(LOCAL_TZ).isoformat(),
                                )
                            )
    except Exception as exc:
        print(f"[DB Warning] Could not load initial state from PostgreSQL: {exc}")
    finally:
        conn.close()


def _persist_classroom_state():
    """Writes current classroom_state and device_store states to PostgreSQL."""
    conn = _get_db_conn()
    if conn is None:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE classroom_device_states
                    SET lights_on = %s,
                        fans_on = %s,
                        light_1 = %s,
                        light_2 = %s,
                        fan_1 = %s,
                        fan_2 = %s,
                        fan_3 = %s,
                        fan_4 = %s,
                        cctv_always_on = TRUE,
                        cctv_detection_active = %s,
                        cctv_detection_target = %s,
                        control_mode = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE room_id = 'classroom-1';
                    """,
                    (
                        classroom_state.lights_on,
                        classroom_state.fans_on,
                        classroom_state.light_1,
                        classroom_state.light_2,
                        classroom_state.fan_1,
                        classroom_state.fan_2,
                        classroom_state.fan_3,
                        classroom_state.fan_4,
                        classroom_state.cctv_detection_active,
                        classroom_state.cctv_detection_target,
                        classroom_state.control_mode,
                    ),
                )
                for dev_id, dev in device_store.items():
                    cur.execute(
                        """
                        UPDATE smart_devices
                        SET status = %s, is_active = %s, power_level = %s, updated_at = CURRENT_TIMESTAMP
                        WHERE id = %s;
                        """,
                        (dev["status"], dev["is_active"], dev["power_level"], dev_id),
                    )
    except Exception as exc:
        print(f"[DB Warning] Failed to persist classroom state: {exc}")
    finally:
        conn.close()


def _persist_schedule():
    """Writes current active_schedule to PostgreSQL."""
    conn = _get_db_conn()
    if conn is None:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE device_schedules
                    SET name = %s,
                        target_devices = %s,
                        trigger_time = %s,
                        enabled = %s,
                        last_triggered = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = 1;
                    """,
                    (
                        active_schedule.name,
                        active_schedule.target_devices,
                        active_schedule.trigger_time,
                        active_schedule.enabled,
                        active_schedule.last_triggered,
                    ),
                )
    except Exception as exc:
        print(f"[DB Warning] Failed to persist schedule: {exc}")
    finally:
        conn.close()


def _persist_tapo_config():
    """Writes current Tapo smart plug configuration and sync telemetry to PostgreSQL."""
    conn = _get_db_conn()
    if conn is None:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE tapo_plug_config
                    SET enabled = %s,
                        plug_ip = %s,
                        username = %s,
                        password = %s,
                        plug_model = %s,
                        plug_name = %s,
                        mac_address = %s,
                        last_sync_ok = %s,
                        last_error = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = 1;
                    """,
                    (
                        tapo_service.enabled,
                        tapo_service.plug_ip,
                        tapo_service.username,
                        tapo_service.password,
                        tapo_service.plug_model,
                        tapo_service.plug_name,
                        tapo_service.mac_address,
                        tapo_service.last_sync_ok,
                        tapo_service.last_error,
                    ),
                )
    except Exception as exc:
        print(f"[DB Warning] Failed to persist Tapo config: {exc}")
    finally:
        conn.close()


def _persist_tuya_config():
    """Writes current Tuya smart wall switch configuration and sync telemetry to PostgreSQL."""
    conn = _get_db_conn()
    if conn is None:
        return
    try:
        sw1 = tuya_service.switches["switch_1"]
        sw2 = tuya_service.switches["switch_2"]
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE tuya_lights_config
                    SET enabled = %s,
                        switch_1_id = %s,
                        switch_1_ip = %s,
                        switch_1_key = %s,
                        switch_1_version = %s,
                        switch_1_dps = %s,
                        switch_1_detected_version = %s,
                        switch_1_last_sync_ok = %s,
                        switch_1_last_error = %s,
                        switch_2_id = %s,
                        switch_2_ip = %s,
                        switch_2_key = %s,
                        switch_2_version = %s,
                        switch_2_dps = %s,
                        switch_2_detected_version = %s,
                        switch_2_last_sync_ok = %s,
                        switch_2_last_error = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = 1;
                    """,
                    (
                        tuya_service.enabled,
                        sw1.device_id,
                        sw1.ip,
                        sw1.local_key,
                        sw1.version,
                        sw1.dps,
                        sw1.detected_version,
                        sw1.last_sync_ok,
                        sw1.last_error,
                        sw2.device_id,
                        sw2.ip,
                        sw2.local_key,
                        sw2.version,
                        sw2.dps,
                        sw2.detected_version,
                        sw2.last_sync_ok,
                        sw2.last_error,
                    ),
                )
    except Exception as exc:
        print(f"[DB Warning] Failed to persist Tuya config: {exc}")
    finally:
        conn.close()


def _record_log(
    device_name: str,
    action: str,
    status_after: str,
    triggered_by: str,
    details: str,
    device_id: Optional[str] = None,
    power_level_after: int = 0,
) -> DeviceActivityLog:
    """Appends an audit entry in memory and persists it to PostgreSQL."""
    now_iso = datetime.now(LOCAL_TZ).isoformat()
    next_id = (activity_logs[0].id + 1) if activity_logs else 1

    conn = _get_db_conn()
    if conn is not None:
        try:
            with conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO device_activity_logs
                            (device_id, device_name, action, status_after, power_level_after, triggered_by, details)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        RETURNING id;
                        """,
                        (device_id, device_name, action, status_after, power_level_after, triggered_by, details),
                    )
                    next_id = cur.fetchone()["id"]
        except Exception as exc:
            print(f"[DB Warning] Failed to persist activity log: {exc}")
        finally:
            conn.close()

    entry = DeviceActivityLog(
        id=next_id,
        device_id=device_id,
        device_name=device_name,
        action=action,
        status_after=status_after,
        power_level_after=power_level_after,
        triggered_by=triggered_by,
        details=details,
        created_at=now_iso,
    )
    activity_logs.insert(0, entry)
    if len(activity_logs) > 100:
        activity_logs.pop()
    return entry


# -------------------------------------------------------------
# State Synchronization & Unified Group Helpers
# -------------------------------------------------------------

def sync_classroom_state_to_devices():
    """Keeps individual relay nodes synced with the unified Lights and E-Fans switches."""
    now = datetime.now(LOCAL_TZ).isoformat()
    for dev_id, active in [
        ("light-1", classroom_state.light_1),
        ("light-2", classroom_state.light_2),
        ("fan-1", classroom_state.fan_1),
        ("fan-2", classroom_state.fan_2),
        ("fan-3", classroom_state.fan_3),
        ("fan-4", classroom_state.fan_4),
    ]:
        device_store[dev_id]["is_active"] = active
        device_store[dev_id]["status"] = "ON" if active else "OFF"
        device_store[dev_id]["power_level"] = 1 if active else 0
        device_store[dev_id]["updated_at"] = now


def set_lights_group(is_active: bool, triggered_by: str = "user_ui") -> ClassroomDeviceStates:
    """Single switch for Classroom Lights: switches both Light 1 & Light 2 together."""
    classroom_state.lights_on = is_active
    classroom_state.light_1 = is_active
    classroom_state.light_2 = is_active
    classroom_state.updated_at = datetime.now(LOCAL_TZ).isoformat()
    sync_classroom_state_to_devices()
    _persist_classroom_state()

    state_str = "ON" if is_active else "OFF"
    _record_log(
        device_name="Classroom Lights (2 Units)",
        action="LIGHTS_ON" if is_active else "LIGHTS_OFF",
        status_after=state_str,
        power_level_after=1 if is_active else 0,
        triggered_by=triggered_by,
        details=f"Unified Lights Switch turned {state_str} (GPIO 18 & GPIO 19).",
    )
    return classroom_state


def set_fans_group(is_active: bool, triggered_by: str = "user_ui") -> ClassroomDeviceStates:
    """Single switch for Classroom E-Fans: switches all 4 E-Fans together."""
    classroom_state.fans_on = is_active
    classroom_state.fan_1 = is_active
    classroom_state.fan_2 = is_active
    classroom_state.fan_3 = is_active
    classroom_state.fan_4 = is_active
    classroom_state.updated_at = datetime.now(LOCAL_TZ).isoformat()
    sync_classroom_state_to_devices()
    _persist_classroom_state()

    state_str = "ON" if is_active else "OFF"
    _record_log(
        device_name="Classroom E-Fans (4 Units)",
        action="FANS_ON" if is_active else "FANS_OFF",
        status_after=state_str,
        power_level_after=1 if is_active else 0,
        triggered_by=triggered_by,
        details=f"Unified E-Fans Switch turned {state_str} (Tapo Mini Smart Wi-Fi Plug - 4 Fans).",
    )
    return classroom_state


async def sync_tapo_fans(is_active: bool, triggered_by: str = "user_ui") -> Dict[str, Any]:
    """Synchronizes the physical Tapo Mini Smart Wi-Fi Plug (shared by all 4 E-Fans)."""
    result = await tapo_service.set_power(is_active)
    if result.get("skipped"):
        return result

    _persist_tapo_config()
    state_str = "ON" if is_active else "OFF"
    if result.get("ok"):
        _record_log(
            device_name=tapo_service.plug_name or "Tapo Smart Plug (4 E-Fans)",
            action="TAPO_PLUG_ON" if is_active else "TAPO_PLUG_OFF",
            status_after=state_str,
            power_level_after=1 if is_active else 0,
            triggered_by=triggered_by,
            details=f"Tapo Plug ({tapo_service.plug_ip}) switched {state_str} for all 4 E-Fans.",
        )
    else:
        _record_log(
            device_name=tapo_service.plug_name or "Tapo Smart Plug (4 E-Fans)",
            action="TAPO_SYNC_ERROR",
            status_after="ERROR",
            power_level_after=1 if is_active else 0,
            triggered_by=triggered_by,
            details=f"Tapo Plug ({tapo_service.plug_ip}) failed to switch {state_str}: {result.get('error')}",
        )
    return result


async def sync_tuya_lights(
    light_1: bool,
    light_2: Optional[bool] = None,
    triggered_by: str = "user_ui",
) -> Dict[str, Any]:
    """Synchronizes the physical Tuya Smart Wi-Fi Wall Switch(es) for Classroom Lights."""
    result = await tuya_service.set_lights_power(light_1, light_2)
    if result.get("skipped"):
        return result

    _persist_tuya_config()
    l2_val = light_1 if light_2 is None else light_2
    state_str = "ON" if (light_1 or l2_val) else "OFF"
    if result.get("ok"):
        _record_log(
            device_name="Tuya Smart Wall Switches (Lights)",
            action="TUYA_LIGHTS_ON" if (light_1 or l2_val) else "TUYA_LIGHTS_OFF",
            status_after=state_str,
            power_level_after=1 if (light_1 or l2_val) else 0,
            triggered_by=triggered_by,
            details=f"Tuya Light Switch(es) switched {state_str} over local Wi-Fi.",
        )
    else:
        _record_log(
            device_name="Tuya Smart Wall Switches (Lights)",
            action="TUYA_SYNC_ERROR",
            status_after="ERROR",
            power_level_after=1 if (light_1 or l2_val) else 0,
            triggered_by=triggered_by,
            details=f"Tuya Light Switch(es) failed to switch {state_str}: {result.get('error')}",
        )
    return result


def set_cctv_detection(
    active: Optional[bool] = None,
    target: Optional[str] = None,
    triggered_by: str = "user_ui",
) -> ClassroomDeviceStates:
    """Updates CCTV detection state and/or target ('vaping', 'phone_use', 'both') while feed stays Always On."""
    classroom_state.cctv_always_on = True
    prev_active = classroom_state.cctv_detection_active
    prev_target = classroom_state.cctv_detection_target

    if target is not None:
        classroom_state.cctv_detection_target = normalize_detection_target(target)
    if active is not None:
        classroom_state.cctv_detection_active = active

    classroom_state.updated_at = datetime.now(LOCAL_TZ).isoformat()
    _persist_classroom_state()

    target_label = DETECTION_TARGET_LABELS.get(classroom_state.cctv_detection_target, classroom_state.cctv_detection_target)
    if active is not None and active != prev_active:
        action = "DETECTION_STARTED" if active else "DETECTION_ENDED"
        status_after = "ACTIVE" if active else "STOPPED"
        details = f"CCTV Detection {'Started' if active else 'Ended'} [Target: {target_label}] (Camera stays Always On)."
    else:
        action = "DETECTION_TARGET_UPDATED"
        status_after = "ACTIVE" if classroom_state.cctv_detection_active else "STOPPED"
        details = f"CCTV Detection target changed from {DETECTION_TARGET_LABELS.get(prev_target, prev_target)} to {target_label}."

    _record_log(
        device_name="CCTV AI Detection",
        action=action,
        status_after=status_after,
        power_level_after=1 if classroom_state.cctv_detection_active else 0,
        triggered_by=triggered_by,
        details=details,
    )
    return classroom_state


def shut_off_all_devices(trigger_reason: str = "7:00 PM Auto-Shutoff") -> Dict[str, Any]:
    """
    Time-based switch off routine:
    - Switches OFF Classroom Lights (both lights)
    - Switches OFF Classroom E-Fans (all 3 fans)
    - Ends CCTV Detection (CCTV camera power/feed remains Always On)
    """
    now_iso = datetime.now(LOCAL_TZ).isoformat()
    classroom_state.lights_on = False
    classroom_state.fans_on = False
    classroom_state.light_1 = False
    classroom_state.light_2 = False
    classroom_state.fan_1 = False
    classroom_state.fan_2 = False
    classroom_state.fan_3 = False
    classroom_state.fan_4 = False
    classroom_state.cctv_always_on = True
    classroom_state.cctv_detection_active = False
    classroom_state.updated_at = now_iso

    sync_classroom_state_to_devices()
    _persist_classroom_state()

    active_schedule.last_triggered = now_iso
    _persist_schedule()

    log_entry = _record_log(
        device_name="All Classroom Systems",
        action="AUTO_SHUTOFF",
        status_after="OFF",
        power_level_after=0,
        triggered_by="time_schedule",
        details=f"{trigger_reason}: Lights OFF, E-Fans OFF, and CCTV Detection Ended (CCTV stays Always On).",
    )
    return {"success": True, "classroom_state": classroom_state, "log": log_entry}


# -------------------------------------------------------------
# Background Scheduler Loop (Checks every 5s for Auto-Shutoff)
# -------------------------------------------------------------

async def check_and_run_schedules():
    """Checks the time against active schedule and runs shutoff if enabled."""
    global last_shutoff_trigger_date
    if not active_schedule.enabled:
        return

    now_local = datetime.now(LOCAL_TZ)
    current_date_str = now_local.strftime("%Y-%m-%d")

    raw_trigger = active_schedule.trigger_time
    trigger_str = raw_trigger.strftime("%H:%M:%S") if hasattr(raw_trigger, "strftime") else str(raw_trigger)
    parts = trigger_str.split(":")
    target_hour = int(parts[0])
    target_minute = int(parts[1]) if len(parts) > 1 else 0

    if now_local.hour == target_hour and now_local.minute == target_minute:
        if last_shutoff_trigger_date != current_date_str:
            last_shutoff_trigger_date = current_date_str
            print(f"[{now_local.isoformat()}] Triggering scheduled auto-shutoff ({active_schedule.name})...")
            shut_off_all_devices(trigger_reason=f"Scheduled Auto-Shutoff ({active_schedule.trigger_time})")
            await sync_tuya_lights(False, False, triggered_by="time_schedule")
            await sync_tapo_fans(False, triggered_by="time_schedule")


async def schedule_monitor_loop():
    """Background task running every 5 seconds to monitor time-based switch triggers."""
    while True:
        try:
            await check_and_run_schedules()
        except Exception as exc:
            print(f"Schedule monitor loop error: {exc}")
        await asyncio.sleep(5)


# -------------------------------------------------------------
# Static API Endpoints (Must remain above /{device_id})
# -------------------------------------------------------------

@router.get("", response_model=List[SmartDevice], summary="List all Hardware Relay Nodes")
async def list_devices():
    """Returns individual relay nodes (2 Lights and 3 E-Fans) mapped to ESP32 GPIOs."""
    return [SmartDevice(**dev) for dev in device_store.values()]


@router.get("/classroom/state", response_model=ClassroomDeviceStates, summary="Get Classroom State")
async def get_classroom_state():
    """Returns current Lights, E-Fans, Always-On CCTV Detection, and control mode states."""
    return classroom_state


@router.put("/classroom/state", response_model=ClassroomDeviceStates, summary="Update Classroom State")
async def update_classroom_state(payload: ClassroomStateUpdateRequest):
    """Bulk updates classroom control states (unified Lights, unified Fans, CCTV Detection, mode)."""
    if payload.lights_on is not None:
        classroom_state.lights_on = payload.lights_on
        classroom_state.light_1 = payload.lights_on
        classroom_state.light_2 = payload.lights_on
    else:
        if payload.light_1 is not None:
            classroom_state.light_1 = payload.light_1
        if payload.light_2 is not None:
            classroom_state.light_2 = payload.light_2
        if payload.light_1 is not None or payload.light_2 is not None:
            classroom_state.lights_on = classroom_state.light_1 or classroom_state.light_2

    if payload.fans_on is not None:
        classroom_state.fans_on = payload.fans_on
        classroom_state.fan_1 = payload.fans_on
        classroom_state.fan_2 = payload.fans_on
        classroom_state.fan_3 = payload.fans_on
        classroom_state.fan_4 = payload.fans_on
    else:
        if payload.fan_1 is not None:
            classroom_state.fan_1 = payload.fan_1
        if payload.fan_2 is not None:
            classroom_state.fan_2 = payload.fan_2
        if payload.fan_3 is not None:
            classroom_state.fan_3 = payload.fan_3
        if payload.fan_4 is not None:
            classroom_state.fan_4 = payload.fan_4
        if (
            payload.fan_1 is not None
            or payload.fan_2 is not None
            or payload.fan_3 is not None
            or payload.fan_4 is not None
        ):
            classroom_state.fans_on = (
                classroom_state.fan_1
                or classroom_state.fan_2
                or classroom_state.fan_3
                or classroom_state.fan_4
            )

    if payload.cctv_detection_active is not None:
        classroom_state.cctv_detection_active = payload.cctv_detection_active
    elif payload.cctv_ai_active is not None:
        classroom_state.cctv_detection_active = payload.cctv_ai_active

    effective_target = payload.cctv_detection_target or payload.cctv_ai_mode
    if effective_target is not None:
        classroom_state.cctv_detection_target = normalize_detection_target(effective_target)

    if payload.cctv_1 is not None:
        classroom_state.cctv_1 = payload.cctv_1
        camera_stream_manager.set_camera_power("cam-1", payload.cctv_1)
    if payload.cctv_2 is not None:
        classroom_state.cctv_2 = payload.cctv_2
        camera_stream_manager.set_camera_power("cam-2", payload.cctv_2)

    if payload.control_mode is not None:
        classroom_state.control_mode = payload.control_mode

    classroom_state.cctv_always_on = True
    classroom_state.updated_at = datetime.now(LOCAL_TZ).isoformat()
    sync_classroom_state_to_devices()
    _persist_classroom_state()

    if (
        payload.lights_on is not None
        or payload.light_1 is not None
        or payload.light_2 is not None
    ):
        await sync_tuya_lights(classroom_state.light_1, classroom_state.light_2, triggered_by="classroom_api")

    if (
        payload.fans_on is not None
        or payload.fan_1 is not None
        or payload.fan_2 is not None
        or payload.fan_3 is not None
        or payload.fan_4 is not None
    ):
        await sync_tapo_fans(classroom_state.fans_on, triggered_by="classroom_api")

    _record_log(
        device_name="Classroom Control Matrix",
        action="UPDATE_MATRIX",
        status_after="UPDATED",
        triggered_by="classroom_api",
        details=(
            f"Lights={classroom_state.lights_on}, Fans={classroom_state.fans_on}, "
            f"CCTV_Detection={classroom_state.cctv_detection_active}, Mode={classroom_state.control_mode}"
        ),
    )
    return classroom_state


@router.post("/groups/lights", response_model=ClassroomDeviceStates, summary="Unified Lights Switch")
async def control_lights_group(payload: Optional[GroupSwitchRequest] = None):
    """Single switch controlling both Classroom Lights together (and Tuya Wi-Fi wall switches if enabled)."""
    target = (not classroom_state.lights_on) if (payload is None or payload.is_active is None) else payload.is_active
    state = set_lights_group(target, triggered_by="user_ui")
    await sync_tuya_lights(target, target, triggered_by="user_ui")
    return state


@router.post("/groups/fans", response_model=ClassroomDeviceStates, summary="Unified E-Fans Switch")
async def control_fans_group(payload: Optional[GroupSwitchRequest] = None):
    """Single switch controlling all 4 Classroom E-Fans together (and Tapo Smart Plug if enabled)."""
    target = (not classroom_state.fans_on) if (payload is None or payload.is_active is None) else payload.is_active
    state = set_fans_group(target, triggered_by="user_ui")
    await sync_tapo_fans(target, triggered_by="user_ui")
    return state


def _detection_response(state: ClassroomDeviceStates) -> Dict[str, Any]:
    mode = "smartphone" if state.cctv_detection_target == "phone_use" else state.cctv_detection_target
    return {
        **state.model_dump(),
        "success": True,
        "active": state.cctv_detection_active,
        "mode": mode,
        "cctv_1_power": state.cctv_1,
        "cctv_2_power": state.cctv_2,
    }


@router.get("/cctv/detection", summary="Get CCTV Detection Mode & Power State")
async def get_cctv_detection_state():
    """Returns current CCTV detection target/mode, active state, and camera power states."""
    return _detection_response(classroom_state)


@router.post("/cctv/detection", summary="Configure & Start / End CCTV Detection")
async def control_cctv_detection(payload: Optional[CCTVDetectionRequest] = None):
    """Starts/Ends CCTV detection and/or selects target ('vaping', 'phone_use'/'smartphone', 'both')."""
    if payload is None or (payload.active is None and payload.target is None and payload.mode is None):
        state = set_cctv_detection(active=not classroom_state.cctv_detection_active, triggered_by="user_ui")
    else:
        effective_target = payload.target if payload.target is not None else payload.mode
        state = set_cctv_detection(active=payload.active, target=effective_target, triggered_by="user_ui")
        if payload.active:
            classroom_state.cctv_1 = True
            classroom_state.cctv_2 = True
            camera_stream_manager.set_camera_power("ALL", True)
    return _detection_response(state)


@router.post("/cctv/power", summary="Toggle or Set Power for CCTV Cameras")
async def set_cctv_power(payload: CCTVMiniPowerRequest):
    """Turns power ON or OFF for Classroom CCTV 1, CCTV 2, or both."""
    now_iso = datetime.now(LOCAL_TZ).isoformat()
    cam_id = payload.camera_id.upper()
    if cam_id in ["CAM-1", "ALL"]:
        classroom_state.cctv_1 = payload.power
        camera_stream_manager.set_camera_power("cam-1", payload.power)
    if cam_id in ["CAM-2", "ALL"]:
        classroom_state.cctv_2 = payload.power
        camera_stream_manager.set_camera_power("cam-2", payload.power)

    if not classroom_state.cctv_1 and not classroom_state.cctv_2:
        classroom_state.cctv_detection_active = False

    classroom_state.updated_at = now_iso
    _record_log(
        device_name=f"CCTV Power ({payload.camera_id})",
        action="CCTV_POWER_CHANGE",
        status_after="ON" if payload.power else "OFF",
        power_level_after=1 if payload.power else 0,
        triggered_by="user_control",
        details=f"CCTV power switched {'ON' if payload.power else 'OFF'} for {payload.camera_id}.",
    )
    return {
        "success": True,
        "cctv_1": classroom_state.cctv_1,
        "cctv_2": classroom_state.cctv_2,
        "cctv_detection_active": classroom_state.cctv_detection_active,
        "cctv_ai_active": classroom_state.cctv_detection_active,
        "updated_at": now_iso,
    }


@router.get("/classroom/logs", response_model=List[DeviceActivityLog], summary="Device & Detection Activity Logs")
async def get_device_logs(limit: int = 50):
    """Returns the most recent classroom device, CCTV detection, and auto-shutoff logs."""
    return activity_logs[:limit]


# -------------------------------------------------------------
# Time-Based Schedule Endpoints (Enable/Disable + 7:00 PM Shutoff)
# -------------------------------------------------------------

@router.get("/schedule", response_model=DeviceSchedule, summary="Get Time-Based Switch Config")
async def get_schedule():
    """Returns current time-based auto-shutoff settings (including enabled/disabled status)."""
    return active_schedule


@router.patch("/schedule", response_model=DeviceSchedule, summary="Enable/Disable or Update Time-Based Switch")
async def update_schedule(payload: ScheduleUpdateRequest):
    """Enable/disable the time-based auto-shutoff or update its trigger time."""
    changes: List[str] = []
    if payload.name is not None:
        active_schedule.name = payload.name
    if payload.trigger_time is not None:
        parts = payload.trigger_time.strip().split(":")
        if len(parts) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid time format. Use HH:MM or HH:MM:SS (e.g. '19:00:00').",
            )
        normalized = payload.trigger_time.strip() if len(parts) == 3 else f"{payload.trigger_time.strip()}:00"
        active_schedule.trigger_time = normalized
        changes.append(f"time set to {normalized}")
    if payload.enabled is not None:
        active_schedule.enabled = payload.enabled
        changes.append("ENABLED" if payload.enabled else "DISABLED")

    _persist_schedule()

    if changes:
        _record_log(
            device_name="Time-Based Switch",
            action="SCHEDULE_UPDATED",
            status_after="ENABLED" if active_schedule.enabled else "DISABLED",
            triggered_by="user_ui",
            details=f"Time-based auto-shutoff updated ({', '.join(changes)}).",
        )
    return active_schedule


@router.post("/schedule/trigger-test", summary="Trigger Time-Based Auto-Shutoff Now")
async def trigger_test_auto_shutoff():
    """Immediately runs the auto-shutoff routine (Lights OFF, E-Fans OFF, CCTV Detection Ended)."""
    result = shut_off_all_devices(trigger_reason="Manual Test of Time-Based Auto-Shutoff")
    await sync_tuya_lights(False, False, triggered_by="time_schedule")
    await sync_tapo_fans(False, triggered_by="time_schedule")
    return result


# -------------------------------------------------------------
# ESP32 Microcontroller Integration Endpoints
# -------------------------------------------------------------

@router.get("/esp32/status", response_model=ESP32StatusResponse, summary="ESP32 Sync & Breaker GPIO Pin Map")
async def get_esp32_status():
    """
    Endpoint polled by the ESP32 microcontroller (connected to the Lights breaker only).
    When unified Lights switch is ON, GPIO 18 & 19 are active together.
    (Classroom E-Fans are controlled directly via the Tapo Mini Smart Wi-Fi Plug.)
    """
    now_local = datetime.now(LOCAL_TZ)
    pins = {
        "18": 1 if classroom_state.light_1 else 0,
        "19": 1 if classroom_state.light_2 else 0,
    }
    active_low_pins = {k: (0 if v == 1 else 1) for k, v in pins.items()}

    return ESP32StatusResponse(
        status="ok",
        server_time=now_local.strftime("%H:%M:%S"),
        server_time_iso=now_local.isoformat(),
        auto_shutoff_time=active_schedule.trigger_time,
        auto_shutoff_enabled=active_schedule.enabled,
        lights_on=classroom_state.lights_on,
        fans_on=classroom_state.fans_on,
        cctv_always_on=True,
        cctv_detection_active=classroom_state.cctv_detection_active,
        cctv_detection_target=classroom_state.cctv_detection_target,
        devices={
            "light_1": classroom_state.light_1,
            "light_2": classroom_state.light_2,
            "fan_1": classroom_state.fan_1,
            "fan_2": classroom_state.fan_2,
            "fan_3": classroom_state.fan_3,
            "fan_4": classroom_state.fan_4,
        },
        pins=pins,
        active_low_pins=active_low_pins,
        esp32_command="SYNC",
    )


@router.post("/esp32/heartbeat", summary="Record ESP32 Heartbeat")
async def esp32_heartbeat(payload: ESP32HeartbeatRequest):
    """Receives live telemetry from the ESP32 controller."""
    now_iso = datetime.now(LOCAL_TZ).isoformat()
    esp32_info["online"] = True
    esp32_info["last_seen"] = now_iso
    if payload.ip_address:
        esp32_info["ip_address"] = payload.ip_address
    if payload.wifi_rssi is not None:
        esp32_info["wifi_rssi"] = payload.wifi_rssi
    if payload.uptime_seconds is not None:
        esp32_info["uptime_seconds"] = payload.uptime_seconds
    if payload.mac_address:
        esp32_info["mac_address"] = payload.mac_address
    if payload.firmware_version:
        esp32_info["firmware_version"] = payload.firmware_version

    return {
        "status": "ok",
        "message": "Heartbeat received",
        "server_time": now_iso,
        "auto_shutoff_time": active_schedule.trigger_time,
        "auto_shutoff_enabled": active_schedule.enabled,
    }


@router.get("/esp32/heartbeat", summary="Get ESP32 Telemetry Status")
async def get_esp32_heartbeat_status():
    """Returns latest connection status and telemetry of the ESP32."""
    is_online = False
    if esp32_info.get("last_seen"):
        try:
            last_dt = datetime.fromisoformat(esp32_info["last_seen"])
            now_dt = datetime.now(LOCAL_TZ)
            # Online if pinged within the last 45 seconds
            if (now_dt - last_dt).total_seconds() < 45:
                is_online = True
        except Exception:
            pass
    esp32_info["online"] = is_online
    return esp32_info


# -------------------------------------------------------------
# TP-Link Tapo Smart Plug Integration Endpoints (All 4 E-Fans)
# -------------------------------------------------------------

@router.get("/tapo/status", summary="Get Tapo Smart Plug Status & Config")
async def get_tapo_status():
    """Returns current Tapo Smart Wi-Fi Plug config (password masked) and sync telemetry."""
    return tapo_service.to_public_status()


@router.put("/tapo/config", summary="Configure Tapo Smart Plug")
async def update_tapo_config(payload: TapoConfigUpdateRequest):
    """Updates Tapo Smart Wi-Fi Plug connection settings, persists to DB, and optionally tests connection."""
    tapo_service.update_config(
        enabled=payload.enabled,
        plug_ip=payload.plug_ip,
        username=payload.username,
        password=payload.password,
        plug_model=payload.plug_model,
    )

    test_result: Optional[Dict[str, Any]] = None
    if payload.test_after_save and tapo_service.is_configured():
        test_result = await tapo_service.test_connection()
        if test_result.get("ok") and tapo_service.device_on is not None:
            # Sync dashboard fan switch state with actual plug power state if reachable
            set_fans_group(bool(tapo_service.device_on), triggered_by="tapo_sync")

    _persist_tapo_config()
    _record_log(
        device_name=tapo_service.plug_name or "Tapo Smart Plug (4 E-Fans)",
        action="TAPO_CONFIG_UPDATED",
        status_after="ENABLED" if tapo_service.enabled else "DISABLED",
        triggered_by="user_ui",
        details=(
            f"Tapo Plug config saved (IP={tapo_service.plug_ip or 'unset'}, "
            f"Model={tapo_service.plug_model}, Enabled={tapo_service.enabled})."
        ),
    )
    return {
        "success": True,
        "tapo": tapo_service.to_public_status(),
        "test_result": test_result,
        "classroom_state": classroom_state,
    }


@router.post("/tapo/test", summary="Test Live Connection to Tapo Smart Plug")
async def test_tapo_connection(payload: Optional[TapoTestRequest] = None):
    """Tests local network handshake with the Tapo plug and returns device info."""
    req = payload or TapoTestRequest()
    result = await tapo_service.test_connection(
        ip=req.plug_ip,
        username=req.username,
        password=req.password,
        model=req.plug_model,
    )
    _persist_tapo_config()
    return result


@router.post("/tapo/scan", summary="Scan Local Subnet for Tapo Smart Plugs")
async def scan_tapo_subnet(payload: TapoScanRequest):
    """Scans a local IPv4 subnet (/24 or smaller) for port-80 hosts and verifies Tapo plugs if credentials are given."""
    return await tapo_service.scan_subnet(
        subnet_cidr=payload.subnet,
        username=payload.username,
        password=payload.password,
        model=payload.plug_model,
    )


# -------------------------------------------------------------
# Tuya Wi-Fi Smart Wall Switch Integration Endpoints (2 Lights)
# -------------------------------------------------------------

@router.get("/tuya/status", summary="Get Tuya Smart Wall Switches Status & Config")
async def get_tuya_status():
    """Returns current Tuya Wi-Fi wall switch config (local keys masked) and sync telemetry."""
    return tuya_service.to_public_status()


@router.put("/tuya/config", summary="Configure Tuya Smart Wall Switches (Lights)")
async def update_tuya_config(payload: TuyaConfigUpdateRequest):
    """Updates Tuya Wi-Fi switch settings, persists to DB, and optionally tests local LAN connection."""
    tuya_service.update_config(
        enabled=payload.enabled,
        switch_1=payload.switch_1.model_dump() if payload.switch_1 else None,
        switch_2=payload.switch_2.model_dump() if payload.switch_2 else None,
    )

    test_result: Optional[Dict[str, Any]] = None
    if payload.test_after_save and tuya_service.is_configured():
        test_result = await tuya_service.test_all()
        if test_result.get("ok"):
            sw1 = tuya_service.switches["switch_1"]
            sw2 = tuya_service.switches["switch_2"]
            states = [n.device_on for n in (sw1, sw2) if n.is_configured() and n.device_on is not None]
            if states:
                set_lights_group(any(states), triggered_by="tuya_sync")

    _persist_tuya_config()
    sw1 = tuya_service.switches["switch_1"]
    sw2 = tuya_service.switches["switch_2"]
    _record_log(
        device_name="Tuya Smart Wall Switches (Lights)",
        action="TUYA_CONFIG_UPDATED",
        status_after="ENABLED" if tuya_service.enabled else "DISABLED",
        triggered_by="user_ui",
        details=(
            f"Tuya Lights config saved (Switch1 IP={sw1.ip or 'unset'}, "
            f"Switch2 IP={sw2.ip or 'unset'}, Enabled={tuya_service.enabled})."
        ),
    )
    return {
        "success": True,
        "tuya": tuya_service.to_public_status(),
        "test_result": test_result,
        "classroom_state": classroom_state,
    }


@router.post("/tuya/test", summary="Test Live Local Connection to Tuya Wall Switch(es)")
async def test_tuya_connection(payload: Optional[TuyaTestRequest] = None):
    """Tests local TCP/LAN handshake with one or all configured Tuya switches."""
    req = payload or TuyaTestRequest()
    if req.slot in ("switch_1", "switch_2"):
        result = await tuya_service.test_node(
            slot=req.slot,
            device_id=req.device_id,
            ip=req.ip,
            local_key=req.local_key,
            version=req.version,
            dps=req.dps,
        )
        result["status"] = tuya_service.to_public_status()
    else:
        result = await tuya_service.test_all()
    _persist_tuya_config()
    return result


@router.post("/tuya/scan", summary="Scan Local Subnet for Tuya Wi-Fi Switches (Port 6668)")
async def scan_tuya_subnet(payload: TuyaScanRequest):
    """Scans a local IPv4 subnet (/24 or smaller) for Tuya devices listening on port 6668."""
    return await tuya_service.scan_subnet(payload.subnet)


@router.post("/tuya/cloud-devices", summary="Fetch Tuya Device IDs & Local Keys via Tuya IoT Cloud")
async def fetch_tuya_cloud_devices(payload: TuyaCloudDevicesRequest):
    """One-time helper to look up Device IDs and Local Keys from a Tuya IoT Developer project."""
    return await tuya_service.fetch_cloud_devices(
        api_region=payload.api_region,
        api_key=payload.api_key,
        api_secret=payload.api_secret,
        any_device_id=payload.any_device_id,
    )


# -------------------------------------------------------------
# Parameterized Individual Device Endpoints (Keep below static routes)
# -------------------------------------------------------------

@router.get("/{device_id}", response_model=SmartDevice, summary="Get Device Details")
async def get_device(device_id: str):
    """Returns real-time status and configuration of a specific hardware node."""
    dev = device_store.get(device_id)
    if not dev:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{device_id}' not found. Available devices: {list(device_store.keys())}",
        )
    return SmartDevice(**dev)


@router.patch("/{device_id}", response_model=SmartDevice, summary="Update Device State")
async def update_device(device_id: str, payload: DeviceUpdateRequest):
    """Updates device state and syncs the unified Light or E-Fan circuit switch."""
    dev = device_store.get(device_id)
    if not dev:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{device_id}' not found.",
        )

    target_active = dev["is_active"]
    if payload.is_active is not None:
        target_active = payload.is_active
    elif payload.status is not None:
        target_active = payload.status.upper() == "ON"
    elif payload.power_level is not None:
        target_active = payload.power_level > 0

    if dev["device_type"] == "light":
        set_lights_group(target_active, triggered_by="user_api")
        await sync_tuya_lights(target_active, target_active, triggered_by="user_api")
    else:
        set_fans_group(target_active, triggered_by="user_api")
        await sync_tapo_fans(target_active, triggered_by="user_api")

    return SmartDevice(**device_store[device_id])
