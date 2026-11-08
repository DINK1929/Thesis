from flask import Blueprint, render_template, current_app
from app.routes.api import SAMPLE_CAMERAS

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    """Main CCTV surveillance monitoring dashboard."""
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    total_cameras = len(SAMPLE_CAMERAS)
    online_cameras = sum(1 for c in SAMPLE_CAMERAS if c["status"] == "online")
    recording_cameras = sum(1 for c in SAMPLE_CAMERAS if c.get("recording"))

    return render_template(
        "index.html",
        cameras=SAMPLE_CAMERAS,
        total_cameras=total_cameras,
        online_cameras=online_cameras,
        recording_cameras=recording_cameras,
        backend_url=backend_url,
    )


@main_bp.route("/cameras")
def cameras():
    """Dedicated camera feeds page."""
    return render_template(
        "cameras.html",
        cameras=SAMPLE_CAMERAS,
    )


@main_bp.route("/logs")
def logs():
    """Activity & detection event logs."""
    sample_logs = [
        {"timestamp": "2026-11-08 18:30:12", "camera": "Main Entrance", "event": "Motion Detected", "type": "warning"},
        {"timestamp": "2026-11-08 18:25:44", "camera": "Lobby & Reception", "event": "Person Identified", "type": "info"},
        {"timestamp": "2026-11-08 18:12:05", "camera": "Parking Area", "event": "Vehicle Entered", "type": "info"},
        {"timestamp": "2026-11-08 17:58:30", "camera": "Backyard / Perimeter", "event": "Switched to Standby", "type": "neutral"},
    ]
    return render_template("logs.html", logs=sample_logs)


@main_bp.route("/settings")
def settings():
    """System & CCTV configuration page."""
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    return render_template(
        "settings.html",
        backend_url=backend_url,
    )
