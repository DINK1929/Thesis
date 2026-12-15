from urllib.parse import urlparse
from flask import Blueprint, render_template, current_app, request
from app.routes.api import (
    fetch_cameras_list,
    LOCAL_DEVICES,
    LOCAL_INCIDENTS,
    fetch_classroom_state,
    fetch_schedule,
    fetch_activity_logs,
    fetch_esp32_telemetry,
    fetch_tapo_status,
    fetch_tuya_status,
    purge_local_expired_incidents,
)

main_bp = Blueprint("main", __name__)


def _request_hostname() -> str:
    """Extract the hostname the browser used to reach the Flask UI (supports LAN IPs)."""
    parsed = urlparse(f"http://{request.host}")
    host = parsed.hostname or "localhost"
    return f"[{host}]" if ":" in host else host


def _resolve_public_url(configured_url: str, default_port: int) -> str:
    """Adapt localhost-configured service URLs to the active LAN host when accessed remotely."""
    parsed = urlparse(configured_url)
    if parsed.hostname in (None, "localhost", "127.0.0.1"):
        scheme = parsed.scheme or "http"
        port = parsed.port or default_port
        return f"{scheme}://{_request_hostname()}:{port}"
    return configured_url.rstrip("/")


@main_bp.route("/")
def index():
    """Main Smart Classroom & Always-On CCTV command dashboard."""
    purge_local_expired_incidents()
    public_backend_url = _resolve_public_url(
        current_app.config.get("PUBLIC_BACKEND_URL", "http://localhost:8000"),
        8000,
    )
    classroom_state = fetch_classroom_state()
    schedule = fetch_schedule()
    logs = fetch_activity_logs(limit=6)
    esp32 = fetch_esp32_telemetry()
    tapo = fetch_tapo_status()
    tuya = fetch_tuya_status()
    cameras_list = fetch_cameras_list()
    pending_incidents = sum(1 for i in LOCAL_INCIDENTS.values() if i.get("status") == "PENDING")

    return render_template(
        "index.html",
        cameras=cameras_list,
        total_cameras=len(cameras_list),
        devices=LOCAL_DEVICES,
        classroom_state=classroom_state,
        schedule=schedule,
        recent_logs=logs,
        esp32=esp32,
        tapo=tapo,
        tuya=tuya,
        pending_incidents=pending_incidents,
        backend_url=public_backend_url,
    )


@main_bp.route("/devices")
def devices():
    """Smart Classroom Control Center (Unified Lights, Unified E-Fans, CCTV Detection & Time Switch)."""
    purge_local_expired_incidents()
    public_backend_url = _resolve_public_url(
        current_app.config.get("PUBLIC_BACKEND_URL", "http://localhost:8000"),
        8000,
    )
    classroom_state = fetch_classroom_state()
    schedule = fetch_schedule()
    logs = fetch_activity_logs(limit=15)
    esp32 = fetch_esp32_telemetry()
    tapo = fetch_tapo_status()
    tuya = fetch_tuya_status()
    pending_incidents = sum(1 for i in LOCAL_INCIDENTS.values() if i.get("status") == "PENDING")

    return render_template(
        "devices.html",
        devices=LOCAL_DEVICES,
        cameras=fetch_cameras_list(),
        classroom_state=classroom_state,
        schedule=schedule,
        logs=logs,
        esp32=esp32,
        tapo=tapo,
        tuya=tuya,
        pending_incidents=pending_incidents,
        backend_url=public_backend_url,
    )


@main_bp.route("/incidents")
@main_bp.route("/devices/incidents")
def incidents():
    """Smart Classroom AI Detection Incidents & Approvals tab/route."""
    purge_local_expired_incidents()
    public_backend_url = _resolve_public_url(
        current_app.config.get("PUBLIC_BACKEND_URL", "http://localhost:8000"),
        8000,
    )
    incidents_list = list(LOCAL_INCIDENTS.values())
    incidents_list.sort(key=lambda x: x.get("detected_at", ""), reverse=True)
    pending_list = [i for i in incidents_list if i.get("status") == "PENDING"]
    approved_list = [i for i in incidents_list if i.get("status") == "APPROVED"]

    return render_template(
        "incidents.html",
        incidents=incidents_list,
        pending_incidents=pending_list,
        approved_incidents=approved_list,
        pending_count=len(pending_list),
        approved_count=len(approved_list),
        cameras=fetch_cameras_list(),
        devices=LOCAL_DEVICES,
        classroom_state=fetch_classroom_state(),
        backend_url=public_backend_url,
    )


@main_bp.route("/cameras")
def cameras():
    """Dedicated Always-On CCTV camera feeds & AI detection view."""
    purge_local_expired_incidents()
    public_backend_url = _resolve_public_url(
        current_app.config.get("PUBLIC_BACKEND_URL", "http://localhost:8000"),
        8000,
    )
    classroom_state = fetch_classroom_state()
    cameras_list = fetch_cameras_list()
    pending_incidents = sum(1 for i in LOCAL_INCIDENTS.values() if i.get("status") == "PENDING")
    return render_template(
        "cameras.html",
        cameras=cameras_list,
        classroom_state=classroom_state,
        pending_incidents=pending_incidents,
        backend_url=public_backend_url,
    )


@main_bp.route("/logs")
def logs():
    """Live activity, detection & auto-shutoff event logs."""
    activity_logs = fetch_activity_logs(limit=50)
    classroom_state = fetch_classroom_state()
    return render_template(
        "logs.html",
        logs=activity_logs,
        classroom_state=classroom_state,
    )


@main_bp.route("/settings")
def settings():
    """System, ESP32 & schedule configuration page."""
    backend_url = current_app.config.get("BACKEND_API_URL", "http://localhost:8000")
    public_backend_url = _resolve_public_url(
        current_app.config.get("PUBLIC_BACKEND_URL", "http://localhost:8000"),
        8000,
    )
    pgadmin_url = _resolve_public_url("http://localhost:5050", 5050)
    schedule = fetch_schedule()
    esp32 = fetch_esp32_telemetry()
    tapo = fetch_tapo_status()
    tuya = fetch_tuya_status()
    return render_template(
        "settings.html",
        backend_url=backend_url,
        public_backend_url=public_backend_url,
        pgadmin_url=pgadmin_url,
        schedule=schedule,
        esp32=esp32,
        tapo=tapo,
        tuya=tuya,
    )
