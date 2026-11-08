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
            ("/cameras", 200),
            ("/logs", 200),
            ("/settings", 200),
            ("/api/health", 200),
            ("/api/cameras", 200),
            ("/api/cameras/cam-1", 200),
            ("/api/cameras/invalid-id", 404),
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


if __name__ == "__main__":
    unittest.main()
