from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any
import asyncio
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

# Local timezone (UTC+8 default for project)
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
    power_level: int = Field(default=0, description="0-3 for fans (0=Off, 1=Low, 2=Med, 3=High); 0-1 for lights")
    pin_gpio: Optional[int] = Field(None, description="Microcontroller GPIO / Relay pin number")
    location: Optional[str] = Field(None, description="Physical location in classroom")
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class DeviceUpdateRequest(BaseModel):
    status: Optional[str] = Field(None, description="'ON' or 'OFF'")
    is_active: Optional[bool] = Field(None, description="Power state")
    power_level: Optional[int] = Field(None, ge=0, le=3, description="Power/Speed level (0-3)")


class ClassroomDeviceStates(BaseModel):
    room_id: str = Field(default="classroom-1", description="Room identifier")
    light_1: bool = Field(default=False, description="Front Light power state (ON/OFF)")
    light_2: bool = Field(default=False, description="Rear Light power state (ON/OFF)")
    fan_1: bool = Field(default=False, description="E-Fan 1 power state (ON/OFF)")
    fan_2: bool = Field(default=False, description="E-Fan 2 power state (ON/OFF)")
    fan_3: bool = Field(default=False, description="E-Fan 3 power state (ON/OFF)")
    cctv_1: bool = Field(default=True, description="Classroom CCTV 1 Power State (ON/OFF)")
    cctv_2: bool = Field(default=True, description="Classroom CCTV 2 Power State (ON/OFF)")
    cctv_ai_mode: str = Field(default="both", description="AI Detection Mode: 'vaping', 'smartphone', or 'both'")
    cctv_ai_active: bool = Field(default=True, description="AI Detection Running state (True=Started, False=Ended)")
    control_mode: str = Field(default="manual", description="'manual', 'automatic', or 'scheduled'")
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ClassroomStateUpdateRequest(BaseModel):
    light_1: Optional[bool] = None
    light_2: Optional[bool] = None
    fan_1: Optional[bool] = None
    fan_2: Optional[bool] = None
    fan_3: Optional[bool] = None
    cctv_1: Optional[bool] = None
    cctv_2: Optional[bool] = None
    cctv_ai_mode: Optional[str] = None
    cctv_ai_active: Optional[bool] = None
    control_mode: Optional[str] = None


class CCTVDetectionRequest(BaseModel):
    mode: Optional[str] = Field(None, description="'vaping', 'smartphone', or 'both'")
    active: Optional[bool] = Field(None, description="True=Start detection, False=End detection")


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
    target_devices: str = "ALL (2 Lights, 3 Fans, 2 CCTV Cameras)"
    action: str = "OFF"
    trigger_time: str = "19:00:00"  # 7:00 PM
    days_of_week: str = "ALL"
    enabled: bool = True
    last_triggered: Optional[str] = None


class ScheduleUpdateRequest(BaseModel):
    name: Optional[str] = None
    trigger_time: Optional[str] = Field(None, description="Time formatted as HH:MM or HH:MM:SS (e.g. '19:00:00')")
    enabled: Optional[bool] = None


class ESP32HeartbeatRequest(BaseModel):
    ip_address: Optional[str] = Field(None, description="ESP32 local IP address")
    wifi_rssi: Optional[int] = Field(None, description="Wi-Fi RSSI signal strength (dBm)")
    uptime_seconds: Optional[int] = Field(None, description="ESP32 uptime in seconds")
    mac_address: Optional[str] = Field(None, description="ESP32 MAC address")
    firmware_version: Optional[str] = Field(default="1.0.0", description="Firmware version")


class ESP32StatusResponse(BaseModel):
    status: str = "ok"
    server_time: str
    server_time_iso: str
    auto_shutoff_time: str
    auto_shutoff_enabled: bool
    devices: Dict[str, bool]
    pins: Dict[str, int]
    active_low_pins: Dict[str, int]
    esp32_command: str = "SYNC"


# -------------------------------------------------------------
# In-Memory Default Store (mirrors DB for zero-latency & standalone support)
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
        "updated_at": datetime.now(timezone.utc).isoformat(),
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
        "updated_at": datetime.now(timezone.utc).isoformat(),
    },
    "fan-1": {
        "id": "fan-1",
        "name": "E-Fan 1 (Left)",
        "device_type": "fan",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": 21,
        "location": "Classroom - Left Wall",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    },
    "fan-2": {
        "id": "fan-2",
        "name": "E-Fan 2 (Center)",
        "device_type": "fan",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": 22,
        "location": "Classroom - Center Ceiling",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    },
    "fan-3": {
        "id": "fan-3",
        "name": "E-Fan 3 (Right)",
        "device_type": "fan",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": 23,
        "location": "Classroom - Right Wall",
        "updated_at": datetime.now(timezone.utc).isoformat(),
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
        details="Smart device control service initialized for 2 Lights and 3 E-Fans.",
        created_at=datetime.now(timezone.utc).isoformat(),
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
    "firmware_version": "1.0.0",
}


def shut_off_all_devices(trigger_reason: str = "7:00 PM Auto-Shutoff") -> Dict[str, Any]:
    """Switches off all 5 smart devices and powers OFF the 2 CCTV cameras, recording the auto-shutoff log."""
    now_iso = datetime.now(LOCAL_TZ).isoformat()
    classroom_state.light_1 = False
    classroom_state.light_2 = False
    classroom_state.fan_1 = False
    classroom_state.fan_2 = False
    classroom_state.fan_3 = False
    # Power OFF the 2 CCTV cameras and end active AI detection
    classroom_state.cctv_1 = False
    classroom_state.cctv_2 = False
    classroom_state.cctv_ai_active = False
    classroom_state.updated_at = now_iso

    sync_classroom_state_to_devices()

    # Log entry
    log_entry = DeviceActivityLog(
        id=len(activity_logs) + 1,
        device_id=None,
        device_name="All Devices (2 Lights, 3 E-Fans, 2 CCTV Cameras)",
        action="AUTO_SHUTOFF_7PM",
        status_after="OFF",
        power_level_after=0,
        triggered_by="time_schedule",
        details=f"{trigger_reason}: All 5 smart devices and 2 CCTV Cameras automatically powered OFF.",
        created_at=now_iso,
    )
    activity_logs.insert(0, log_entry)
    active_schedule.last_triggered = now_iso
    return {"success": True, "classroom_state": classroom_state, "log": log_entry}


async def check_and_run_schedules():
    """Checks the time against active schedule and triggers auto shutoff when 7:00 PM is reached."""
    global last_shutoff_trigger_date
    if not active_schedule.enabled:
        return

    now_local = datetime.now(LOCAL_TZ)
    current_date_str = now_local.strftime("%Y-%m-%d")

    # Parse schedule trigger time (default 19:00:00 -> 19:00)
    target_time_parts = active_schedule.trigger_time.split(":")
    target_hour = int(target_time_parts[0])
    target_minute = int(target_time_parts[1]) if len(target_time_parts) > 1 else 0

    if now_local.hour == target_hour and now_local.minute == target_minute:
        if last_shutoff_trigger_date != current_date_str:
            last_shutoff_trigger_date = current_date_str
            print(f"[{now_local.isoformat()}] Triggering scheduled auto-shutoff ({active_schedule.name})...")
            shut_off_all_devices(trigger_reason=f"Scheduled Auto-Shutoff at {active_schedule.trigger_time}")


async def schedule_monitor_loop():
    """Background task running every 5 seconds to monitor schedule triggers."""
    while True:
        try:
            await check_and_run_schedules()
        except Exception as e:
            print(f"Schedule monitor loop error: {e}")
        await asyncio.sleep(5)



def sync_classroom_state_to_devices():
    """Keeps the normalized device store in sync with the column matrix."""
    now = datetime.now(timezone.utc).isoformat()
    # Light 1
    device_store["light-1"]["is_active"] = classroom_state.light_1
    device_store["light-1"]["status"] = "ON" if classroom_state.light_1 else "OFF"
    device_store["light-1"]["power_level"] = 1 if classroom_state.light_1 else 0
    device_store["light-1"]["updated_at"] = now

    # Light 2
    device_store["light-2"]["is_active"] = classroom_state.light_2
    device_store["light-2"]["status"] = "ON" if classroom_state.light_2 else "OFF"
    device_store["light-2"]["power_level"] = 1 if classroom_state.light_2 else 0
    device_store["light-2"]["updated_at"] = now

    # Fan 1
    device_store["fan-1"]["is_active"] = classroom_state.fan_1
    device_store["fan-1"]["status"] = "ON" if classroom_state.fan_1 else "OFF"
    device_store["fan-1"]["power_level"] = 1 if classroom_state.fan_1 else 0
    device_store["fan-1"]["updated_at"] = now

    # Fan 2
    device_store["fan-2"]["is_active"] = classroom_state.fan_2
    device_store["fan-2"]["status"] = "ON" if classroom_state.fan_2 else "OFF"
    device_store["fan-2"]["power_level"] = 1 if classroom_state.fan_2 else 0
    device_store["fan-2"]["updated_at"] = now

    # Fan 3
    device_store["fan-3"]["is_active"] = classroom_state.fan_3
    device_store["fan-3"]["status"] = "ON" if classroom_state.fan_3 else "OFF"
    device_store["fan-3"]["power_level"] = 1 if classroom_state.fan_3 else 0
    device_store["fan-3"]["updated_at"] = now


def sync_device_to_classroom_state(device_id: str):
    """Keeps the column matrix in sync when a device is modified individually."""
    dev = device_store.get(device_id)
    if not dev:
        return
    if device_id == "light-1":
        classroom_state.light_1 = dev["is_active"]
    elif device_id == "light-2":
        classroom_state.light_2 = dev["is_active"]
    elif device_id == "fan-1":
        classroom_state.fan_1 = dev["is_active"]
    elif device_id == "fan-2":
        classroom_state.fan_2 = dev["is_active"]
    elif device_id == "fan-3":
        classroom_state.fan_3 = dev["is_active"]
    classroom_state.updated_at = datetime.now(timezone.utc).isoformat()


# -------------------------------------------------------------
# API Endpoints
# -------------------------------------------------------------

@router.get("", response_model=List[SmartDevice], summary="List all Smart Devices")
async def list_devices():
    """Returns the list of all smart devices (2 Lights and 3 E-Fans) with current states."""
    return [SmartDevice(**dev) for dev in device_store.values()]


@router.get("/classroom/state", response_model=ClassroomDeviceStates, summary="Get Column Matrix State")
async def get_classroom_state():
    """
    Returns the single-row column-based state for all devices:
    light_1, light_2, fan_1, fan_2, fan_3, auto_mode.
    """
    return classroom_state


@router.put("/classroom/state", response_model=ClassroomDeviceStates, summary="Update Column Matrix State")
async def update_classroom_state(payload: ClassroomStateUpdateRequest):
    """
    Bulk updates the classroom devices column matrix:
    light_1 (bool), light_2 (bool), fan_1 (bool), fan_2 (bool), fan_3 (bool), control_mode.
    """
    if payload.light_1 is not None:
        classroom_state.light_1 = payload.light_1
    if payload.light_2 is not None:
        classroom_state.light_2 = payload.light_2
    if payload.fan_1 is not None:
        classroom_state.fan_1 = payload.fan_1
    if payload.fan_2 is not None:
        classroom_state.fan_2 = payload.fan_2
    if payload.fan_3 is not None:
        classroom_state.fan_3 = payload.fan_3
    if payload.cctv_1 is not None:
        classroom_state.cctv_1 = payload.cctv_1
    if payload.cctv_2 is not None:
        classroom_state.cctv_2 = payload.cctv_2
    if payload.cctv_ai_mode is not None:
        classroom_state.cctv_ai_mode = payload.cctv_ai_mode
    if payload.cctv_ai_active is not None:
        classroom_state.cctv_ai_active = payload.cctv_ai_active
    if payload.control_mode is not None:
        classroom_state.control_mode = payload.control_mode

    classroom_state.updated_at = datetime.now(timezone.utc).isoformat()
    sync_classroom_state_to_devices()

    # Append activity log
    activity_logs.insert(
        0,
        DeviceActivityLog(
            id=len(activity_logs) + 1,
            device_id=None,
            device_name="Classroom Matrix",
            action="UPDATE_MATRIX",
            status_after="UPDATED",
            power_level_after=0,
            triggered_by="classroom_api",
            details=(
                f"L1={classroom_state.light_1}, L2={classroom_state.light_2}, "
                f"F1={classroom_state.fan_1}, F2={classroom_state.fan_2}, F3={classroom_state.fan_3}, "
                f"Mode={classroom_state.control_mode}"
            ),
            created_at=datetime.now(timezone.utc).isoformat(),
        ),
    )

    return classroom_state


@router.get("/classroom/logs", response_model=List[DeviceActivityLog], summary="Device Activity Logs")
async def get_device_logs(limit: int = 50):
    """Returns the most recent activity and toggle logs for the smart classroom devices."""
    return activity_logs[:limit]


# -------------------------------------------------------------
# CCTV Power & AI Detection Control Endpoints
# -------------------------------------------------------------

@router.get("/cctv/detection", summary="Get CCTV Detection Mode & Power State")
async def get_cctv_detection_state():
    """Returns current detection mode (vaping, smartphone, both), active state, and CCTV power states."""
    return {
        "active": classroom_state.cctv_ai_active,
        "mode": classroom_state.cctv_ai_mode,
        "cctv_1_power": classroom_state.cctv_1,
        "cctv_2_power": classroom_state.cctv_2,
        "updated_at": classroom_state.updated_at,
    }


@router.post("/cctv/detection", summary="Set CCTV Detection Mode and Start/End State")
async def set_cctv_detection_state(payload: CCTVDetectionRequest):
    """
    Sets AI vision detection mode: 'vaping', 'smartphone', or 'both'.
    active=True starts detection; active=False ends detection.
    """
    now_iso = datetime.now(LOCAL_TZ).isoformat()
    if payload.mode:
        m = payload.mode.lower()
        if m in ["vaping", "smartphone", "both"]:
            classroom_state.cctv_ai_mode = m
    if payload.active is not None:
        classroom_state.cctv_ai_active = payload.active
        # If starting detection, make sure CCTV cameras are turned ON
        if payload.active:
            classroom_state.cctv_1 = True
            classroom_state.cctv_2 = True

    classroom_state.updated_at = now_iso

    action_str = "STARTED" if classroom_state.cctv_ai_active else "ENDED"
    activity_logs.insert(
        0,
        DeviceActivityLog(
            id=len(activity_logs) + 1,
            device_id=None,
            device_name="CCTV AI Vision Engine",
            action=f"DETECTION_{action_str}",
            status_after="ACTIVE" if classroom_state.cctv_ai_active else "STOPPED",
            power_level_after=1 if classroom_state.cctv_ai_active else 0,
            triggered_by="user_control",
            details=f"AI Vision Detection {action_str}. Target: {classroom_state.cctv_ai_mode.upper()}.",
            created_at=now_iso,
        ),
    )
    return {
        "success": True,
        "active": classroom_state.cctv_ai_active,
        "mode": classroom_state.cctv_ai_mode,
        "cctv_1_power": classroom_state.cctv_1,
        "cctv_2_power": classroom_state.cctv_2,
        "updated_at": now_iso,
    }


@router.post("/cctv/power", summary="Toggle or Set Power for CCTV Cameras")
async def set_cctv_power(payload: CCTVMiniPowerRequest):
    """Turns power ON or OFF for Classroom CCTV 1, CCTV 2, or both."""
    now_iso = datetime.now(LOCAL_TZ).isoformat()
    cam_id = payload.camera_id.upper()
    if cam_id in ["CAM-1", "ALL"]:
        classroom_state.cctv_1 = payload.power
    if cam_id in ["CAM-2", "ALL"]:
        classroom_state.cctv_2 = payload.power

    if not classroom_state.cctv_1 and not classroom_state.cctv_2:
        classroom_state.cctv_ai_active = False

    classroom_state.updated_at = now_iso

    activity_logs.insert(
        0,
        DeviceActivityLog(
            id=len(activity_logs) + 1,
            device_id=None,
            device_name=f"CCTV Power ({payload.camera_id})",
            action="CCTV_POWER_CHANGE",
            status_after="ON" if payload.power else "OFF",
            power_level_after=1 if payload.power else 0,
            triggered_by="user_control",
            details=f"CCTV power switched {'ON' if payload.power else 'OFF'} for {payload.camera_id}.",
            created_at=now_iso,
        ),
    )
    return {
        "success": True,
        "cctv_1": classroom_state.cctv_1,
        "cctv_2": classroom_state.cctv_2,
        "cctv_ai_active": classroom_state.cctv_ai_active,
        "updated_at": now_iso,
    }


# -------------------------------------------------------------
# Time-Based Schedule Endpoints (7:00 PM Auto-Shutoff)
# -------------------------------------------------------------

@router.get("/schedule", response_model=DeviceSchedule, summary="Get Schedule Settings")
async def get_schedule():
    """Returns the current automated time-based schedule configuration."""
    return active_schedule


@router.patch("/schedule", response_model=DeviceSchedule, summary="Update Schedule Settings")
async def update_schedule(payload: ScheduleUpdateRequest):
    """Update auto-shutoff trigger time or enable/disable the schedule."""
    if payload.name is not None:
        active_schedule.name = payload.name
    if payload.trigger_time is not None:
        # Validate format
        parts = payload.trigger_time.split(":")
        if len(parts) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid time format. Please provide HH:MM or HH:MM:SS (e.g. '19:00:00').",
            )
        active_schedule.trigger_time = payload.trigger_time if len(parts) == 3 else f"{payload.trigger_time}:00"
    if payload.enabled is not None:
        active_schedule.enabled = payload.enabled
    return active_schedule


@router.post("/schedule/trigger-test", summary="Manually Test 7:00 PM Auto-Shutoff")
async def trigger_test_auto_shutoff():
    """
    Manually triggers the 7:00 PM auto-shutoff routine immediately.
    Switches OFF all 2 Lights and 3 E-Fans and logs the action.
    """
    res = shut_off_all_devices(trigger_reason="Manual Test of 7:00 PM Auto-Shutoff")
    return res


# -------------------------------------------------------------
# ESP32 Microcontroller Integration Endpoints
# -------------------------------------------------------------

@router.get("/esp32/status", response_model=ESP32StatusResponse, summary="ESP32 Optimized Status & Pin Map")
async def get_esp32_status():
    """
    High-performance endpoint tailored for the ESP32 microcontroller.
    Returns binary relay pin states (Pins 18, 19, 21, 22, 23) and server time.
    """
    now_local = datetime.now(LOCAL_TZ)
    # Standard active-high relays (1 = ON, 0 = OFF)
    pins = {
        "18": 1 if classroom_state.light_1 else 0,
        "19": 1 if classroom_state.light_2 else 0,
        "21": 1 if classroom_state.fan_1 else 0,
        "22": 1 if classroom_state.fan_2 else 0,
        "23": 1 if classroom_state.fan_3 else 0,
    }
    # Active-low relays (0 = ON, 1 = OFF, common on 5V relay modules)
    active_low_pins = {k: (0 if v == 1 else 1) for k, v in pins.items()}

    return ESP32StatusResponse(
        status="ok",
        server_time=now_local.strftime("%H:%M:%S"),
        server_time_iso=now_local.isoformat(),
        auto_shutoff_time=active_schedule.trigger_time,
        auto_shutoff_enabled=active_schedule.enabled,
        devices={
            "light_1": classroom_state.light_1,
            "light_2": classroom_state.light_2,
            "fan_1": classroom_state.fan_1,
            "fan_2": classroom_state.fan_2,
            "fan_3": classroom_state.fan_3,
        },
        pins=pins,
        active_low_pins=active_low_pins,
        esp32_command="SYNC",
    )


@router.post("/esp32/heartbeat", summary="Record ESP32 Heartbeat")
async def esp32_heartbeat(payload: ESP32HeartbeatRequest):
    """Allows the ESP32 to ping the backend with telemetry (IP, Wi-Fi RSSI, uptime)."""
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
    }


@router.get("/esp32/heartbeat", summary="Get ESP32 Telemetry Status")
async def get_esp32_heartbeat_status():
    """Returns the latest connection status and telemetry of the ESP32."""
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
# Parameterized Individual Device Endpoints (Keep below static routes!)
# -------------------------------------------------------------

@router.get("/{device_id}", response_model=SmartDevice, summary="Get Device Details")
async def get_device(device_id: str):
    """Returns real-time status and configuration of a specific device."""
    dev = device_store.get(device_id)
    if not dev:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{device_id}' not found. Available devices: {list(device_store.keys())}",
        )
    return SmartDevice(**dev)


@router.patch("/{device_id}", response_model=SmartDevice, summary="Update Device State")
async def update_device(device_id: str, payload: DeviceUpdateRequest):
    """
    Toggle power or adjust state for a device.
    For lights and fans: status ON/OFF or is_active true/false.
    """
    dev = device_store.get(device_id)
    if not dev:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{device_id}' not found.",
        )

    action = "UPDATED"
    if payload.is_active is not None:
        dev["is_active"] = payload.is_active
        dev["status"] = "ON" if payload.is_active else "OFF"
        action = "TURN_ON" if payload.is_active else "TURN_OFF"
        if dev["device_type"] == "fan":
            if not payload.is_active:
                dev["power_level"] = 0
            elif dev["power_level"] == 0:
                dev["power_level"] = 1
        elif dev["device_type"] == "light":
            dev["power_level"] = 1 if payload.is_active else 0

    if payload.status is not None:
        normalized_status = payload.status.upper()
        dev["status"] = normalized_status
        dev["is_active"] = (normalized_status == "ON")
        action = f"SET_STATUS_{normalized_status}"
        if dev["device_type"] == "fan":
            if not dev["is_active"]:
                dev["power_level"] = 0
            elif dev["power_level"] == 0:
                dev["power_level"] = 1

    if payload.power_level is not None:
        dev["power_level"] = payload.power_level
        dev["is_active"] = (payload.power_level > 0)
        dev["status"] = "ON" if payload.power_level > 0 else "OFF"
        action = f"SET_POWER_LEVEL_{payload.power_level}"

    dev["updated_at"] = datetime.now(timezone.utc).isoformat()
    sync_device_to_classroom_state(device_id)

    # Append activity log
    activity_logs.insert(
        0,
        DeviceActivityLog(
            id=len(activity_logs) + 1,
            device_id=device_id,
            device_name=dev["name"],
            action=action,
            status_after=dev["status"],
            power_level_after=dev["power_level"],
            triggered_by="user_api",
            details=f"Device {dev['name']} set to {dev['status']} (level {dev['power_level']})",
            created_at=datetime.now(timezone.utc).isoformat(),
        ),
    )

    return SmartDevice(**dev)


