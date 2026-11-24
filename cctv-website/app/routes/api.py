from datetime import datetime, timezone, timedelta
import uuid
import base64
import requests
from flask import Blueprint, jsonify, current_app, request

api_bp = Blueprint("api", __name__)

LOCAL_TZ = timezone(timedelta(hours=8))

SAMPLE_CAMERAS = [
    {
        "id": "cam-1",
        "name": "Classroom CCTV 1 (Front Board & Podium)",
        "location": "Room 301 - Front Area",
        "status": "online",
        "fps": 30,
        "resolution": "1920x1080",
        "stream_url": "/static/img/placeholder_feed.svg",
        "codec": "H.264",
        "recording": True,
        "ai_detection": ["Vaping", "Unauthorized Use of Smartphone"],
    },
    {
        "id": "cam-2",
        "name": "Classroom CCTV 2 (Rear Desks Wide-Angle)",
        "location": "Room 301 - Rear Area",
        "status": "online",
        "fps": 30,
        "resolution": "1920x1080",
        "stream_url": "/static/img/placeholder_feed.svg",
        "codec": "H.264",
        "recording": True,
        "ai_detection": ["Vaping", "Unauthorized Use of Smartphone"],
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
    "cctv_1": True,
    "cctv_2": True,
    "cctv_ai_mode": "both",
    "cctv_ai_active": True,
    "control_mode": "manual",
}


def sync_local_state():
    """Syncs LOCAL_CLASSROOM_STATE columns with LOCAL_DEVICES and SAMPLE_CAMERAS."""
    dev_map = {d["id"]: d for d in LOCAL_DEVICES}
    LOCAL_CLASSROOM_STATE["light_1"] = dev_map["light-1"]["is_active"]
    LOCAL_CLASSROOM_STATE["light_2"] = dev_map["light-2"]["is_active"]
    LOCAL_CLASSROOM_STATE["fan_1"] = dev_map["fan-1"]["is_active"]
    LOCAL_CLASSROOM_STATE["fan_2"] = dev_map["fan-2"]["is_active"]
    LOCAL_CLASSROOM_STATE["fan_3"] = dev_map["fan-3"]["is_active"]

    # Sync CCTV camera power states
    for cam in SAMPLE_CAMERAS:
        if cam["id"] == "cam-1":
            cam["status"] = "online" if LOCAL_CLASSROOM_STATE.get("cctv_1", True) else "standby"
            cam["recording"] = LOCAL_CLASSROOM_STATE.get("cctv_1", True)
        elif cam["id"] == "cam-2":
            cam["status"] = "online" if LOCAL_CLASSROOM_STATE.get("cctv_2", True) else "standby"
            cam["recording"] = LOCAL_CLASSROOM_STATE.get("cctv_2", True)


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


# -------------------------------------------------------------
# Schedule & ESP32 Integration Endpoints
# -------------------------------------------------------------

LOCAL_SCHEDULE = {
    "id": 1,
    "name": "Evening Auto-Shutoff (7:00 PM)",
    "target_devices": "ALL (2 Lights, 3 Fans, 2 CCTV Cameras)",
    "action": "OFF",
    "trigger_time": "19:00:00",
    "days_of_week": "ALL",
    "enabled": True,
}


@api_bp.route("/devices/schedule", methods=["GET", "POST", "PATCH"])
def schedule_endpoint():
    """Retrieve or update auto-shutoff schedule."""
    from flask import request
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    if request.method in ["POST", "PATCH"]:
        data = request.get_json() or {}
        if "enabled" in data:
            LOCAL_SCHEDULE["enabled"] = bool(data["enabled"])
        if "trigger_time" in data:
            LOCAL_SCHEDULE["trigger_time"] = data["trigger_time"]
        try:
            res = requests.patch(f"{backend_url}/api/v1/devices/schedule", json=data, timeout=1.5)
            if res.status_code == 200:
                return jsonify(res.json())
        except Exception:
            pass
        return jsonify(LOCAL_SCHEDULE)

    try:
        res = requests.get(f"{backend_url}/api/v1/devices/schedule", timeout=1.5)
        if res.status_code == 200:
            return jsonify(res.json())
    except Exception:
        pass
    return jsonify(LOCAL_SCHEDULE)


@api_bp.route("/devices/schedule/trigger-test", methods=["POST"])
def trigger_test_schedule():
    """Manually test triggering the 7:00 PM auto-shutoff routine (Shuts off 2 Lights, 3 Fans, and 2 CCTVs)."""
    # Switch off local devices
    for dev in LOCAL_DEVICES:
        dev["is_active"] = False
        dev["status"] = "OFF"
        dev["power_level"] = 0
    # Power OFF CCTV Cameras and stop AI detection
    LOCAL_CLASSROOM_STATE["cctv_1"] = False
    LOCAL_CLASSROOM_STATE["cctv_2"] = False
    LOCAL_CLASSROOM_STATE["cctv_ai_active"] = False
    sync_local_state()

    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        res = requests.post(f"{backend_url}/api/v1/devices/schedule/trigger-test", timeout=1.5)
        if res.status_code == 200:
            return jsonify(res.json())
    except Exception:
        pass

    return jsonify({
        "success": True,
        "message": "All devices and CCTV cameras powered OFF (7:00 PM Auto-Shutoff test triggered)",
        "classroom_state": LOCAL_CLASSROOM_STATE,
        "devices": LOCAL_DEVICES,
    })


@api_bp.route("/devices/cctv/detection", methods=["GET", "POST"])
def cctv_detection_proxy():
    """Get or update CCTV detection mode (vaping, smartphone, both) and start/end state."""
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    if request.method == "POST":
        data = request.get_json() or {}
        mode = data.get("mode")
        active = data.get("active")
        if mode:
            LOCAL_CLASSROOM_STATE["cctv_ai_mode"] = mode.lower()
        if active is not None:
            LOCAL_CLASSROOM_STATE["cctv_ai_active"] = bool(active)
            if bool(active):
                LOCAL_CLASSROOM_STATE["cctv_1"] = True
                LOCAL_CLASSROOM_STATE["cctv_2"] = True
        sync_local_state()

        try:
            res = requests.post(f"{backend_url}/api/v1/devices/cctv/detection", json=data, timeout=1.5)
            if res.status_code == 200:
                return jsonify(res.json())
        except Exception:
            pass

        return jsonify({
            "success": True,
            "active": LOCAL_CLASSROOM_STATE["cctv_ai_active"],
            "mode": LOCAL_CLASSROOM_STATE["cctv_ai_mode"],
            "cctv_1_power": LOCAL_CLASSROOM_STATE["cctv_1"],
            "cctv_2_power": LOCAL_CLASSROOM_STATE["cctv_2"],
            "classroom_state": LOCAL_CLASSROOM_STATE,
        })

    try:
        res = requests.get(f"{backend_url}/api/v1/devices/cctv/detection", timeout=1.5)
        if res.status_code == 200:
            return jsonify(res.json())
    except Exception:
        pass

    return jsonify({
        "active": LOCAL_CLASSROOM_STATE.get("cctv_ai_active", True),
        "mode": LOCAL_CLASSROOM_STATE.get("cctv_ai_mode", "both"),
        "cctv_1_power": LOCAL_CLASSROOM_STATE.get("cctv_1", True),
        "cctv_2_power": LOCAL_CLASSROOM_STATE.get("cctv_2", True),
    })


@api_bp.route("/devices/cctv/power", methods=["POST"])
def cctv_power_proxy():
    """Power toggle for CCTV 1, CCTV 2, or both."""
    data = request.get_json() or {}
    cam_id = data.get("camera_id", "ALL").upper()
    power = bool(data.get("power", True))

    if cam_id in ["CAM-1", "ALL"]:
        LOCAL_CLASSROOM_STATE["cctv_1"] = power
    if cam_id in ["CAM-2", "ALL"]:
        LOCAL_CLASSROOM_STATE["cctv_2"] = power
    if not LOCAL_CLASSROOM_STATE["cctv_1"] and not LOCAL_CLASSROOM_STATE["cctv_2"]:
        LOCAL_CLASSROOM_STATE["cctv_ai_active"] = False

    sync_local_state()

    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        res = requests.post(f"{backend_url}/api/v1/devices/cctv/power", json=data, timeout=1.5)
        if res.status_code == 200:
            return jsonify(res.json())
    except Exception:
        pass

    return jsonify({
        "success": True,
        "cctv_1": LOCAL_CLASSROOM_STATE["cctv_1"],
        "cctv_2": LOCAL_CLASSROOM_STATE["cctv_2"],
        "cctv_ai_active": LOCAL_CLASSROOM_STATE["cctv_ai_active"],
        "classroom_state": LOCAL_CLASSROOM_STATE,
    })


@api_bp.route("/devices/esp32/status", methods=["GET"])
def get_esp32_status_proxy():
    """Proxy status endpoint for ESP32."""
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        res = requests.get(f"{backend_url}/api/v1/devices/esp32/status", timeout=1.5)
        if res.status_code == 200:
            return jsonify(res.json())
    except Exception:
        pass

    pins = {
        "18": 1 if LOCAL_CLASSROOM_STATE["light_1"] else 0,
        "19": 1 if LOCAL_CLASSROOM_STATE["light_2"] else 0,
        "21": 1 if LOCAL_CLASSROOM_STATE["fan_1"] else 0,
        "22": 1 if LOCAL_CLASSROOM_STATE["fan_2"] else 0,
        "23": 1 if LOCAL_CLASSROOM_STATE["fan_3"] else 0,
    }
    return jsonify({
        "status": "ok",
        "server_time": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "auto_shutoff_time": LOCAL_SCHEDULE["trigger_time"],
        "auto_shutoff_enabled": LOCAL_SCHEDULE["enabled"],
        "devices": LOCAL_CLASSROOM_STATE,
        "pins": pins,
        "active_low_pins": {k: 0 if v == 1 else 1 for k, v in pins.items()},
    })


@api_bp.route("/devices/esp32/heartbeat", methods=["GET", "POST"])
def esp32_heartbeat_proxy():
    """Proxy heartbeat endpoint for ESP32."""
    from flask import request
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    if request.method == "POST":
        data = request.get_json() or {}
        try:
            res = requests.post(f"{backend_url}/api/v1/devices/esp32/heartbeat", json=data, timeout=1.5)
            if res.status_code == 200:
                return jsonify(res.json())
        except Exception:
            pass
        return jsonify({"status": "ok", "message": "Heartbeat received locally"})

    try:
        res = requests.get(f"{backend_url}/api/v1/devices/esp32/heartbeat", timeout=1.5)
        if res.status_code == 200:
            return jsonify(res.json())
    except Exception:
        pass
    return jsonify({"online": False, "note": "Backend connection required for live telemetry"})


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
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    status_filter = request.args.get("status")
    try:
        url = f"{backend_url}/api/v1/incidents"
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
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        res = requests.get(f"{backend_url}/api/v1/incidents/stats", timeout=1.5)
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
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        res = requests.get(f"{backend_url}/api/v1/incidents/{incident_id}", timeout=1.5)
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

    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        res = requests.post(f"{backend_url}/api/v1/incidents", json=payload, timeout=2.0)
        if res.status_code == 201:
            created = res.json()
            LOCAL_INCIDENTS[created["id"]] = created
            return jsonify(created), 201
    except Exception:
        pass

    # Fallback local creation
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
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        res = requests.post(f"{backend_url}/api/v1/incidents/{incident_id}/approve", json=data, timeout=2.0)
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
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        res = requests.post(f"{backend_url}/api/v1/incidents/{incident_id}/decline", timeout=2.0)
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
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        requests.delete(f"{backend_url}/api/v1/incidents/{incident_id}", timeout=1.5)
    except Exception:
        pass
    return jsonify({"success": True, "id": incident_id})


@api_bp.route("/incidents/cleanup", methods=["POST"])
def cleanup_incidents_endpoint():
    """Purge expired approved records older than 3 days."""
    purge_local_expired_incidents()
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    try:
        res = requests.post(f"{backend_url}/api/v1/incidents/cleanup", timeout=1.5)
        if res.status_code == 200:
            return jsonify(res.json())
    except Exception:
        pass
    return jsonify({"success": True, "message": "Expired records purged locally"})


