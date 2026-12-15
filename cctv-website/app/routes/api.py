from datetime import datetime, timezone, timedelta
import uuid
import base64
import requests
from flask import Blueprint, Response, jsonify, current_app, request, stream_with_context

api_bp = Blueprint("api", __name__)

LOCAL_TZ = timezone(timedelta(hours=8))

# All CCTV Cameras operate Always-On (24/7 Live Feed); AI/Motion detection starts/ends independently.
SAMPLE_CAMERAS = [
    {
        "id": "cam-1",
        "name": "Classroom CCTV 1 (Front Board & Podium)",
        "location": "Room 301 - Front Area",
        "model": "Tapo C310",
        "status": "online",
        "connection_state": "unconfigured",
        "configured": False,
        "enabled": True,
        "powered_on": True,
        "always_on": True,
        "ip_address": "",
        "rtsp_port": 554,
        "username": "",
        "has_password": False,
        "stream_profile": "stream1",
        "masked_rtsp_url": "",
        "fps": 30,
        "actual_fps": 0.0,
        "resolution": "1920x1080",
        "stream_url": "/api/cameras/cam-1/stream",
        "snapshot_url": "/api/cameras/cam-1/snapshot",
        "codec": "H.264",
        "recording": True,
        "last_error": None,
        "ai_detection": ["Vaping", "Unauthorized Use of Smartphone"],
    },
    {
        "id": "cam-2",
        "name": "Classroom CCTV 2 (Rear Desks Wide-Angle)",
        "location": "Room 301 - Rear Area",
        "model": "Tapo C310",
        "status": "online",
        "connection_state": "unconfigured",
        "configured": False,
        "enabled": True,
        "powered_on": True,
        "always_on": True,
        "ip_address": "",
        "rtsp_port": 554,
        "username": "",
        "has_password": False,
        "stream_profile": "stream1",
        "masked_rtsp_url": "",
        "fps": 30,
        "actual_fps": 0.0,
        "resolution": "1920x1080",
        "stream_url": "/api/cameras/cam-2/stream",
        "snapshot_url": "/api/cameras/cam-2/snapshot",
        "codec": "H.264",
        "recording": True,
        "last_error": None,
        "ai_detection": ["Vaping", "Unauthorized Use of Smartphone"],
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
    "cctv_1": True,
    "cctv_2": True,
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


def fetch_cameras_list() -> list:
    """Fetch live Tapo C310 camera statuses from FastAPI backend with local fallback."""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/cameras", timeout=1.5)
            if res.status_code == 200:
                cams = res.json().get("cameras", [])
                if cams:
                    return cams
        except requests.exceptions.RequestException:
            pass
    return SAMPLE_CAMERAS


@api_bp.route("/cameras", methods=["GET"])
def get_cameras():
    """Retrieve Always-On CCTV cameras alongside current detection status."""
    state = fetch_classroom_state()
    cameras = fetch_cameras_list()
    return jsonify({
        "total": len(cameras),
        "always_on": True,
        "detection_active": bool(state.get("cctv_detection_active", False)),
        "detection_target": state.get("cctv_detection_target", "both"),
        "cameras": cameras,
    })


@api_bp.route("/cameras/<camera_id>", methods=["GET"])
def get_camera(camera_id):
    """Retrieve details for a single CCTV camera."""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/cameras/{camera_id}", timeout=1.5)
            if res.status_code == 200:
                return jsonify(res.json())
            if res.status_code == 404:
                return jsonify({"error": "Camera not found", "id": camera_id}), 404
        except requests.exceptions.RequestException:
            pass

    camera = next((c for c in SAMPLE_CAMERAS if c["id"] == camera_id), None)
    if not camera:
        return jsonify({"error": "Camera not found", "id": camera_id}), 404
    return jsonify(camera)


@api_bp.route("/cameras/<camera_id>/config", methods=["PUT", "POST"])
def update_camera_config_proxy(camera_id):
    """Update Tapo C310 connection configuration on the FastAPI backend."""
    data = request.get_json(silent=True) or {}
    try:
        res = requests.put(
            f"{_backend_url()}/api/v1/cameras/{camera_id}/config",
            json=data,
            timeout=5.0,
        )
        return jsonify(res.json()), res.status_code
    except requests.exceptions.RequestException as exc:
        return jsonify({"error": "Unable to reach backend camera service.", "details": str(exc)}), 503


@api_bp.route("/cameras/<camera_id>/reconnect", methods=["POST"])
def reconnect_camera_proxy(camera_id):
    """Reconnect a Tapo C310 RTSP stream via backend."""
    try:
        res = requests.post(f"{_backend_url()}/api/v1/cameras/{camera_id}/reconnect", timeout=5.0)
        return jsonify(res.json()), res.status_code
    except requests.exceptions.RequestException as exc:
        return jsonify({"error": "Backend unreachable", "details": str(exc)}), 503


@api_bp.route("/cameras/<camera_id>/disconnect", methods=["POST"])
def disconnect_camera_proxy(camera_id):
    """Disconnect a Tapo C310 RTSP stream via backend."""
    try:
        res = requests.post(f"{_backend_url()}/api/v1/cameras/{camera_id}/disconnect", timeout=5.0)
        return jsonify(res.json()), res.status_code
    except requests.exceptions.RequestException as exc:
        return jsonify({"error": "Backend unreachable", "details": str(exc)}), 503


@api_bp.route("/cameras/test-connection", methods=["POST"])
def test_camera_connection_proxy():
    """Test Tapo C310 RTSP connection and capture a verification frame."""
    data = request.get_json(silent=True) or {}
    try:
        res = requests.post(
            f"{_backend_url()}/api/v1/cameras/test-connection",
            json=data,
            timeout=12.0,
        )
        return jsonify(res.json()), res.status_code
    except requests.exceptions.RequestException as exc:
        return jsonify({"success": False, "message": f"Backend unreachable: {exc}"}), 503


@api_bp.route("/cameras/discover", methods=["POST"])
def discover_cameras_proxy():
    """Scan local subnet on port 554 to locate Tapo C310 cameras."""
    data = request.get_json(silent=True) or {}
    try:
        res = requests.post(
            f"{_backend_url()}/api/v1/cameras/discover",
            json=data,
            timeout=15.0,
        )
        return jsonify(res.json()), res.status_code
    except requests.exceptions.RequestException as exc:
        return jsonify({"error": "Backend unreachable", "details": str(exc)}), 503


@api_bp.route("/cameras/<camera_id>/stream", methods=["GET"])
def stream_camera_proxy(camera_id):
    """Proxy live MJPEG stream from FastAPI backend to the browser."""
    try:
        upstream = requests.get(
            f"{_backend_url()}/api/v1/cameras/{camera_id}/stream",
            stream=True,
            timeout=(3.0, 15.0),
        )
        if upstream.status_code != 200:
            status_code = upstream.status_code
            try:
                err_body = upstream.json()
            except Exception:
                err_body = {"error": "Stream unavailable"}
            upstream.close()
            return jsonify(err_body), status_code

        def generate():
            try:
                for chunk in upstream.iter_content(chunk_size=16384):
                    if chunk:
                        yield chunk
            finally:
                upstream.close()

        return Response(
            stream_with_context(generate()),
            content_type=upstream.headers.get(
                "Content-Type", "multipart/x-mixed-replace; boundary=frame"
            ),
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                "Pragma": "no-cache",
            },
        )
    except requests.exceptions.RequestException as exc:
        return jsonify({"error": "Stream backend unreachable", "details": str(exc)}), 503


@api_bp.route("/cameras/<camera_id>/snapshot", methods=["GET"])
def snapshot_camera_proxy(camera_id):
    """Proxy latest JPEG frame snapshot from FastAPI backend."""
    try:
        res = requests.get(
            f"{_backend_url()}/api/v1/cameras/{camera_id}/snapshot",
            timeout=3.0,
        )
        if res.status_code != 200:
            return jsonify({"error": "Snapshot unavailable"}), res.status_code
        return Response(
            res.content,
            content_type="image/jpeg",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
        )
    except requests.exceptions.RequestException as exc:
        return jsonify({"error": "Backend unreachable", "details": str(exc)}), 503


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
    "smartphone": "phone_use",
    "unauthorized_phone_use": "phone_use",
    "unautorize_phone_use": "phone_use",
    "both": "both",
}


def _detection_payload(state: dict) -> dict:
    target = state.get("cctv_detection_target", "both")
    mode = "smartphone" if target == "phone_use" else target
    return {
        "success": True,
        "active": bool(state.get("cctv_detection_active", False)),
        "mode": mode,
        "cctv_1_power": bool(state.get("cctv_1", True)),
        "cctv_2_power": bool(state.get("cctv_2", True)),
        "classroom_state": state,
    }


@api_bp.route("/devices/cctv/detection", methods=["GET", "POST"])
def toggle_cctv_detection():
    """Get or update CCTV Detection state and target ('vaping', 'phone_use'/'smartphone', 'both')."""
    if request.method == "GET":
        state = fetch_classroom_state()
        return jsonify(_detection_payload(state))

    payload = request.get_json(silent=True) or {}
    active_val = payload.get("active")
    target_val = payload.get("target") if payload.get("target") is not None else payload.get("mode")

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
                return jsonify(_detection_payload(LOCAL_CLASSROOM_STATE))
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
        if bool(active_val):
            LOCAL_CLASSROOM_STATE["cctv_1"] = True
            LOCAL_CLASSROOM_STATE["cctv_2"] = True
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
    return jsonify(_detection_payload(LOCAL_CLASSROOM_STATE))


@api_bp.route("/devices/cctv/power", methods=["POST"])
def cctv_power_proxy():
    """Power toggle for CCTV 1, CCTV 2, or both."""
    data = request.get_json(silent=True) or {}
    cam_id = str(data.get("camera_id", "ALL")).upper()
    power = bool(data.get("power", True))

    if cam_id in ("CAM-1", "ALL"):
        LOCAL_CLASSROOM_STATE["cctv_1"] = power
    if cam_id in ("CAM-2", "ALL"):
        LOCAL_CLASSROOM_STATE["cctv_2"] = power
    if not LOCAL_CLASSROOM_STATE["cctv_1"] and not LOCAL_CLASSROOM_STATE["cctv_2"]:
        LOCAL_CLASSROOM_STATE["cctv_detection_active"] = False

    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/devices/cctv/power", json=data, timeout=1.5)
            if res.status_code == 200:
                return jsonify(res.json())
        except requests.exceptions.RequestException:
            pass

    return jsonify({
        "success": True,
        "cctv_1": LOCAL_CLASSROOM_STATE["cctv_1"],
        "cctv_2": LOCAL_CLASSROOM_STATE["cctv_2"],
        "cctv_detection_active": LOCAL_CLASSROOM_STATE["cctv_detection_active"],
        "classroom_state": LOCAL_CLASSROOM_STATE,
    })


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


# =============================================================
# AI DETECTION INCIDENTS & APPROVAL SYSTEM PROXIES & LOCAL STORE
# =============================================================

def generate_local_svg_snapshot(violation_type: str, camera_name: str, confidence: float) -> str:
    """Generates an embedded SVG screenshot for local preview."""
    is_vape = "vape" in violation_type.lower() or "vaping" in violation_type.lower()
    tag_text = f"VAPING DETECTED ({confidence:.1f}%)" if is_vape else f"UNAUTHORIZED PHONE USE ({confidence:.1f}%)"
    box_color = "#ef4444" if is_vape else "#f59e0b"
    now_str = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d %H:%M:%S")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360" width="100%" height="100%">
        <defs>
            <linearGradient id="cctvGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stop-color="#0f172a"/>
                <stop offset="100%" stop-color="#020617"/>
            </linearGradient>
            <pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
                <path d="M 20 0 L 0 0 0 20" fill="none" stroke="#1e293b" stroke-width="0.5"/>
            </pattern>
        </defs>
        <rect width="640" height="360" fill="url(#cctvGrad)"/>
        <rect width="640" height="360" fill="url(#grid)" opacity="0.4"/>
        <rect x="0" y="0" width="640" height="40" fill="rgba(0,0,0,0.6)"/>
        <circle cx="25" cy="20" r="6" fill="#ef4444"/>
        <text x="40" y="24" fill="#ef4444" font-family="monospace" font-size="12" font-weight="bold">● REC LIVE</text>
        <text x="140" y="24" fill="#94a3b8" font-family="monospace" font-size="12">{camera_name}</text>
        <text x="470" y="24" fill="#f8fafc" font-family="monospace" font-size="12">{now_str}</text>
        <rect x="80" y="180" width="480" height="130" rx="8" fill="#1e293b" opacity="0.6" stroke="#334155" stroke-width="2"/>
        <line x1="80" y1="240" x2="560" y2="240" stroke="#334155" stroke-width="2"/>
        <text x="95" y="205" fill="#64748b" font-family="sans-serif" font-size="11">Desk Row A</text>
        <text x="255" y="205" fill="#64748b" font-family="sans-serif" font-size="11">Desk Row B</text>
        <text x="415" y="205" fill="#64748b" font-family="sans-serif" font-size="11">Desk Row C</text>
        <circle cx="320" cy="140" r="26" fill="#475569"/>
        <path d="M 275 220 Q 320 170 365 220 Z" fill="#334155"/>
        <rect x="250" y="105" width="140" height="125" fill="none" stroke="{box_color}" stroke-width="2.5" stroke-dasharray="4,2"/>
        <path d="M 250 120 L 250 105 L 265 105" fill="none" stroke="{box_color}" stroke-width="3.5"/>
        <path d="M 390 120 L 390 105 L 375 105" fill="none" stroke="{box_color}" stroke-width="3.5"/>
        <path d="M 250 215 L 250 230 L 265 230" fill="none" stroke="{box_color}" stroke-width="3.5"/>
        <path d="M 390 215 L 390 230 L 375 230" fill="none" stroke="{box_color}" stroke-width="3.5"/>
        <rect x="250" y="82" width="220" height="23" rx="4" fill="{box_color}"/>
        <text x="256" y="98" fill="#ffffff" font-family="sans-serif" font-weight="bold" font-size="10.5">{tag_text}</text>
        <rect x="0" y="325" width="640" height="35" fill="rgba(0,0,0,0.6)"/>
        <text x="20" y="347" fill="#64748b" font-family="monospace" font-size="10">AI VISION ENGINE v2.4 &bull; DEEP LEARNING MODEL &bull; CLASSROOM SURVEILLANCE</text>
    </svg>"""
    b64 = base64.b64encode(svg.strip().encode("utf-8")).decode("utf-8")
    return f"data:image/svg+xml;base64,{b64}"


def _init_local_incidents():
    now = datetime.now(LOCAL_TZ)
    return {
        "INC-20261124-001": {
            "id": "INC-20261124-001",
            "camera_id": "cam-1",
            "camera_name": "Classroom CCTV 1 (Front Board & Podium)",
            "violation_type": "Vaping",
            "confidence": 95.4,
            "screenshot_url": generate_local_svg_snapshot(
                "Vaping", "Classroom CCTV 1 (Front Board & Podium)", 95.4
            ),
            "status": "PENDING",
            "detected_at": now.isoformat(),
            "notes": "Vapor plume detected near Student Desk Row B.",
        },
        "INC-20261124-002": {
            "id": "INC-20261124-002",
            "camera_id": "cam-2",
            "camera_name": "Classroom CCTV 2 (Rear Desks Wide-Angle)",
            "violation_type": "Unauthorized Use of Smartphone",
            "confidence": 93.1,
            "screenshot_url": generate_local_svg_snapshot(
                "Unauthorized Use of Smartphone", "Classroom CCTV 2 (Rear Desks Wide-Angle)", 93.1
            ),
            "status": "APPROVED",
            "detected_at": (now - timedelta(hours=6)).isoformat(),
            "reviewed_at": now.isoformat(),
            "expires_at": (now + timedelta(days=3)).isoformat(),
            "reviewer": "Security Admin",
            "notes": "Mobile phone use during lecture. Approved for disciplinary review.",
        },
    }


LOCAL_INCIDENTS = _init_local_incidents()


def purge_local_expired_incidents():
    """Removes approved records older than 3 days."""
    now = datetime.now(LOCAL_TZ)
    expired_keys = []
    for k, v in LOCAL_INCIDENTS.items():
        if v.get("status") == "APPROVED" and v.get("expires_at"):
            try:
                exp_dt = datetime.fromisoformat(v["expires_at"])
                if exp_dt <= now:
                    expired_keys.append(k)
            except Exception:
                pass
    for k in expired_keys:
        LOCAL_INCIDENTS.pop(k, None)


@api_bp.route("/incidents", methods=["GET"])
def get_incidents():
    """Get list of detection incidents, filtered by status."""
    purge_local_expired_incidents()
    status_filter = request.args.get("status")
    if not current_app.config.get("TESTING"):
        try:
            url = f"{_backend_url()}/api/v1/incidents"
            if status_filter:
                url += f"?status={status_filter}"
            res = requests.get(url, timeout=1.5)
            if res.status_code == 200:
                return jsonify(res.json())
        except Exception:
            pass

    incidents = list(LOCAL_INCIDENTS.values())
    if status_filter and status_filter.upper() != "ALL":
        incidents = [i for i in incidents if i.get("status") == status_filter.upper()]
    incidents.sort(key=lambda x: x.get("detected_at", ""), reverse=True)
    return jsonify(incidents)


@api_bp.route("/incidents/stats", methods=["GET"])
def get_incident_stats():
    """Get count summary of incidents."""
    purge_local_expired_incidents()
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/incidents/stats", timeout=1.5)
            if res.status_code == 200:
                return jsonify(res.json())
        except Exception:
            pass

    pending = sum(1 for i in LOCAL_INCIDENTS.values() if i.get("status") == "PENDING")
    approved = sum(1 for i in LOCAL_INCIDENTS.values() if i.get("status") == "APPROVED")
    return jsonify({
        "total": len(LOCAL_INCIDENTS),
        "pending": pending,
        "approved": approved,
        "retention_days": 3,
    })


@api_bp.route("/incidents/<incident_id>", methods=["GET"])
def get_incident_by_id(incident_id):
    """Retrieve details for a single incident."""
    purge_local_expired_incidents()
    if not current_app.config.get("TESTING"):
        try:
            res = requests.get(f"{_backend_url()}/api/v1/incidents/{incident_id}", timeout=1.5)
            if res.status_code == 200:
                return jsonify(res.json())
        except Exception:
            pass

    inc = LOCAL_INCIDENTS.get(incident_id)
    if not inc:
        return jsonify({"error": "Incident not found or deleted", "id": incident_id}), 404
    return jsonify(inc)


@api_bp.route("/incidents/create", methods=["POST"])
def create_incident_endpoint():
    """Create a new AI detection incident."""
    data = request.get_json() or {}
    camera_id = data.get("camera_id", "cam-1")
    camera_name = data.get("camera_name")
    if not camera_name:
        cam_match = next((c for c in SAMPLE_CAMERAS if c["id"] == camera_id), None)
        camera_name = cam_match["name"] if cam_match else "Classroom CCTV 1 (Front Board & Podium)"

    violation_type = data.get("violation_type", "Vaping")
    confidence = float(data.get("confidence", 94.5))
    screenshot = data.get("screenshot_url") or generate_local_svg_snapshot(violation_type, camera_name, confidence)

    payload = {
        "camera_id": camera_id,
        "camera_name": camera_name,
        "violation_type": violation_type,
        "confidence": confidence,
        "screenshot_url": screenshot,
        "notes": data.get("notes", "Detected by CCTV AI Vision Engine"),
    }

    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/incidents", json=payload, timeout=2.0)
            if res.status_code == 201:
                created = res.json()
                LOCAL_INCIDENTS[created["id"]] = created
                return jsonify(created), 201
        except Exception:
            pass

    now = datetime.now(LOCAL_TZ)
    unique_suffix = uuid.uuid4().hex[:6].upper()
    incident_id = f"INC-{now.strftime('%Y%m%d')}-{unique_suffix}"
    local_inc = {
        "id": incident_id,
        "camera_id": camera_id,
        "camera_name": camera_name,
        "violation_type": violation_type,
        "confidence": confidence,
        "screenshot_url": screenshot,
        "status": "PENDING",
        "detected_at": now.isoformat(),
        "notes": payload["notes"],
    }
    LOCAL_INCIDENTS[incident_id] = local_inc
    return jsonify(local_inc), 201


@api_bp.route("/incidents/<incident_id>/approve", methods=["POST"])
def approve_incident_endpoint(incident_id):
    """Approve incident: saves record with 3-day retention policy."""
    data = request.get_json() or {}
    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/incidents/{incident_id}/approve", json=data, timeout=2.0)
            if res.status_code == 200:
                approved = res.json()
                LOCAL_INCIDENTS[incident_id] = approved
                return jsonify(approved)
        except Exception:
            pass

    inc = LOCAL_INCIDENTS.get(incident_id)
    if not inc:
        return jsonify({"error": "Incident not found or deleted"}), 404

    now = datetime.now(LOCAL_TZ)
    inc["status"] = "APPROVED"
    inc["reviewed_at"] = now.isoformat()
    inc["expires_at"] = (now + timedelta(days=3)).isoformat()
    inc["reviewer"] = data.get("reviewer", "Classroom Administrator")
    if "notes" in data:
        inc["notes"] = data["notes"]

    return jsonify(inc)


@api_bp.route("/incidents/<incident_id>/decline", methods=["POST"])
def decline_incident_endpoint(incident_id):
    """Decline incident: deletes screenshot and record immediately!"""
    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/incidents/{incident_id}/decline", timeout=2.0)
            if res.status_code == 200:
                LOCAL_INCIDENTS.pop(incident_id, None)
                return jsonify(res.json())
        except Exception:
            pass

    inc = LOCAL_INCIDENTS.pop(incident_id, None)
    if not inc:
        return jsonify({"error": "Incident not found or already deleted"}), 404

    return jsonify({
        "success": True,
        "message": f"Incident {incident_id} declined and permanently deleted immediately.",
        "id": incident_id,
    })


@api_bp.route("/incidents/<incident_id>", methods=["DELETE"])
def delete_incident_endpoint(incident_id):
    """Delete incident manually."""
    LOCAL_INCIDENTS.pop(incident_id, None)
    if not current_app.config.get("TESTING"):
        try:
            requests.delete(f"{_backend_url()}/api/v1/incidents/{incident_id}", timeout=1.5)
        except Exception:
            pass
    return jsonify({"success": True, "id": incident_id})


@api_bp.route("/incidents/cleanup", methods=["POST"])
def cleanup_incidents_endpoint():
    """Purge expired approved records older than 3 days."""
    purge_local_expired_incidents()
    if not current_app.config.get("TESTING"):
        try:
            res = requests.post(f"{_backend_url()}/api/v1/incidents/cleanup", timeout=1.5)
            if res.status_code == 200:
                return jsonify(res.json())
        except Exception:
            pass
    return jsonify({"success": True, "message": "Expired records purged locally"})
