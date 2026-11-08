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
