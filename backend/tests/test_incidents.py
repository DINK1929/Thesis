from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_list_incidents():
    response = client.get("/api/v1/incidents")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1


def test_incident_stats():
    response = client.get("/api/v1/incidents/stats")
    assert response.status_code == 200
    stats = response.json()
    assert "pending" in stats
    assert "approved" in stats
    assert stats["retention_days"] == 3


def test_create_and_approve_incident_3_day_retention():
    # 1. Create a simulated Vaping detection from Camera 1
    create_payload = {
        "camera_id": "cam-1",
        "camera_name": "Classroom CCTV 1 (Front Board & Podium)",
        "violation_type": "Vaping",
        "confidence": 96.2,
        "notes": "Testing automated vape detection pipeline",
    }
    create_res = client.post("/api/v1/incidents", json=create_payload)
    assert create_res.status_code == 201
    inc = create_res.json()
    inc_id = inc["id"]
    assert inc["status"] == "PENDING"
    assert inc["violation_type"] == "Vaping"
    assert "data:image/svg+xml" in inc["screenshot_url"]

    # 2. Approve incident
    approval_res = client.post(
        f"/api/v1/incidents/{inc_id}/approve",
        json={"reviewer": "Instructor Smith", "notes": "Confirmed student vaping on cam 1"},
    )
    assert approval_res.status_code == 200
    approved_data = approval_res.json()
    assert approved_data["status"] == "APPROVED"
    assert approved_data["reviewer"] == "Instructor Smith"
    assert approved_data["expires_at"] is not None


def test_create_and_decline_incident_immediate_deletion():
    # 1. Create an unauthorized phone detection from Camera 2
    create_payload = {
        "camera_id": "cam-2",
        "camera_name": "Classroom CCTV 2 (Rear Desks Wide-Angle)",
        "violation_type": "Unauthorized Use of Smartphone",
        "confidence": 88.5,
    }
    create_res = client.post("/api/v1/incidents", json=create_payload)
    assert create_res.status_code == 201
    inc_id = create_res.json()["id"]

    # 2. Decline the incident
    decline_res = client.post(f"/api/v1/incidents/{inc_id}/decline")
    assert decline_res.status_code == 200
    result = decline_res.json()
    assert result["success"] is True

    # 3. Verify it is deleted immediately
    get_res = client.get(f"/api/v1/incidents/{inc_id}")
    assert get_res.status_code == 404
