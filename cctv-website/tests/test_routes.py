import os
import sys
import unittest

# Ensure application root directory is on the python search path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app


class FlaskAppTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.client = self.app.test_client()

    def test_app_creation(self):
        self.assertIsNotNone(self.app)
        self.assertTrue(self.app.config["TESTING"])

    def test_routes(self):
        routes = [
            ("/", 200),
            ("/devices", 200),
            ("/cameras", 200),
            ("/logs", 200),
            ("/settings", 200),
            ("/incidents", 200),
            ("/devices/incidents", 200),
            ("/api/health", 200),
            ("/api/cameras", 200),
            ("/api/cameras/cam-1", 200),
            ("/api/cameras/invalid-id", 404),
            ("/api/devices", 200),
            ("/api/devices/light-1", 200),
            ("/api/devices/fan-1", 200),
            ("/api/devices/invalid-id", 404),
            ("/api/devices/classroom/state", 200),
            ("/api/devices/classroom/logs", 200),
            ("/api/devices/schedule", 200),
            ("/api/devices/esp32/status", 200),
            ("/api/devices/esp32/heartbeat", 200),
            ("/api/devices/tapo/status", 200),
            ("/api/devices/tapo/config", 200),
            ("/api/devices/tuya/status", 200),
            ("/api/devices/tuya/config", 200),
            ("/api/devices/cctv/detection", 200),
            ("/api/incidents", 200),
            ("/api/incidents/stats", 200),
            ("/non-existent-page", 404),
        ]

        for path, expected_status in routes:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(
                    response.status_code,
                    expected_status,
                    f"Route {path} returned {response.status_code}, expected {expected_status}",
                )

    def test_api_health_payload(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data.get("status"), "ok")
        self.assertEqual(data.get("service"), "cctv-website")

    def test_api_cameras_always_on(self):
        response = self.client.get("/api/cameras")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data.get("always_on"))
        self.assertEqual(data.get("total"), 2)
        for cam in data["cameras"]:
            self.assertEqual(cam["status"], "online")
            self.assertEqual(cam.get("model"), "Tapo C310")
            self.assertIn("/stream", cam.get("stream_url", ""))

    def test_unified_switches_cctv_detection_and_schedule(self):
        # 1. Unified Lights Switch ON
        l_res = self.client.post("/api/devices/groups/lights", json={"is_active": True})
        self.assertEqual(l_res.status_code, 200)
        l_state = l_res.get_json()["classroom_state"]
        self.assertTrue(l_state["lights_on"])
        self.assertTrue(l_state["light_1"])
        self.assertTrue(l_state["light_2"])

        # 2. Unified E-Fans Switch ON (4 Fans)
        f_res = self.client.post("/api/devices/groups/fans", json={"is_active": True})
        self.assertEqual(f_res.status_code, 200)
        f_state = f_res.get_json()["classroom_state"]
        self.assertTrue(f_state["fans_on"])
        self.assertTrue(f_state["fan_1"])
        self.assertTrue(f_state["fan_2"])
        self.assertTrue(f_state["fan_3"])
        self.assertTrue(f_state["fan_4"])

        # 3. Select Detection Target & Start CCTV Detection (Vaping, Unauthorized Phone Use, Both)
        for target in ("vaping", "phone_use", "both"):
            t_res = self.client.post("/api/devices/cctv/detection", json={"target": target})
            self.assertEqual(t_res.status_code, 200)
            self.assertEqual(t_res.get_json()["classroom_state"]["cctv_detection_target"], target)

        d_res = self.client.post("/api/devices/cctv/detection", json={"active": True, "target": "both"})
        self.assertEqual(d_res.status_code, 200)
        d_state = d_res.get_json()["classroom_state"]
        assert_true = self.assertTrue
        assert_true(d_state["cctv_always_on"])
        assert_true(d_state["cctv_detection_active"])
        self.assertEqual(d_state["cctv_detection_target"], "both")

        # 4. Disable & Enable Time-Based Switch
        dis = self.client.patch("/api/devices/schedule", json={"enabled": False})
        self.assertEqual(dis.status_code, 200)
        self.assertFalse(dis.get_json()["schedule"]["enabled"])

        en = self.client.patch("/api/devices/schedule", json={"enabled": True})
        self.assertEqual(en.status_code, 200)
        self.assertTrue(en.get_json()["schedule"]["enabled"])

        # 5. Trigger Time-Based Switch Off -> turns OFF lights, fans, AND ends CCTV detection
        shut = self.client.post("/api/devices/schedule/trigger-test")
        self.assertEqual(shut.status_code, 200)
        s_state = shut.get_json()["classroom_state"]
        self.assertFalse(s_state["lights_on"])
        self.assertFalse(s_state["fans_on"])
        self.assertFalse(s_state["cctv_detection_active"])
        self.assertTrue(s_state["cctv_always_on"])

    def test_tapo_proxy_endpoints(self):
        cfg = self.client.put(
            "/api/devices/tapo/config",
            json={
                "enabled": True,
                "plug_ip": "192.168.1.55",
                "username": "teacher@school.edu",
                "password": "secret",
                "plug_model": "p100",
            },
        )
        self.assertEqual(cfg.status_code, 200)
        data = cfg.get_json()
        self.assertTrue(data["success"])
        self.assertTrue(data["tapo"]["configured"])

        scan = self.client.post("/api/devices/tapo/scan", json={"subnet": "192.168.1.0/24"})
        self.assertEqual(scan.status_code, 200)
        self.assertTrue(scan.get_json()["ok"])

    def test_tuya_proxy_endpoints(self):
        cfg = self.client.put(
            "/api/devices/tuya/config",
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
                    "version": "3.4",
                    "dps": "1,2",
                },
            },
        )
        self.assertEqual(cfg.status_code, 200)
        data = cfg.get_json()
        self.assertTrue(data["success"])
        self.assertTrue(data["tuya"]["configured"])
        self.assertEqual(data["tuya"]["configured_count"], 2)

        scan = self.client.post("/api/devices/tuya/scan", json={"subnet": "192.168.1.0/24"})
        self.assertEqual(scan.status_code, 200)
        self.assertTrue(scan.get_json()["ok"])

        cloud = self.client.post(
            "/api/devices/tuya/cloud-devices",
            json={"api_region": "us", "api_key": "k", "api_secret": "s"},
        )
        self.assertEqual(cloud.status_code, 200)

    def test_offline_assets_and_no_external_cdns(self):
        html = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("cdn.tailwindcss.com", html)
        self.assertNotIn("fonts.googleapis.com", html)
        self.assertNotIn("fonts.gstatic.com", html)
        self.assertIn("/static/vendor/tailwindcss.js", html)
        self.assertIn("/static/css/fonts.css", html)

        for asset_path in (
            "/static/vendor/tailwindcss.js",
            "/static/css/fonts.css",
            "/static/css/style.css",
            "/static/js/main.js",
            "/static/fonts/font_02.woff2",
        ):
            with self.subTest(asset=asset_path):
                res = self.client.get(asset_path)
                self.assertEqual(res.status_code, 200)
                res.close()

    def test_lan_host_resolution_for_service_links(self):
        res = self.client.get("/settings", headers={"Host": "192.168.1.50:5000"})
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("http://192.168.1.50:8000/docs", html)
        self.assertIn("http://192.168.1.50:5050", html)

    def test_incident_approval_and_decline_workflow(self):
        # 1. Create a simulated detection incident (Vaping on Cam 1)
        create_res = self.client.post("/api/incidents/create", json={
            "camera_id": "cam-1",
            "violation_type": "Vaping",
            "confidence": 95.8,
            "notes": "Test vaping incident"
        })
        self.assertEqual(create_res.status_code, 201)
        data = create_res.get_json()
        inc_id = data["id"]
        self.assertEqual(data["status"], "PENDING")
        self.assertEqual(data["violation_type"], "Vaping")

        # 2. Approve incident -> Saved with 3-day retention
        approve_res = self.client.post(f"/api/incidents/{inc_id}/approve", json={
            "reviewer": "Test Proctor",
            "notes": "Verified"
        })
        self.assertEqual(approve_res.status_code, 200)
        approved_data = approve_res.get_json()
        self.assertEqual(approved_data["status"], "APPROVED")
        self.assertIsNotNone(approved_data.get("expires_at"))

        # 3. Create another incident (Unauthorized Smartphone Use on Cam 2)
        create_res2 = self.client.post("/api/incidents/create", json={
            "camera_id": "cam-2",
            "violation_type": "Unauthorized Use of Smartphone",
            "confidence": 91.2,
        })
        self.assertEqual(create_res2.status_code, 201)
        inc_id2 = create_res2.get_json()["id"]

        # 4. Decline incident -> Must be deleted immediately!
        decline_res = self.client.post(f"/api/incidents/{inc_id2}/decline")
        self.assertEqual(decline_res.status_code, 200)
        decline_data = decline_res.get_json()
        self.assertTrue(decline_data.get("success"))

        # 5. Verify the declined incident is deleted immediately
        get_res = self.client.get(f"/api/incidents/{inc_id2}")
        self.assertEqual(get_res.status_code, 404)

    def test_cctv_detection_and_power_controls(self):
        # 1. Update AI Detection mode to 'vaping' and start detection
        res = self.client.post("/api/devices/cctv/detection", json={"mode": "vaping", "active": True})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["mode"], "vaping")
        self.assertTrue(data["active"])

        # 2. Update AI Detection mode to 'smartphone'
        res2 = self.client.post("/api/devices/cctv/detection", json={"mode": "smartphone"})
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.get_json()["mode"], "smartphone")

        # 3. End Detection
        res3 = self.client.post("/api/devices/cctv/detection", json={"active": False})
        self.assertEqual(res3.status_code, 200)
        self.assertFalse(res3.get_json()["active"])

        # 4. Toggle CCTV power
        p_res = self.client.post("/api/devices/cctv/power", json={"camera_id": "cam-1", "power": False})
        self.assertEqual(p_res.status_code, 200)
        self.assertFalse(p_res.get_json()["cctv_1"])

        # 5. Restore CCTV power
        p_res2 = self.client.post("/api/devices/cctv/power", json={"camera_id": "ALL", "power": True})
        self.assertEqual(p_res2.status_code, 200)
        self.assertTrue(p_res2.get_json()["cctv_1"])
        self.assertTrue(p_res2.get_json()["cctv_2"])


if __name__ == "__main__":
    unittest.main()
