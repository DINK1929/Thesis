from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any
import asyncio
import uuid
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

# Local timezone (UTC+8 default for project)
LOCAL_TZ = timezone(timedelta(hours=8))

router = APIRouter(prefix="/incidents", tags=["AI Detection Incidents & Approvals"])

# -------------------------------------------------------------
# Data Models
# -------------------------------------------------------------

class IncidentCreate(BaseModel):
    camera_id: str = Field(..., description="Camera ID (e.g. 'cam-1' or 'cam-2')")
    camera_name: Optional[str] = Field(None, description="Human readable camera name")
    violation_type: str = Field(..., description="'Vaping' or 'Unauthorized Use of Smartphone'")
    confidence: float = Field(default=92.5, ge=0.0, le=100.0, description="Detection confidence score (0-100)")
    screenshot_url: Optional[str] = Field(None, description="Data URI or URL of the captured screenshot")
    notes: Optional[str] = Field(None, description="Additional incident notes")


class IncidentApprovalRequest(BaseModel):
    reviewer: Optional[str] = Field(default="Classroom Proctor / Security", description="Name of the reviewing officer")
    notes: Optional[str] = Field(None, description="Approval notes")


class IncidentResponse(BaseModel):
    id: str
    camera_id: str
    camera_name: str
    violation_type: str
    confidence: float
    screenshot_url: str
    status: str  # 'PENDING', 'APPROVED', 'DECLINED'
    detected_at: str
    reviewed_at: Optional[str] = None
    expires_at: Optional[str] = None  # Approved incidents expire in 3 days
    reviewer: Optional[str] = None
    notes: Optional[str] = None


class IncidentStatsResponse(BaseModel):
    total: int
    pending: int
    approved: int
    retention_days: int = 3


# -------------------------------------------------------------
# Helper: Generate SVG Snapshot with Bounding Box
# -------------------------------------------------------------

def generate_svg_snapshot(violation_type: str, camera_name: str, confidence: float) -> str:
    """Generates an embedded SVG screenshot representing CCTV AI detection with bounding box."""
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
        <!-- Background -->
        <rect width="640" height="360" fill="url(#cctvGrad)"/>
        <rect width="640" height="360" fill="url(#grid)" opacity="0.4"/>

        <!-- CCTV Overlay Header -->
        <rect x="0" y="0" width="640" height="40" fill="rgba(0,0,0,0.6)"/>
        <circle cx="25" cy="20" r="6" fill="#ef4444">
            <animate attributeName="opacity" values="1;0.2;1" dur="1.5s" repeatCount="indefinite"/>
        </circle>
        <text x="40" y="24" fill="#ef4444" font-family="monospace" font-size="12" font-weight="bold">● REC LIVE</text>
        <text x="140" y="24" fill="#94a3b8" font-family="monospace" font-size="12">{camera_name}</text>
        <text x="470" y="24" fill="#f8fafc" font-family="monospace" font-size="12">{now_str}</text>

        <!-- Simulated Classroom Scene Graphic -->
        <rect x="80" y="180" width="480" height="130" rx="8" fill="#1e293b" opacity="0.6" stroke="#334155" stroke-width="2"/>
        <line x1="80" y1="240" x2="560" y2="240" stroke="#334155" stroke-width="2"/>
        <line x1="240" y1="180" x2="240" y2="310" stroke="#334155" stroke-width="1"/>
        <line x1="400" y1="180" x2="400" y2="310" stroke="#334155" stroke-width="1"/>
        <text x="95" y="205" fill="#64748b" font-family="sans-serif" font-size="11">Desk Row A</text>
        <text x="255" y="205" fill="#64748b" font-family="sans-serif" font-size="11">Desk Row B</text>
        <text x="415" y="205" fill="#64748b" font-family="sans-serif" font-size="11">Desk Row C</text>

        <!-- Person Silhouette in Center Desk -->
        <circle cx="320" cy="140" r="26" fill="#475569"/>
        <path d="M 275 220 Q 320 170 365 220 Z" fill="#334155"/>

        <!-- Bounding Box around Detected Action -->
        <rect x="250" y="105" width="140" height="125" fill="none" stroke="{box_color}" stroke-width="2.5" stroke-dasharray="4,2"/>
        <!-- Corner Reticles -->
        <path d="M 250 120 L 250 105 L 265 105" fill="none" stroke="{box_color}" stroke-width="3.5"/>
        <path d="M 390 120 L 390 105 L 375 105" fill="none" stroke="{box_color}" stroke-width="3.5"/>
        <path d="M 250 215 L 250 230 L 265 230" fill="none" stroke="{box_color}" stroke-width="3.5"/>
        <path d="M 390 215 L 390 230 L 375 230" fill="none" stroke="{box_color}" stroke-width="3.5"/>

        <!-- Bounding Box Tag Banner -->
        <rect x="250" y="82" width="220" height="23" rx="4" fill="{box_color}"/>
        <text x="256" y="98" fill="#ffffff" font-family="sans-serif" font-weight="bold" font-size="10.5">{tag_text}</text>

        <!-- CCTV Watermark Footer -->
        <rect x="0" y="325" width="640" height="35" fill="rgba(0,0,0,0.6)"/>
        <text x="20" y="347" fill="#64748b" font-family="monospace" font-size="10">AI VISION ENGINE v2.4 &bull; DEEP LEARNING MODEL &bull; CLASSROOM SURVEILLANCE</text>
    </svg>"""
    import base64
    b64 = base64.b64encode(svg.strip().encode("utf-8")).decode("utf-8")
    return f"data:image/svg+xml;base64,{b64}"


# -------------------------------------------------------------
# In-Memory Default Store with Pre-seeded Demonstrations
# -------------------------------------------------------------

def _seed_initial_incidents() -> Dict[str, IncidentResponse]:
    now = datetime.now(LOCAL_TZ)
    now_iso = now.isoformat()
    three_days_later_iso = (now + timedelta(days=3)).isoformat()
    yesterday_iso = (now - timedelta(hours=5)).isoformat()

    return {
        "INC-20261124-001": IncidentResponse(
            id="INC-20261124-001",
            camera_id="cam-1",
            camera_name="Classroom CCTV 1 (Front Board & Podium)",
            violation_type="Vaping",
            confidence=95.4,
            screenshot_url=generate_svg_snapshot(
                "Vaping", "Classroom CCTV 1 (Front Board & Podium)", 95.4
            ),
            status="PENDING",
            detected_at=now_iso,
            notes="Vapor plume detected near Student Desk Row B.",
        ),
        "INC-20261124-002": IncidentResponse(
            id="INC-20261124-002",
            camera_id="cam-2",
            camera_name="Classroom CCTV 2 (Rear Desks Wide-Angle)",
            violation_type="Unauthorized Use of Smartphone",
            confidence=93.1,
            screenshot_url=generate_svg_snapshot(
                "Unauthorized Use of Smartphone", "Classroom CCTV 2 (Rear Desks Wide-Angle)", 93.1
            ),
            status="APPROVED",
            detected_at=yesterday_iso,
            reviewed_at=now_iso,
            expires_at=three_days_later_iso,
            reviewer="Security Admin",
            notes="Mobile phone use detected during classroom lecture. Approved for disciplinary review.",
        ),
    }


incidents_store: Dict[str, IncidentResponse] = _seed_initial_incidents()


def purge_expired_incidents():
    """Purges approved incidents that have passed their 3-day retention period."""
    now = datetime.now(LOCAL_TZ)
    expired_ids = []
    for inc_id, inc in incidents_store.items():
        if inc.status == "APPROVED" and inc.expires_at:
            try:
                exp_dt = datetime.fromisoformat(inc.expires_at)
                if exp_dt <= now:
                    expired_ids.append(inc_id)
            except Exception:
                pass
    for inc_id in expired_ids:
        del incidents_store[inc_id]


async def incident_retention_cleaner_loop():
    """Background task running every 60 seconds to auto-delete incidents older than 3 days."""
    while True:
        try:
            purge_expired_incidents()
        except Exception as e:
            print(f"Error during incident retention cleanup: {e}")
        await asyncio.sleep(60)


# -------------------------------------------------------------
# REST API Endpoints
# -------------------------------------------------------------

@router.get("", response_model=List[IncidentResponse], summary="List AI Detection Incidents")
async def list_incidents(status_filter: Optional[str] = Query(None, alias="status", description="Filter by status: PENDING, APPROVED, or all")):
    """
    Returns list of AI detection incidents.
    Automatically purges records older than 3 days.
    """
    purge_expired_incidents()
    incidents = list(incidents_store.values())
    if status_filter:
        sf = status_filter.upper()
        if sf != "ALL":
            incidents = [i for i in incidents if i.status == sf]
    # Sort newest first
    incidents.sort(key=lambda x: x.detected_at, reverse=True)
    return incidents


@router.get("/stats", response_model=IncidentStatsResponse, summary="Incident Summary Stats")
async def get_incident_stats():
    """Returns total, pending approval, and approved count."""
    purge_expired_incidents()
    pending = sum(1 for i in incidents_store.values() if i.status == "PENDING")
    approved = sum(1 for i in incidents_store.values() if i.status == "APPROVED")
    return IncidentStatsResponse(
        total=len(incidents_store),
        pending=pending,
        approved=approved,
        retention_days=3,
    )


@router.get("/{incident_id}", response_model=IncidentResponse, summary="Get Incident Details")
async def get_incident(incident_id: str):
    """Retrieves full incident details including screenshot and approval state."""
    purge_expired_incidents()
    inc = incidents_store.get(incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found or already deleted")
    return inc


@router.post("", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED, summary="Create Detection Incident")
async def create_incident(payload: IncidentCreate):
    """
    Invoked when CCTV AI detection detects Vaping or Unauthorized Smartphone Use.
    Generates a new PENDING incident with screenshot and dispatches it for user approval.
    """
    now = datetime.now(LOCAL_TZ)
    now_iso = now.isoformat()
    unique_suffix = uuid.uuid4().hex[:6].upper()
    incident_id = f"INC-{now.strftime('%Y%m%d')}-{unique_suffix}"

    camera_name = payload.camera_name or ("Classroom CCTV 1 (Front Board & Podium)" if payload.camera_id == "cam-1" else "Classroom CCTV 2 (Rear Desks Wide-Angle)")
    screenshot = payload.screenshot_url or generate_svg_snapshot(payload.violation_type, camera_name, payload.confidence)

    incident = IncidentResponse(
        id=incident_id,
        camera_id=payload.camera_id,
        camera_name=camera_name,
        violation_type=payload.violation_type,
        confidence=payload.confidence,
        screenshot_url=screenshot,
        status="PENDING",
        detected_at=now_iso,
        notes=payload.notes,
    )

    incidents_store[incident_id] = incident
    return incident


@router.post("/{incident_id}/approve", response_model=IncidentResponse, summary="Approve Violation (Save for 3 Days)")
async def approve_incident(incident_id: str, payload: Optional[IncidentApprovalRequest] = None):
    """
    Approves the violation incident.
    Marks status as APPROVED and sets a 3-day retention expiration.
    Allows the record to be exported as PDF.
    """
    inc = incidents_store.get(incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found or already deleted")

    now = datetime.now(LOCAL_TZ)
    inc.status = "APPROVED"
    inc.reviewed_at = now.isoformat()
    inc.expires_at = (now + timedelta(days=3)).isoformat()
    if payload:
        if payload.reviewer:
            inc.reviewer = payload.reviewer
        if payload.notes:
            inc.notes = payload.notes
    else:
        inc.reviewer = "Classroom Administrator"

    return inc


@router.post("/{incident_id}/decline", summary="Decline Violation (Delete Immediately)")
async def decline_incident(incident_id: str):
    """
    Declines the incident.
    Permanently deletes the screenshot and record immediately!
    """
    inc = incidents_store.pop(incident_id, None)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found or already deleted")

    return {
        "success": True,
        "message": f"Incident {incident_id} declined and permanently deleted immediately.",
        "id": incident_id,
    }


@router.delete("/{incident_id}", summary="Delete Incident")
async def delete_incident(incident_id: str):
    """Manually deletes an incident record."""
    inc = incidents_store.pop(incident_id, None)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found or already deleted")
    return {"success": True, "message": f"Incident {incident_id} deleted."}


@router.post("/cleanup", summary="Trigger 3-Day Expiration Cleanup")
async def trigger_cleanup():
    """Triggers manual cleanup of any approved incidents older than 3 days."""
    before_count = len(incidents_store)
    purge_expired_incidents()
    after_count = len(incidents_store)
    purged = before_count - after_count
    return {"success": True, "purged_count": purged, "remaining_count": after_count}
