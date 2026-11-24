from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_list_devices():
    response = client.get("/api/v1/devices")
    assert response.status_code == 200
    devices = response.json()
    assert len(devices) == 5
    ids = [d["id"] for d in devices]
    assert "light-1" in ids
    assert "light-2" in ids
    assert "fan-1" in ids
    assert "fan-2" in ids
    assert "fan-3" in ids


def test_get_individual_device():
    response = client.get("/api/v1/devices/light-1")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "light-1"
    assert data["device_type"] == "light"
    assert data["name"] == "Light 1 (Front)"


def test_get_nonexistent_device():
    response = client.get("/api/v1/devices/non-existent-device")
    assert response.status_code == 404


def test_patch_light_toggle():
    # Turn Light 1 ON
    response = client.patch("/api/v1/devices/light-1", json={"is_active": True})
    assert response.status_code == 200
    data = response.json()
    assert data["is_active"] is True
    assert data["status"] == "ON"

    # Turn Light 1 OFF
    response = client.patch("/api/v1/devices/light-1", json={"is_active": False})
    assert response.status_code == 200
    data = response.json()
    assert data["is_active"] is False
    assert data["status"] == "OFF"


def test_patch_fan_toggle():
    # Turn Fan 1 ON
    response = client.patch("/api/v1/devices/fan-1", json={"is_active": True})
    assert response.status_code == 200
    data = response.json()
    assert data["is_active"] is True
    assert data["status"] == "ON"

    # Turn Fan 1 OFF
    response = client.patch("/api/v1/devices/fan-1", json={"is_active": False})
    assert response.status_code == 200
    data = response.json()
    assert data["is_active"] is False
    assert data["status"] == "OFF"


def test_classroom_state_matrix_get_and_put():
    # Get initial state
    response = client.get("/api/v1/devices/classroom/state")
    assert response.status_code == 200
    state = response.json()
    assert "light_1" in state
    assert "light_2" in state
    assert "fan_1" in state
    assert "fan_2" in state
    assert "fan_3" in state

    # Update state via matrix (all boolean ON/OFF)
    update_payload = {
        "light_1": True,
        "light_2": False,
        "fan_1": True,
        "fan_2": True,
        "fan_3": False,
        "control_mode": "automatic",
    }
    put_response = client.put("/api/v1/devices/classroom/state", json=update_payload)
    assert put_response.status_code == 200
    updated_state = put_response.json()
    assert updated_state["light_1"] is True
    assert updated_state["light_2"] is False
    assert updated_state["fan_1"] is True
    assert updated_state["fan_2"] is True
    assert updated_state["fan_3"] is False
    assert updated_state["control_mode"] == "automatic"


def test_device_activity_logs():
    response = client.get("/api/v1/devices/classroom/logs")
    assert response.status_code == 200
    logs = response.json()
    assert isinstance(logs, list)
    assert len(logs) > 0

