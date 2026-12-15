from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.services.camera_stream import (
    CameraStreamManager,
    build_tapo_rtsp_url,
    mask_rtsp_url,
)

client = TestClient(app)


def test_build_and_mask_tapo_rtsp_url():
    url = build_tapo_rtsp_url(
        ip_address="192.168.1.101",
        username="admin",
        password="p@ss:word#1",
        rtsp_port=554,
        stream_profile="stream1",
    )
    assert url == "rtsp://admin:p%40ss%3Aword%231@192.168.1.101:554/stream1"
    masked = mask_rtsp_url(url)
    assert "p%40ss" not in masked
    assert "****" in masked
    assert "192.168.1.101:554/stream1" in masked


def test_list_cameras_endpoint():
    response = client.get("/api/v1/cameras")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2
    cam_ids = [c["id"] for c in data["cameras"]]
    assert "cam-1" in cam_ids
    assert "cam-2" in cam_ids
    for cam in data["cameras"]:
        assert cam["model"] == "Tapo C310"


def test_get_single_camera_and_404():
    res = client.get("/api/v1/cameras/cam-1")
    assert res.status_code == 200
    assert res.json()["id"] == "cam-1"

    missing = client.get("/api/v1/cameras/cam-99")
    assert missing.status_code == 404


def test_camera_config_manager_persistence(tmp_path: Path):
    cfg_file = tmp_path / "cameras_config.json"
    mgr = CameraStreamManager(config_path=cfg_file)
    updated = mgr.update_camera_config(
        "cam-1",
        {
            "ip_address": "192.168.1.120",
            "username": "tapouser",
            "password": "secretpassword",
            "stream_profile": "stream2",
            "enabled": False,  # avoid spawning real RTSP connection in unit test
        },
    )
    assert updated is not None
    assert updated["ip_address"] == "192.168.1.120"
    assert updated["has_password"] is True
    assert "secretpassword" not in updated["masked_rtsp_url"]
    assert "****" in updated["masked_rtsp_url"]
    assert cfg_file.exists()

    # Reload from disk and confirm persistence without exposing password
    mgr2 = CameraStreamManager(config_path=cfg_file)
    reloaded = mgr2.get_camera("cam-1")
    assert reloaded is not None
    assert reloaded["ip_address"] == "192.168.1.120"
    assert reloaded["stream_profile"] == "stream2"
    assert reloaded["has_password"] is True


def test_discover_validation():
    res = client.post("/api/v1/cameras/discover", json={"subnet_prefix": "invalid"})
    assert res.status_code == 400


def test_unconfigured_stream_and_snapshot_status():
    # Make sure an unconfigured or disconnected camera returns clean status codes rather than 500
    res = client.get("/api/v1/cameras/cam-99/snapshot")
    assert res.status_code == 404
