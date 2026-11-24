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
            ("/api/devices/schedule", 200),
            ("/api/devices/esp32/status", 200),
            ("/api/devices/esp32/heartbeat", 200),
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

    def test_api_cameras_payload(self):
        response = self.client.get("/api/cameras")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertIn("cameras", data)
        self.assertGreater(data.get("total", 0), 0)

    def test_device_toggle(self):
        # Toggle Light 1 ON
        toggle_res = self.client.post("/api/devices/light-1/toggle")
        self.assertEqual(toggle_res.status_code, 200)
        data = toggle_res.get_json()
        self.assertTrue(data.get("success"))
        self.assertTrue(data["device"]["is_active"])

        # Toggle Fan 1 ON
        fan_res = self.client.post("/api/devices/fan-1/toggle")
        self.assertEqual(fan_res.status_code, 200)
        fan_data = fan_res.get_json()
        self.assertTrue(fan_data.get("success"))
        self.assertTrue(fan_data["device"]["is_active"])
        self.assertEqual(fan_data["device"]["status"], "ON")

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
