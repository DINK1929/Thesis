from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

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
    control_mode: str = Field(default="manual", description="'manual', 'automatic', or 'scheduled'")
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ClassroomStateUpdateRequest(BaseModel):
    light_1: Optional[bool] = None
    light_2: Optional[bool] = None
    fan_1: Optional[bool] = None
    fan_2: Optional[bool] = None
    fan_3: Optional[bool] = None
    control_mode: Optional[str] = None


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
    Toggle power or adjust speed level for a device.
    For lights: status ON/OFF or is_active true/false.
    For fans: speed 0-3 (0=Off, 1=Low, 2=Medium, 3=High).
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
    light_1 (bool), light_2 (bool), fan_1 (0-3), fan_2 (0-3), fan_3 (0-3), control_mode.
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

