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


def test_schedule_endpoints():
    # 1. Get schedule
    get_res = client.get("/api/v1/devices/schedule")
    assert get_res.status_code == 200
    sched = get_res.json()
    assert sched["trigger_time"] == "19:00:00"
    assert sched["enabled"] is True

    # 2. Patch schedule
    patch_res = client.patch("/api/v1/devices/schedule", json={"enabled": False})
    assert patch_res.status_code == 200
    assert patch_res.json()["enabled"] is False

    # Restore enabled
    client.patch("/api/v1/devices/schedule", json={"enabled": True})

    # 3. Test manual trigger of 7:00 PM auto shutoff
    # First turn on Light 1 & Fan 1
    client.patch("/api/v1/devices/light-1", json={"is_active": True})
    client.patch("/api/v1/devices/fan-1", json={"is_active": True})

    trigger_res = client.post("/api/v1/devices/schedule/trigger-test")
    assert trigger_res.status_code == 200
    state = trigger_res.json()["classroom_state"]
    assert state["light_1"] is False
    assert state["light_2"] is False
    assert state["fan_1"] is False
    assert state["fan_2"] is False
    assert state["fan_3"] is False
    assert state["cctv_1"] is False
    assert state["cctv_2"] is False
    assert state["cctv_ai_active"] is False


def test_cctv_power_and_detection_endpoints():
    # 1. Turn CCTV power back ON
    p_res = client.post("/api/v1/devices/cctv/power", json={"camera_id": "ALL", "power": True})
    assert p_res.status_code == 200
    assert p_res.json()["cctv_1"] is True
    assert p_res.json()["cctv_2"] is True

    # 2. Set detection mode to 'vaping' and start detection
    d_res = client.post("/api/v1/devices/cctv/detection", json={"mode": "vaping", "active": True})
    assert d_res.status_code == 200
    assert d_res.json()["mode"] == "vaping"
    assert d_res.json()["active"] is True

    # 3. Set detection mode to 'smartphone'
    d_res2 = client.post("/api/v1/devices/cctv/detection", json={"mode": "smartphone"})
    assert d_res2.status_code == 200
    assert d_res2.json()["mode"] == "smartphone"

    # 4. End detection
    d_res3 = client.post("/api/v1/devices/cctv/detection", json={"active": False})
    assert d_res3.status_code == 200
    assert d_res3.json()["active"] is False

    # 5. Reset to both and active
    client.post("/api/v1/devices/cctv/detection", json={"mode": "both", "active": True})


def test_esp32_endpoints():
    # 1. Get status for ESP32
    res = client.get("/api/v1/devices/esp32/status")
    assert res.status_code == 200
    data = res.json()
    assert "server_time" in data
    assert "pins" in data
    assert "18" in data["pins"]
    assert "19" in data["pins"]
    assert "21" in data["pins"]
    assert "22" in data["pins"]
    assert "23" in data["pins"]
    assert data["auto_shutoff_time"] == "19:00:00"

    # 2. Heartbeat ping from ESP32
    hb_res = client.post(
        "/api/v1/devices/esp32/heartbeat",
        json={"ip_address": "192.168.1.150", "wifi_rssi": -62, "uptime_seconds": 120},
    )
    assert hb_res.status_code == 200

    # 3. Read heartbeat telemetry
    hb_status = client.get("/api/v1/devices/esp32/heartbeat")
    assert hb_status.status_code == 200
    assert hb_status.json()["online"] is True
    assert hb_status.json()["ip_address"] == "192.168.1.150"


