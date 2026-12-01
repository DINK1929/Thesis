from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_list_devices():
    response = client.get("/api/v1/devices")
    assert response.status_code == 200
    devices = response.json()
    assert len(devices) == 6
    ids = [d["id"] for d in devices]
    assert "light-1" in ids
    assert "light-2" in ids
    assert "fan-1" in ids
    assert "fan-2" in ids
    assert "fan-3" in ids
    assert "fan-4" in ids


def test_get_individual_device():
    response = client.get("/api/v1/devices/light-1")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "light-1"
    assert data["device_type"] == "light"


def test_get_nonexistent_device():
    response = client.get("/api/v1/devices/non-existent-device")
    assert response.status_code == 404


def test_unified_lights_switch():
    # Turn unified Lights ON -> both light_1 and light_2 turn ON
    res_on = client.post("/api/v1/devices/groups/lights", json={"is_active": True})
    assert res_on.status_code == 200
    state = res_on.json()
    assert state["lights_on"] is True
    assert state["light_1"] is True
    assert state["light_2"] is True

    # Turn unified Lights OFF -> both light_1 and light_2 turn OFF
    res_off = client.post("/api/v1/devices/groups/lights", json={"is_active": False})
    assert res_off.status_code == 200
    state_off = res_off.json()
    assert state_off["lights_on"] is False
    assert state_off["light_1"] is False
    assert state_off["light_2"] is False


def test_unified_fans_switch():
    # Turn unified E-Fans ON -> fan_1, fan_2, fan_3, fan_4 all turn ON
    res_on = client.post("/api/v1/devices/groups/fans", json={"is_active": True})
    assert res_on.status_code == 200
    state = res_on.json()
    assert state["fans_on"] is True
    assert state["fan_1"] is True
    assert state["fan_2"] is True
    assert state["fan_3"] is True
    assert state["fan_4"] is True

    # Turn unified E-Fans OFF -> fan_1, fan_2, fan_3, fan_4 all turn OFF
    res_off = client.post("/api/v1/devices/groups/fans", json={"is_active": False})
    assert res_off.status_code == 200
    state_off = res_off.json()
    assert state_off["fans_on"] is False
    assert state_off["fan_1"] is False
    assert state_off["fan_2"] is False
    assert state_off["fan_3"] is False
    assert state_off["fan_4"] is False


def test_cctv_always_on_and_detection_toggle():
    # Select detection target: vaping
    vape_res = client.post("/api/v1/devices/cctv/detection", json={"target": "vaping"})
    assert vape_res.status_code == 200
    assert vape_res.json()["cctv_detection_target"] == "vaping"

    # Select detection target: phone_use and Start CCTV detection
    phone_res = client.post("/api/v1/devices/cctv/detection", json={"active": True, "target": "phone_use"})
    assert phone_res.status_code == 200
    data = phone_res.json()
    assert data["cctv_always_on"] is True
    assert data["cctv_detection_active"] is True
    assert data["cctv_detection_target"] == "phone_use"

    # Switch to Both
    both_res = client.post("/api/v1/devices/cctv/detection", json={"target": "both"})
    assert both_res.status_code == 200
    assert both_res.json()["cctv_detection_target"] == "both"
    assert both_res.json()["cctv_detection_active"] is True

    # End CCTV detection (camera remains always on)
    end_res = client.post("/api/v1/devices/cctv/detection", json={"active": False})
    assert end_res.status_code == 200
    data_end = end_res.json()
    assert data_end["cctv_always_on"] is True
    assert data_end["cctv_detection_active"] is False


def test_schedule_enable_disable_and_auto_shutoff():
    # 1. Disable schedule, verify enabled=False
    disable_res = client.patch("/api/v1/devices/schedule", json={"enabled": False})
    assert disable_res.status_code == 200
    assert disable_res.json()["enabled"] is False

    # 2. Re-enable schedule
    enable_res = client.patch("/api/v1/devices/schedule", json={"enabled": True, "trigger_time": "19:00"})
    assert enable_res.status_code == 200
    assert enable_res.json()["enabled"] is True
    assert enable_res.json()["trigger_time"] == "19:00:00"

    # 3. Turn ON Lights, Fans, and Start CCTV Detection
    client.post("/api/v1/devices/groups/lights", json={"is_active": True})
    client.post("/api/v1/devices/groups/fans", json={"is_active": True})
    client.post("/api/v1/devices/cctv/detection", json={"active": True})

    # 4. Trigger time-based auto-shutoff -> switches off lights, fans, AND ends CCTV detection
    shut_res = client.post("/api/v1/devices/schedule/trigger-test")
    assert shut_res.status_code == 200
    state = shut_res.json()["classroom_state"]
    assert state["lights_on"] is False
    assert state["light_1"] is False
    assert state["light_2"] is False
    assert state["fans_on"] is False
    assert state["fan_1"] is False
    assert state["fan_2"] is False
    assert state["fan_3"] is False
    assert state["fan_4"] is False
    assert state["cctv_detection_active"] is False
    assert state["cctv_always_on"] is True


def test_esp32_endpoints():
    res = client.get("/api/v1/devices/esp32/status")
    assert res.status_code == 200
    data = res.json()
    assert "pins" in data
    assert set(data["pins"].keys()) == {"18", "19"}
    assert data["cctv_always_on"] is True

    hb = client.post(
        "/api/v1/devices/esp32/heartbeat",
        json={"ip_address": "192.168.1.150", "wifi_rssi": -60, "uptime_seconds": 100},
    )
    assert hb.status_code == 200

    status_res = client.get("/api/v1/devices/esp32/heartbeat")
    assert status_res.status_code == 200
    assert status_res.json()["online"] is True


def test_cctv_power_and_detection_mode_aliases():
    d_res = client.post("/api/v1/devices/cctv/detection", json={"mode": "vaping", "active": True})
    assert d_res.status_code == 200
    assert d_res.json()["mode"] == "vaping"
    assert d_res.json()["active"] is True

    d_res2 = client.post("/api/v1/devices/cctv/detection", json={"mode": "smartphone"})
    assert d_res2.status_code == 200
    assert d_res2.json()["mode"] == "smartphone"
    assert d_res2.json()["cctv_detection_target"] == "phone_use"

    p_res = client.post("/api/v1/devices/cctv/power", json={"camera_id": "ALL", "power": True})
    assert p_res.status_code == 200
    assert p_res.json()["cctv_1"] is True
    assert p_res.json()["cctv_2"] is True

    client.post("/api/v1/devices/cctv/detection", json={"target": "both", "active": False})


def test_tapo_plug_config_sync_and_shutoff(monkeypatch):
    calls = []

    class FakeDevice:
        async def on(self):
            calls.append("on")

        async def off(self):
            calls.append("off")

        async def get_device_info(self):
            return {
                "nickname": "Classroom Fans Plug",
                "model": "P100",
                "mac": "AA:BB:CC:DD:EE:FF",
                "rssi": -52,
                "device_on": False,
            }

    async def fake_get_device_handle(ip, username, password, model="generic", timeout=4.0):
        return FakeDevice()

    from app.api.routes import devices as devices_module

    monkeypatch.setattr(devices_module, "_get_db_conn", lambda: None)
    monkeypatch.setattr(devices_module.tapo_service, "_get_device_handle", fake_get_device_handle)

    try:
        # 1. Configure & test connection
        cfg_res = client.put(
            "/api/v1/devices/tapo/config",
            json={
                "enabled": True,
                "plug_ip": "192.168.1.55",
                "username": "teacher@school.edu",
                "password": "secret-password",
                "plug_model": "p100",
                "test_after_save": True,
            },
        )
        assert cfg_res.status_code == 200
        cfg_data = cfg_res.json()
        assert cfg_data["success"] is True
        assert cfg_data["tapo"]["enabled"] is True
        assert cfg_data["tapo"]["has_password"] is True
        assert "password" not in cfg_data["tapo"]
        assert cfg_data["tapo"]["plug_name"] == "Classroom Fans Plug"
        assert cfg_data["tapo"]["last_sync_ok"] is True

        # 2. Toggling unified E-Fans ON/OFF sends ON/OFF to the Tapo plug
        on_res = client.post("/api/v1/devices/groups/fans", json={"is_active": True})
        assert on_res.status_code == 200
        assert "on" in calls

        # 3. Auto-shutoff turns Tapo plug OFF
        shut_res = client.post("/api/v1/devices/schedule/trigger-test")
        assert shut_res.status_code == 200
        assert "off" in calls

        # 4. Subnet validation rejects overly broad subnets
        bad_scan = client.post("/api/v1/devices/tapo/scan", json={"subnet": "10.0.0.0/8"})
        assert bad_scan.status_code == 200
        assert bad_scan.json()["ok"] is False
    finally:
        devices_module.tapo_service.update_config(enabled=False, plug_ip="", username="", password="")
        devices_module.tapo_service.last_sync_ok = False
        devices_module.tapo_service.last_error = None


def test_tuya_switches_config_sync_and_shutoff(monkeypatch):
    writes = []

    def fake_probe(device_id, ip, local_key, version, detected_version, timeout):
        return "3.4", {"dps": {"1": False, "2": False}}

    def fake_write(device_id, ip, local_key, version, detected_version, dp_map, timeout):
        writes.append((device_id, ip, dict(dp_map)))
        return "3.4", {"dps": dict(dp_map)}

    from app.api.routes import devices as devices_module

    monkeypatch.setattr(devices_module, "_get_db_conn", lambda: None)
    monkeypatch.setattr(devices_module.tuya_service, "_probe_and_read_sync", fake_probe)
    monkeypatch.setattr(devices_module.tuya_service, "_write_dps_sync", fake_write)

    try:
        # 1. Configure 2 separate Tuya wall switches & test connection
        cfg_res = client.put(
            "/api/v1/devices/tuya/config",
            json={
                "enabled": True,
                "switch_1": {
                    "device_id": "bf_light_1",
                    "ip": "192.168.1.61",
                    "local_key": "0123456789abcdef",
                    "version": "auto",
                    "dps": "1",
                },
                "switch_2": {
                    "device_id": "bf_light_2",
                    "ip": "192.168.1.62",
                    "local_key": "fedcba9876543210",
                    "version": "auto",
                    "dps": "1",
                },
                "test_after_save": True,
            },
        )
        assert cfg_res.status_code == 200
        cfg_data = cfg_res.json()
        assert cfg_data["success"] is True
        assert cfg_data["tuya"]["enabled"] is True
        assert cfg_data["tuya"]["configured_count"] == 2
        assert cfg_data["tuya"]["last_sync_ok"] is True
        assert cfg_data["tuya"]["switch_1"]["has_local_key"] is True
        assert "local_key" not in cfg_data["tuya"]["switch_1"]
        assert cfg_data["tuya"]["switch_1"]["detected_version"] == "3.4"

        # 2. Toggling unified Lights ON commands both Tuya switches
        on_res = client.post("/api/v1/devices/groups/lights", json={"is_active": True})
        assert on_res.status_code == 200
        assert ("bf_light_1", "192.168.1.61", {"1": True}) in writes
        assert ("bf_light_2", "192.168.1.62", {"1": True}) in writes

        # 3. Auto-shutoff turns both Tuya switches OFF
        writes.clear()
        shut_res = client.post("/api/v1/devices/schedule/trigger-test")
        assert shut_res.status_code == 200
        assert ("bf_light_1", "192.168.1.61", {"1": False}) in writes
        assert ("bf_light_2", "192.168.1.62", {"1": False}) in writes

        # 4. Single 2-gang switch mode (Switch 1 with dps='1,2', Switch 2 cleared)
        writes.clear()
        client.put(
            "/api/v1/devices/tuya/config",
            json={
                "enabled": True,
                "switch_1": {"dps": "1,2"},
                "switch_2": {"device_id": "", "ip": ""},
                "test_after_save": False,
            },
        )
        devices_module.tuya_service.switches["switch_2"].local_key = ""
        matrix_res = client.put(
            "/api/v1/devices/classroom/state",
            json={"light_1": True, "light_2": False},
        )
        assert matrix_res.status_code == 200
        assert ("bf_light_1", "192.168.1.61", {"1": True, "2": False}) in writes

        # 5. Subnet validation rejects overly broad subnets
        bad_scan = client.post("/api/v1/devices/tuya/scan", json={"subnet": "10.0.0.0/8"})
        assert bad_scan.status_code == 200
        assert bad_scan.json()["ok"] is False
    finally:
        devices_module.tuya_service.update_config(
            enabled=False,
            switch_1={"device_id": "", "ip": "", "version": "auto", "dps": "1"},
            switch_2={"device_id": "", "ip": "", "version": "auto", "dps": "1"},
        )
        for sw in devices_module.tuya_service.switches.values():
            sw.local_key = ""
            sw.detected_version = None
            sw.last_sync_ok = False
            sw.last_error = None
