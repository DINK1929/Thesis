from datetime import datetime, timezone
import requests
from flask import Blueprint, jsonify, current_app

api_bp = Blueprint("api", __name__)

SAMPLE_CAMERAS = [
    {
        "id": "cam-1",
        "name": "Main Entrance",
        "location": "Gate A - North",
        "status": "online",
        "fps": 30,
        "resolution": "1920x1080",
        "stream_url": "/static/img/placeholder_feed.svg",
        "codec": "H.264",
        "recording": True,
    },
    {
        "id": "cam-2",
        "name": "Parking Area",
        "location": "Lot B - West",
        "status": "online",
        "fps": 25,
        "resolution": "1920x1080",
        "stream_url": "/static/img/placeholder_feed.svg",
        "codec": "H.264",
        "recording": True,
    },
    {
        "id": "cam-3",
        "name": "Lobby & Reception",
        "location": "Building 1 - Ground Floor",
        "status": "online",
        "fps": 30,
        "resolution": "2560x1440",
        "stream_url": "/static/img/placeholder_feed.svg",
        "codec": "H.265",
        "recording": True,
    },
    {
        "id": "cam-4",
        "name": "Backyard / Perimeter",
        "location": "South Fence",
        "status": "standby",
        "fps": 15,
        "resolution": "1280x720",
        "stream_url": "/static/img/placeholder_feed.svg",
        "codec": "H.264",
        "recording": False,
    },
]


@api_bp.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint for Flask service."""
    return jsonify({
        "status": "ok",
        "service": "cctv-website",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "backend_url": current_app.config.get("BACKEND_API_URL"),
    })


@api_bp.route("/cameras", methods=["GET"])
def get_cameras():
    """Retrieve list of configured CCTV cameras."""
    return jsonify({
        "total": len(SAMPLE_CAMERAS),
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
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        response = requests.get(f"{backend_url}/health", timeout=2.0)
        return jsonify({
            "connected": response.status_code == 200,
            "backend_url": backend_url,
            "status_code": response.status_code,
            "response": response.json() if response.headers.get("content-type") == "application/json" else response.text,
        })
    except requests.exceptions.RequestException as e:
        return jsonify({
            "connected": False,
            "backend_url": backend_url,
            "error": str(e),
            "note": "FastAPI backend may not be running yet.",
        }), 503


# =============================================================
# SMART CLASSROOM DEVICES (2 Lights, 3 E-Fans)
# =============================================================

LOCAL_DEVICES = [
    {
        "id": "light-1",
        "name": "Light 1 (Front)",
        "device_type": "light",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": 18,
        "location": "Classroom - Front Board Area",
    },
    {
        "id": "light-2",
        "name": "Light 2 (Rear)",
        "device_type": "light",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": 19,
        "location": "Classroom - Rear Area",
    },
    {
        "id": "fan-1",
        "name": "E-Fan 1 (Left)",
        "device_type": "fan",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": 21,
        "location": "Classroom - Left Wall",
    },
    {
        "id": "fan-2",
        "name": "E-Fan 2 (Center)",
        "device_type": "fan",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": 22,
        "location": "Classroom - Center Ceiling",
    },
    {
        "id": "fan-3",
        "name": "E-Fan 3 (Right)",
        "device_type": "fan",
        "status": "OFF",
        "is_active": False,
        "power_level": 0,
        "pin_gpio": 23,
        "location": "Classroom - Right Wall",
    },
]

LOCAL_CLASSROOM_STATE = {
    "room_id": "classroom-1",
    "light_1": False,
    "light_2": False,
    "fan_1": False,
    "fan_2": False,
    "fan_3": False,
    "control_mode": "manual",
}


def sync_local_state():
    """Syncs LOCAL_CLASSROOM_STATE columns with LOCAL_DEVICES."""
    dev_map = {d["id"]: d for d in LOCAL_DEVICES}
    LOCAL_CLASSROOM_STATE["light_1"] = dev_map["light-1"]["is_active"]
    LOCAL_CLASSROOM_STATE["light_2"] = dev_map["light-2"]["is_active"]
    LOCAL_CLASSROOM_STATE["fan_1"] = dev_map["fan-1"]["is_active"]
    LOCAL_CLASSROOM_STATE["fan_2"] = dev_map["fan-2"]["is_active"]
    LOCAL_CLASSROOM_STATE["fan_3"] = dev_map["fan-3"]["is_active"]


@api_bp.route("/devices", methods=["GET"])
def get_devices():
    """Retrieve all smart devices (2 Lights, 3 E-Fans)."""
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        res = requests.get(f"{backend_url}/api/v1/devices", timeout=1.5)
        if res.status_code == 200:
            return jsonify({"source": "backend", "devices": res.json()})
    except Exception:
        pass
    return jsonify({"source": "local", "devices": LOCAL_DEVICES})


@api_bp.route("/devices/<device_id>", methods=["GET"])
def get_device(device_id):
    """Retrieve details for a single device."""
    dev = next((d for d in LOCAL_DEVICES if d["id"] == device_id), None)
    if not dev:
        return jsonify({"error": "Device not found", "id": device_id}), 404
    return jsonify(dev)


@api_bp.route("/devices/<device_id>/toggle", methods=["POST"])
def toggle_device(device_id):
    """Toggle a device ON or OFF."""
    dev = next((d for d in LOCAL_DEVICES if d["id"] == device_id), None)
    if not dev:
        return jsonify({"error": "Device not found", "id": device_id}), 404

    # Toggle state
    new_state = not dev["is_active"]
    dev["is_active"] = new_state
    dev["status"] = "ON" if new_state else "OFF"
    if dev["device_type"] == "fan":
        dev["power_level"] = 1 if new_state else 0
    else:
        dev["power_level"] = 1 if new_state else 0

    sync_local_state()

    # Try relaying to FastAPI backend
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        requests.patch(
            f"{backend_url}/api/v1/devices/{device_id}",
            json={"is_active": new_state},
            timeout=1.5,
        )
    except Exception:
        pass

    return jsonify({"success": True, "device": dev, "classroom_state": LOCAL_CLASSROOM_STATE})


@api_bp.route("/devices/<device_id>/speed", methods=["POST"])
def set_fan_speed(device_id):
    """Set fan speed (0=Off, 1=Low, 2=Med, 3=High)."""
    dev = next((d for d in LOCAL_DEVICES if d["id"] == device_id), None)
    if not dev:
        return jsonify({"error": "Device not found", "id": device_id}), 404

    from flask import request
    data = request.get_json() or {}
    speed = int(data.get("speed", 0))
    speed = max(0, min(3, speed))

    dev["power_level"] = speed
    dev["is_active"] = (speed > 0)
    dev["status"] = "ON" if speed > 0 else "OFF"

    sync_local_state()

    # Try relaying to FastAPI backend
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        requests.patch(
            f"{backend_url}/api/v1/devices/{device_id}",
            json={"power_level": speed},
            timeout=1.5,
        )
    except Exception:
        pass

    return jsonify({"success": True, "device": dev, "classroom_state": LOCAL_CLASSROOM_STATE})


@api_bp.route("/devices/classroom/state", methods=["GET", "POST"])
def classroom_state_endpoint():
    """Retrieve or update the column-based classroom device states matrix."""
    from flask import request
    if request.method == "POST":
        data = request.get_json() or {}
        for key in ["light_1", "light_2", "fan_1", "fan_2", "fan_3", "control_mode"]:
            if key in data:
                LOCAL_CLASSROOM_STATE[key] = data[key]
        # sync to local devices
        dev_map = {d["id"]: d for d in LOCAL_DEVICES}
        if "light_1" in data:
            dev_map["light-1"]["is_active"] = bool(data["light_1"])
            dev_map["light-1"]["status"] = "ON" if data["light_1"] else "OFF"
        if "light_2" in data:
            dev_map["light-2"]["is_active"] = bool(data["light_2"])
            dev_map["light-2"]["status"] = "ON" if data["light_2"] else "OFF"
        if "fan_1" in data:
            dev_map["fan-1"]["is_active"] = bool(data["fan_1"])
            dev_map["fan-1"]["status"] = "ON" if data["fan_1"] else "OFF"
            dev_map["fan-1"]["power_level"] = 1 if data["fan_1"] else 0
        if "fan_2" in data:
            dev_map["fan-2"]["is_active"] = bool(data["fan_2"])
            dev_map["fan-2"]["status"] = "ON" if data["fan_2"] else "OFF"
            dev_map["fan-2"]["power_level"] = 1 if data["fan_2"] else 0
        if "fan_3" in data:
            dev_map["fan-3"]["is_active"] = bool(data["fan_3"])
            dev_map["fan-3"]["status"] = "ON" if data["fan_3"] else "OFF"
            dev_map["fan-3"]["power_level"] = 1 if data["fan_3"] else 0

    return jsonify(LOCAL_CLASSROOM_STATE)
