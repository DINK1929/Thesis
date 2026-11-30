from datetime import datetime, timezone, timedelta
import requests
from flask import Blueprint, jsonify, current_app, request

api_bp = Blueprint("api", __name__)

LOCAL_TZ = timezone(timedelta(hours=8))

# All CCTV Cameras operate Always-On (24/7 Live Feed); AI/Motion detection starts/ends independently.
SAMPLE_CAMERAS = [
    {
        "id": "cam-1",
        "name": "Classroom Front View",
        "location": "Classroom 1 - Board & Ceiling",
        "status": "online",
        "always_on": True,
        "fps": 30,
        "resolution": "1920x1080",
        "stream_url": "/static/img/placeholder_feed.svg",
        "codec": "H.264",
        "recording": True,
    },
    {
        "id": "cam-2",
        "name": "Classroom Rear View",
        "location": "Classroom 1 - Rear Corner",
        "status": "online",
        "always_on": True,
        "fps": 25,
        "resolution": "1920x1080",
        "stream_url": "/static/img/placeholder_feed.svg",
        "codec": "H.264",
        "recording": True,
    },
    {
        "id": "cam-3",
        "name": "Entrance & Corridor",
        "location": "Hallway - Door A",
        "status": "online",
        "always_on": True,
        "fps": 30,
        "resolution": "2560x1440",
        "stream_url": "/static/img/placeholder_feed.svg",
        "codec": "H.265",
        "recording": True,
    },
    {
        "id": "cam-4",
        "name": "Perimeter Monitor",
        "location": "East Corridor Exterior",
        "status": "online",
        "always_on": True,
        "fps": 25,
        "resolution": "1920x1080",
        "stream_url": "/static/img/placeholder_feed.svg",
        "codec": "H.264",
        "recording": True,
    },
]

LOCAL_DEVICES = [
    {"id": "light-1", "name": "Light 1 (Front)", "device_type": "light", "status": "OFF", "is_active": False, "power_level": 0, "pin_gpio": 18, "location": "Classroom - Front Board Area"},
    {"id": "light-2", "name": "Light 2 (Rear)", "device_type": "light", "status": "OFF", "is_active": False, "power_level": 0, "pin_gpio": 19, "location": "Classroom - Rear Area"},
    {"id": "fan-1", "name": "E-Fan 1 (Front Left)", "device_type": "fan", "status": "OFF", "is_active": False, "power_level": 0, "pin_gpio": None, "location": "Classroom - Front Left Wall"},
    {"id": "fan-2", "name": "E-Fan 2 (Front Right)", "device_type": "fan", "status": "OFF", "is_active": False, "power_level": 0, "pin_gpio": None, "location": "Classroom - Front Right Wall"},
    {"id": "fan-3", "name": "E-Fan 3 (Rear Left)", "device_type": "fan", "status": "OFF", "is_active": False, "power_level": 0, "pin_gpio": None, "location": "Classroom - Rear Left Wall"},
    {"id": "fan-4", "name": "E-Fan 4 (Rear Right)", "device_type": "fan", "status": "OFF", "is_active": False, "power_level": 0, "pin_gpio": None, "location": "Classroom - Rear Right Wall"},
]

LOCAL_CLASSROOM_STATE = {
    "room_id": "classroom-1",
    "lights_on": False,
    "fans_on": False,
    "light_1": False,
    "light_2": False,
    "fan_1": False,
    "fan_2": False,
    "fan_3": False,
    "fan_4": False,
    "cctv_always_on": True,
    "cctv_detection_active": False,
    "cctv_detection_target": "both",
    "control_mode": "manual",
    "updated_at": datetime.now(LOCAL_TZ).isoformat(),
}

LOCAL_SCHEDULE = {
    "id": 1,
    "name": "Evening Auto-Shutoff (7:00 PM)",
    "target_devices": "LIGHTS_FANS_CCTV_DETECTION",
    "action": "OFF",
    "trigger_time": "19:00:00",
    "days_of_week": "ALL",
    "enabled": True,
    "last_triggered": None,
}

LOCAL_LOGS = [
    {
        "id": 1,
        "device_id": None,
        "device_name": "System",
        "action": "INITIALIZE",
        "status_after": "READY",
        "power_level_after": 0,
        "triggered_by": "system",
        "details": "Smart Classroom initialized: Single Lights switch, Single E-Fans switch, Always-On CCTV Detection.",
        "created_at": datetime.now(LOCAL_TZ).isoformat(),
    }
]

LOCAL_TAPO_STATUS = {
    "enabled": False,
    "configured": False,
    "plug_ip": "",
    "username": "",
    "has_password": False,
    "plug_model": "generic",
    "plug_name": None,
    "mac_address": None,
    "detected_model": None,
    "rssi": None,
    "device_on": None,
    "last_sync_ok": False,
    "last_error": None,
    "last_synced_at": None,
}

LOCAL_TUYA_STATUS = {
    "enabled": False,
    "configured": False,
    "configured_count": 0,
    "last_sync_ok": False,
    "last_error": None,
    "switch_1": {
        "slot": "switch_1",
        "label": "Light Switch 1 (Front / Gang 1)",
        "configured": False,
        "device_id": "",
        "ip": "",
        "has_local_key": False,
        "version": "auto",
        "dps": "1",
        "detected_version": None,
        "device_on": None,
        "dps_state": {},
        "last_sync_ok": False,
        "last_error": None,
        "last_synced_at": None,
    },
    "switch_2": {
        "slot": "switch_2",
        "label": "Light Switch 2 (Rear / Optional)",
        "configured": False,
        "device_id": "",
        "ip": "",
        "has_local_key": False,
        "version": "auto",
        "dps": "1",
        "detected_version": None,
        "device_on": None,
        "dps_state": {},
        "last_sync_ok": False,
        "last_error": None,
        "last_synced_at": None,
    },
}


def _backend_url() -> str:
    return current_app.config.get("BACKEND_API_URL", "http://localhost:8000")


def _sync_local_devices_from_state(state: dict):
    for dev in LOCAL_DEVICES:
        if dev["device_type"] == "light":
            active = bool(state.get("lights_on", False))
        else:
            active = bool(state.get("fans_on", False))
        dev["is_active"] = active
        dev["status"] = "ON" if active else "OFF"
        dev["power_level"] = 1 if active else 0


def _append_local_log(device_name: str, action: str, status_after: str, triggered_by: str, details: str):
    LOCAL_LOGS.insert(0, {
        "id": (LOCAL_LOGS[0]["id"] + 1) if LOCAL_LOGS else 1,
        "device_id": None,
        "device_name": device_name,
        "action": action,
        "status_after": status_after,
        "power_level_after": 1 if status_after in ("ON", "ACTIVE", "ENABLED") else 0,
        "triggered_by": triggered_by,
        "details": details,
        "created_at": datetime.now(LOCAL_TZ).isoformat(),
    })


def fetch_classroom_state() -> dict:
    """Fetch authoritative classroom state from FastAPI backend with local fallback."""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/devices/classroom/state", timeout=1.5)
            if res.status_code == 200:
                data = res.json()
                LOCAL_CLASSROOM_STATE.update(data)
                _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
                return data
        except requests.exceptions.RequestException:
            pass
    return dict(LOCAL_CLASSROOM_STATE)


def fetch_schedule() -> dict:
    """Fetch authoritative schedule configuration from FastAPI backend with local fallback."""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/devices/schedule", timeout=1.5)
            if res.status_code == 200:
                data = res.json()
                LOCAL_SCHEDULE.update(data)
                return data
        except requests.exceptions.RequestException:
            pass
    return dict(LOCAL_SCHEDULE)


def fetch_activity_logs(limit: int = 30) -> list:
    """Fetch activity logs from FastAPI backend with local fallback."""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/devices/classroom/logs?limit={limit}", timeout=1.5)
            if res.status_code == 200:
                return res.json()
        except requests.exceptions.RequestException:
            pass
    return LOCAL_LOGS[:limit]


def fetch_esp32_telemetry() -> dict:
    """Fetch ESP32 heartbeat telemetry from FastAPI backend with safe default."""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/devices/esp32/heartbeat", timeout=1.5)
            if res.status_code == 200:
                return res.json()
        except requests.exceptions.RequestException:
            pass
    return {"online": False, "last_seen": None, "ip_address": None, "wifi_rssi": None, "firmware_version": "1.1.0"}


def fetch_tapo_status() -> dict:
    """Fetch Tapo Smart Plug status & configuration from FastAPI backend with safe fallback."""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/devices/tapo/status", timeout=1.5)
            if res.status_code == 200:
                data = res.json()
                LOCAL_TAPO_STATUS.update(data)
                return data
        except requests.exceptions.RequestException:
            pass
    return dict(LOCAL_TAPO_STATUS)


def fetch_tuya_status() -> dict:
    """Fetch Tuya Smart Wall Switches status & configuration from FastAPI backend with safe fallback."""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/devices/tuya/status", timeout=1.5)
            if res.status_code == 200:
                data = res.json()
                LOCAL_TUYA_STATUS.update(data)
                return data
        except requests.exceptions.RequestException:
            pass
    return {
        **LOCAL_TUYA_STATUS,
        "switch_1": dict(LOCAL_TUYA_STATUS["switch_1"]),
        "switch_2": dict(LOCAL_TUYA_STATUS["switch_2"]),
    }


# =============================================================
# Core Health, Cameras & Backend Diagnostics
# =============================================================

@api_bp.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint for Flask service."""
    return jsonify({
        "status": "ok",
        "service": "cctv-website",
        "timestamp": datetime.now(LOCAL_TZ).isoformat(),
        "backend_url": _backend_url(),
    })


@api_bp.route("/cameras", methods=["GET"])
def get_cameras():
    """Retrieve Always-On CCTV cameras alongside current detection status."""
    state = fetch_classroom_state()
    return jsonify({
        "total": len(SAMPLE_CAMERAS),
        "always_on": True,
        "detection_active": bool(state.get("cctv_detection_active", False)),
        "detection_target": state.get("cctv_detection_target", "both"),
        "cameras": SAMPLE_CAMERAS,
    })


@api_bp.route("/cameras/<camera_id>", methods=["GET"])
def get_camera(camera_id):
    """Retrieve details for a single CCTV camera."""
    camera = next((c for c in SAMPLE_CAMERAS if c["id"] == camera_id), None)
    if not camera:
        return jsonify({"error": "Camera not found", "id": camera_id}), 404
    return jsonify(camera)


@api_bp.route("/backend-status", methods=["GET"])
def check_backend_status():
    """Verify connectivity with the FastAPI backend."""
    backend_url = _backend_url()
    try:
        response = requests.get(f"{backend_url}/health", timeout=2.0)
        return jsonify({
            "connected": response.status_code == 200,
            "backend_url": backend_url,
            "status_code": response.status_code,
            "response": response.json() if "application/json" in response.headers.get("content-type", "") else response.text,
        })
    except requests.exceptions.RequestException as e:
        return jsonify({
            "connected": False,
            "backend_url": backend_url,
            "error": str(e),
            "note": "FastAPI backend may not be running yet.",
        }), 503


# =============================================================
# Unified Classroom Switches, CCTV Detection & Auto-Shutoff API
# =============================================================

@api_bp.route("/devices", methods=["GET"])
def get_devices():
    """Retrieve hardware relay nodes."""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/devices", timeout=1.5)
            if res.status_code == 200:
                return jsonify({"source": "backend", "devices": res.json()})
        except requests.exceptions.RequestException:
            pass
    return jsonify({"source": "local", "devices": LOCAL_DEVICES})


@api_bp.route("/devices/groups/lights", methods=["POST"])
def toggle_lights_group():
    """Unified switch controlling both Classroom Lights together."""
    payload = request.get_json(silent=True) or {}
    target = payload.get("is_active")

    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(
                f"{_backend_url()}/api/v1/devices/groups/lights",
                json={"is_active": target} if target is not None else {},
                timeout=6.0,
            )
            if res.status_code == 200:
                state = res.json()
                LOCAL_CLASSROOM_STATE.update(state)
                _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
                return jsonify({"success": True, "classroom_state": state, "tuya": fetch_tuya_status()})
        except requests.exceptions.RequestException:
            pass

    new_val = (not LOCAL_CLASSROOM_STATE["lights_on"]) if target is None else bool(target)
    LOCAL_CLASSROOM_STATE["lights_on"] = new_val
    LOCAL_CLASSROOM_STATE["light_1"] = new_val
    LOCAL_CLASSROOM_STATE["light_2"] = new_val
    LOCAL_CLASSROOM_STATE["updated_at"] = datetime.now(LOCAL_TZ).isoformat()
    _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
    _append_local_log(
        "Classroom Lights (2 Units)",
        "LIGHTS_ON" if new_val else "LIGHTS_OFF",
        "ON" if new_val else "OFF",
        "user_ui",
        f"Unified Lights Switch turned {'ON' if new_val else 'OFF'}.",
    )
    return jsonify({"success": True, "classroom_state": LOCAL_CLASSROOM_STATE})


@api_bp.route("/devices/groups/fans", methods=["POST"])
def toggle_fans_group():
    """Unified switch controlling all 4 Classroom E-Fans together."""
    payload = request.get_json(silent=True) or {}
    target = payload.get("is_active")

    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(
                f"{_backend_url()}/api/v1/devices/groups/fans",
                json={"is_active": target} if target is not None else {},
                timeout=6.0,
            )
            if res.status_code == 200:
                state = res.json()
                LOCAL_CLASSROOM_STATE.update(state)
                _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
                return jsonify({"success": True, "classroom_state": state, "tapo": fetch_tapo_status()})
        except requests.exceptions.RequestException:
            pass

    new_val = (not LOCAL_CLASSROOM_STATE["fans_on"]) if target is None else bool(target)
    LOCAL_CLASSROOM_STATE["fans_on"] = new_val
    LOCAL_CLASSROOM_STATE["fan_1"] = new_val
    LOCAL_CLASSROOM_STATE["fan_2"] = new_val
    LOCAL_CLASSROOM_STATE["fan_3"] = new_val
    LOCAL_CLASSROOM_STATE["fan_4"] = new_val
    LOCAL_CLASSROOM_STATE["updated_at"] = datetime.now(LOCAL_TZ).isoformat()
    _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
    _append_local_log(
        "Classroom E-Fans (4 Units)",
        "FANS_ON" if new_val else "FANS_OFF",
        "ON" if new_val else "OFF",
        "user_ui",
        f"Unified E-Fans Switch turned {'ON' if new_val else 'OFF'}.",
    )
    return jsonify({"success": True, "classroom_state": LOCAL_CLASSROOM_STATE})


VALID_DETECTION_TARGETS = {
    "vaping": "vaping",
    "phone_use": "phone_use",
    "unauthorized_phone_use": "phone_use",
    "unautorize_phone_use": "phone_use",
    "both": "both",
}


@api_bp.route("/devices/cctv/detection", methods=["POST"])
def toggle_cctv_detection():
    """Start/End CCTV Detection and/or set target ('vaping', 'phone_use', 'both')."""
    payload = request.get_json(silent=True) or {}
    active_val = payload.get("active")
    target_val = payload.get("target")

    forward_body = {}
    if active_val is not None:
        forward_body["active"] = bool(active_val)
    if target_val is not None:
        forward_body["target"] = str(target_val)

    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(
                f"{_backend_url()}/api/v1/devices/cctv/detection",
                json=forward_body,
                timeout=1.5,
            )
            if res.status_code == 200:
                state = res.json()
                LOCAL_CLASSROOM_STATE.update(state)
                return jsonify({"success": True, "classroom_state": state})
            return jsonify({"success": False, "error": res.text}), res.status_code
        except requests.exceptions.RequestException:
            pass

    if target_val is not None:
        norm_key = str(target_val).strip().lower().replace("-", "_").replace(" ", "_")
        if norm_key not in VALID_DETECTION_TARGETS:
            return jsonify({"success": False, "error": "Invalid detection target"}), 400
        LOCAL_CLASSROOM_STATE["cctv_detection_target"] = VALID_DETECTION_TARGETS[norm_key]

    if active_val is not None:
        LOCAL_CLASSROOM_STATE["cctv_detection_active"] = bool(active_val)
    elif target_val is None:
        LOCAL_CLASSROOM_STATE["cctv_detection_active"] = not LOCAL_CLASSROOM_STATE["cctv_detection_active"]

    LOCAL_CLASSROOM_STATE["cctv_always_on"] = True
    LOCAL_CLASSROOM_STATE["updated_at"] = datetime.now(LOCAL_TZ).isoformat()
    _append_local_log(
        "CCTV AI Detection",
        "DETECTION_STARTED" if LOCAL_CLASSROOM_STATE["cctv_detection_active"] else "DETECTION_UPDATED",
        "ACTIVE" if LOCAL_CLASSROOM_STATE["cctv_detection_active"] else "STOPPED",
        "user_ui",
        f"CCTV Detection updated (active={LOCAL_CLASSROOM_STATE['cctv_detection_active']}, target={LOCAL_CLASSROOM_STATE['cctv_detection_target']}).",
    )
    return jsonify({"success": True, "classroom_state": LOCAL_CLASSROOM_STATE})


@api_bp.route("/devices/schedule", methods=["GET", "PATCH", "POST"])
def schedule_endpoint():
    """Get, enable/disable, or update the time-based auto-shutoff switch."""
    if request.method == "GET":
        return jsonify(fetch_schedule())

    payload = request.get_json(silent=True) or {}
    if not current_app.config.get("TESTING"):
        try:
            res = requests.patch(f"{_backend_url()}/api/v1/devices/schedule", json=payload, timeout=1.5)
            if res.status_code == 200:
                data = res.json()
                LOCAL_SCHEDULE.update(data)
                return jsonify({"success": True, "schedule": data})
            return jsonify({"success": False, "error": res.text}), res.status_code
        except requests.exceptions.RequestException:
            pass

    if "enabled" in payload:
        LOCAL_SCHEDULE["enabled"] = bool(payload["enabled"])
    if "trigger_time" in payload and payload["trigger_time"]:
        t = str(payload["trigger_time"]).strip()
        LOCAL_SCHEDULE["trigger_time"] = t if len(t.split(":")) == 3 else f"{t}:00"
    if "name" in payload and payload["name"]:
        LOCAL_SCHEDULE["name"] = payload["name"]
    return jsonify({"success": True, "schedule": LOCAL_SCHEDULE})


@api_bp.route("/devices/schedule/trigger-test", methods=["POST"])
def trigger_schedule_test():
    """Manually trigger the time-based auto-shutoff (Lights OFF, E-Fans OFF, CCTV Detection Ended)."""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/devices/schedule/trigger-test", timeout=2.0)
            if res.status_code == 200:
                data = res.json()
                if "classroom_state" in data:
                    LOCAL_CLASSROOM_STATE.update(data["classroom_state"])
                    _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
                return jsonify(data)
        except requests.exceptions.RequestException:
            pass

    now_iso = datetime.now(LOCAL_TZ).isoformat()
    LOCAL_CLASSROOM_STATE.update({
        "lights_on": False,
        "fans_on": False,
        "light_1": False,
        "light_2": False,
        "fan_1": False,
        "fan_2": False,
        "fan_3": False,
        "fan_4": False,
        "cctv_always_on": True,
        "cctv_detection_active": False,
        "updated_at": now_iso,
    })
    _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
    LOCAL_SCHEDULE["last_triggered"] = now_iso
    _append_local_log(
        "All Classroom Systems",
        "AUTO_SHUTOFF",
        "OFF",
        "time_schedule",
        "Manual Test of Time-Based Auto-Shutoff: Lights OFF, E-Fans OFF, CCTV Detection Ended.",
    )
    return jsonify({"success": True, "classroom_state": LOCAL_CLASSROOM_STATE})


@api_bp.route("/devices/classroom/state", methods=["GET", "POST"])
def classroom_state_endpoint():
    """Retrieve or update the classroom state matrix."""
    if request.method == "GET":
        return jsonify(fetch_classroom_state())

    data = request.get_json(silent=True) or {}
    if not current_app.config.get("TESTING"):
        try:
            res = requests.put(f"{_backend_url()}/api/v1/devices/classroom/state", json=data, timeout=1.5)
            if res.status_code == 200:
                state = res.json()
                LOCAL_CLASSROOM_STATE.update(state)
                _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
                return jsonify(state)
        except requests.exceptions.RequestException:
            pass

    for key in ["lights_on", "fans_on", "light_1", "light_2", "fan_1", "fan_2", "fan_3", "fan_4", "cctv_detection_active", "cctv_detection_target", "control_mode"]:
        if key in data:
            LOCAL_CLASSROOM_STATE[key] = data[key]
    LOCAL_CLASSROOM_STATE["cctv_always_on"] = True
    _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
    return jsonify(LOCAL_CLASSROOM_STATE)


@api_bp.route("/devices/classroom/logs", methods=["GET"])
def classroom_logs_endpoint():
    """Retrieve device, detection, and schedule activity logs."""
    limit = request.args.get("limit", 30, type=int)
    return jsonify(fetch_activity_logs(limit=limit))


@api_bp.route("/devices/esp32/status", methods=["GET"])
def esp32_status_proxy():
    """Proxy ESP32 GPIO pin status."""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/devices/esp32/status", timeout=1.5)
            if res.status_code == 200:
                return jsonify(res.json())
        except requests.exceptions.RequestException:
            pass
    state = LOCAL_CLASSROOM_STATE
    return jsonify({
        "status": "ok",
        "auto_shutoff_time": LOCAL_SCHEDULE["trigger_time"],
        "auto_shutoff_enabled": LOCAL_SCHEDULE["enabled"],
        "lights_on": state["lights_on"],
        "fans_on": state["fans_on"],
        "cctv_always_on": True,
        "cctv_detection_active": state["cctv_detection_active"],
        "cctv_detection_target": state.get("cctv_detection_target", "both"),
        "pins": {
            "18": 1 if state["lights_on"] else 0,
            "19": 1 if state["lights_on"] else 0,
        },
    })


@api_bp.route("/devices/esp32/heartbeat", methods=["GET"])
def esp32_heartbeat_proxy():
    """Retrieve latest ESP32 telemetry status."""
    return jsonify(fetch_esp32_telemetry())


@api_bp.route("/devices/tapo/status", methods=["GET"])
def tapo_status_proxy():
    """Retrieve Tapo Smart Plug config and connection telemetry."""
    return jsonify(fetch_tapo_status())


@api_bp.route("/devices/tapo/config", methods=["GET", "PUT", "POST"])
def tapo_config_proxy():
    """Get or update Tapo Smart Plug configuration."""
    if request.method == "GET":
        return jsonify(fetch_tapo_status())

    payload = request.get_json(silent=True) or {}
    if not current_app.config.get("TESTING"):
        try:
            res = requests.put(f"{_backend_url()}/api/v1/devices/tapo/config", json=payload, timeout=8.0)
            data = res.json()
            if res.status_code == 200:
                if "tapo" in data:
                    LOCAL_TAPO_STATUS.update(data["tapo"])
                if "classroom_state" in data:
                    LOCAL_CLASSROOM_STATE.update(data["classroom_state"])
                    _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
                return jsonify(data)
            return jsonify({"success": False, "error": data}), res.status_code
        except requests.exceptions.RequestException as exc:
            return jsonify({"success": False, "error": str(exc)}), 503

    if "enabled" in payload:
        LOCAL_TAPO_STATUS["enabled"] = bool(payload["enabled"])
    if "plug_ip" in payload:
        LOCAL_TAPO_STATUS["plug_ip"] = str(payload["plug_ip"]).strip()
    if "username" in payload:
        LOCAL_TAPO_STATUS["username"] = str(payload["username"]).strip()
    if payload.get("password"):
        LOCAL_TAPO_STATUS["has_password"] = True
    if "plug_model" in payload:
        LOCAL_TAPO_STATUS["plug_model"] = str(payload["plug_model"]).strip().lower()
    LOCAL_TAPO_STATUS["configured"] = bool(
        LOCAL_TAPO_STATUS["plug_ip"] and LOCAL_TAPO_STATUS["username"] and LOCAL_TAPO_STATUS["has_password"]
    )
    return jsonify({"success": True, "tapo": dict(LOCAL_TAPO_STATUS), "classroom_state": LOCAL_CLASSROOM_STATE})


@api_bp.route("/devices/tapo/test", methods=["POST"])
def tapo_test_proxy():
    """Test live local connection to the Tapo Smart Plug."""
    payload = request.get_json(silent=True) or {}
    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/devices/tapo/test", json=payload, timeout=8.0)
            data = res.json()
            if "status" in data:
                LOCAL_TAPO_STATUS.update(data["status"])
            return jsonify(data), res.status_code
        except requests.exceptions.RequestException as exc:
            return jsonify({"ok": False, "error": str(exc)}), 503
    return jsonify({"ok": False, "error": "Testing mode: live Tapo hardware disabled.", "status": LOCAL_TAPO_STATUS})


@api_bp.route("/devices/tapo/scan", methods=["POST"])
def tapo_scan_proxy():
    """Scan local subnet for Tapo Smart Plugs on port 80."""
    payload = request.get_json(silent=True) or {}
    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/devices/tapo/scan", json=payload, timeout=15.0)
            return jsonify(res.json()), res.status_code
        except requests.exceptions.RequestException as exc:
            return jsonify({"ok": False, "error": str(exc), "hosts": []}), 503
    return jsonify({"ok": True, "subnet": payload.get("subnet", "192.168.1.0/24"), "scanned_hosts": 0, "hosts": []})


@api_bp.route("/devices/tuya/status", methods=["GET"])
def tuya_status_proxy():
    """Retrieve Tuya Smart Wall Switches config and connection telemetry."""
    return jsonify(fetch_tuya_status())


@api_bp.route("/devices/tuya/config", methods=["GET", "PUT", "POST"])
def tuya_config_proxy():
    """Get or update Tuya Smart Wall Switches configuration."""
    if request.method == "GET":
        return jsonify(fetch_tuya_status())

    payload = request.get_json(silent=True) or {}
    if not current_app.config.get("TESTING"):
        try:
            res = requests.put(f"{_backend_url()}/api/v1/devices/tuya/config", json=payload, timeout=12.0)
            data = res.json()
            if res.status_code == 200:
                if "tuya" in data:
                    LOCAL_TUYA_STATUS.update(data["tuya"])
                if "classroom_state" in data:
                    LOCAL_CLASSROOM_STATE.update(data["classroom_state"])
                    _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
                return jsonify(data)
            return jsonify({"success": False, "error": data}), res.status_code
        except requests.exceptions.RequestException as exc:
            return jsonify({"success": False, "error": str(exc)}), 503

    if "enabled" in payload:
        LOCAL_TUYA_STATUS["enabled"] = bool(payload["enabled"])
    for slot in ("switch_1", "switch_2"):
        if isinstance(payload.get(slot), dict):
            s_in = payload[slot]
            target = LOCAL_TUYA_STATUS[slot]
            for field_name in ("device_id", "ip", "version", "dps"):
                if field_name in s_in and s_in[field_name] is not None:
                    target[field_name] = str(s_in[field_name]).strip()
            if s_in.get("local_key"):
                target["has_local_key"] = True
            target["configured"] = bool(target["device_id"] and target["ip"] and target["has_local_key"])
    configured_count = sum(1 for slot in ("switch_1", "switch_2") if LOCAL_TUYA_STATUS[slot]["configured"])
    LOCAL_TUYA_STATUS["configured_count"] = configured_count
    LOCAL_TUYA_STATUS["configured"] = configured_count > 0
    return jsonify({"success": True, "tuya": fetch_tuya_status(), "classroom_state": LOCAL_CLASSROOM_STATE})


@api_bp.route("/devices/tuya/test", methods=["POST"])
def tuya_test_proxy():
    """Test live local connection to the Tuya Smart Wall Switch(es)."""
    payload = request.get_json(silent=True) or {}
    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/devices/tuya/test", json=payload, timeout=12.0)
            data = res.json()
            if "status" in data:
                LOCAL_TUYA_STATUS.update(data["status"])
            return jsonify(data), res.status_code
        except requests.exceptions.RequestException as exc:
            return jsonify({"ok": False, "error": str(exc)}), 503
    return jsonify({"ok": False, "error": "Testing mode: live Tuya hardware disabled.", "status": fetch_tuya_status()})


@api_bp.route("/devices/tuya/scan", methods=["POST"])
def tuya_scan_proxy():
    """Scan local subnet for Tuya Wi-Fi devices listening on port 6668."""
    payload = request.get_json(silent=True) or {}
    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/devices/tuya/scan", json=payload, timeout=18.0)
            return jsonify(res.json()), res.status_code
        except requests.exceptions.RequestException as exc:
            return jsonify({"ok": False, "error": str(exc), "hosts": []}), 503
    return jsonify({"ok": True, "subnet": payload.get("subnet", "192.168.1.0/24"), "scanned_hosts": 0, "hosts": []})


@api_bp.route("/devices/tuya/cloud-devices", methods=["POST"])
def tuya_cloud_devices_proxy():
    """Fetch Tuya Device IDs & Local Keys from Tuya IoT Cloud."""
    payload = request.get_json(silent=True) or {}
    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/devices/tuya/cloud-devices", json=payload, timeout=15.0)
            return jsonify(res.json()), res.status_code
        except requests.exceptions.RequestException as exc:
            return jsonify({"ok": False, "error": str(exc), "devices": []}), 503
    return jsonify({"ok": False, "error": "Testing mode: Tuya Cloud lookup disabled.", "devices": []})


@api_bp.route("/devices/<device_id>", methods=["GET"])
def get_device(device_id):
    """Retrieve details for a single hardware node."""
    dev = next((d for d in LOCAL_DEVICES if d["id"] == device_id), None)
    if not dev:
        return jsonify({"error": "Device not found", "id": device_id}), 404
    return jsonify(dev)


@api_bp.route("/devices/<device_id>/toggle", methods=["POST"])
def toggle_device(device_id):
    """Backward-compatible single node toggle that syncs its unified Light or E-Fan switch."""
    dev = next((d for d in LOCAL_DEVICES if d["id"] == device_id), None)
    if not dev:
        return jsonify({"error": "Device not found", "id": device_id}), 404

    new_state = not dev["is_active"]
    if dev["device_type"] == "light":
        res = toggle_lights_group_internal(new_state)
    else:
        res = toggle_fans_group_internal(new_state)
    updated_dev = next((d for d in LOCAL_DEVICES if d["id"] == device_id), dev)
    return jsonify({"success": True, "device": updated_dev, "classroom_state": res})


def toggle_lights_group_internal(target: bool) -> dict:
    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/devices/groups/lights", json={"is_active": target}, timeout=1.5)
            if res.status_code == 200:
                state = res.json()
                LOCAL_CLASSROOM_STATE.update(state)
                _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
                return state
        except requests.exceptions.RequestException:
            pass
    LOCAL_CLASSROOM_STATE["lights_on"] = target
    LOCAL_CLASSROOM_STATE["light_1"] = target
    LOCAL_CLASSROOM_STATE["light_2"] = target
    _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
    return dict(LOCAL_CLASSROOM_STATE)


def toggle_fans_group_internal(target: bool) -> dict:
    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/devices/groups/fans", json={"is_active": target}, timeout=1.5)
            if res.status_code == 200:
                state = res.json()
                LOCAL_CLASSROOM_STATE.update(state)
                _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
                return state
        except requests.exceptions.RequestException:
            pass
    LOCAL_CLASSROOM_STATE["fans_on"] = target
    LOCAL_CLASSROOM_STATE["fan_1"] = target
    LOCAL_CLASSROOM_STATE["fan_2"] = target
    LOCAL_CLASSROOM_STATE["fan_3"] = target
    LOCAL_CLASSROOM_STATE["fan_4"] = target
    _sync_local_devices_from_state(LOCAL_CLASSROOM_STATE)
    return dict(LOCAL_CLASSROOM_STATE)
