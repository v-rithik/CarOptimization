import json
from pathlib import Path
import unittest

from backend.app import create_app


SAMPLE_FILE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "sample_vehicle.json"
)


class TestVehicleAPI(unittest.TestCase):
    def setUp(self):
        app = create_app()
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.sample = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))

    def test_health(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.is_json)

    def test_reference_endpoint(self):
        response = self.client.get("/api/sample-vehicle")
        self.assertEqual(response.status_code, 200)

        data = response.get_json()["data"]
        self.assertEqual(data["vehicle"]["model"], "Omni")
        self.assertAlmostEqual(
            data["wheels"]["wheel_radius_m"], 0.2684, places=4
        )

    def test_valid_vehicle_endpoint(self):
        response = self.client.post("/api/validate", json=self.sample)
        self.assertEqual(response.status_code, 200)

        result = response.get_json()
        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])
        self.assertIsNotNone(result["data"])

    def test_invalid_vehicle_endpoint(self):
        self.sample["vehicle"]["mass_kg"] = -1
        response = self.client.post("/api/validate", json=self.sample)

        self.assertEqual(response.status_code, 400)
        result = response.get_json()
        self.assertFalse(result["valid"])
        self.assertTrue(result["errors"])
        self.assertIsNone(result["data"])

    def test_malformed_json(self):
        response = self.client.post(
            "/api/validate",
            data="{",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.is_json)
        self.assertEqual(response.get_json()["status"], "error")

    def test_non_json_body(self):
        response = self.client.post(
            "/api/validate",
            data="vehicle",
            content_type="text/plain",
        )
        self.assertEqual(response.status_code, 415)
        self.assertTrue(response.is_json)

    def test_unknown_route(self):
        response = self.client.get("/api/does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(response.is_json)

    def test_cors(self):
        response = self.client.get(
            "/api/health",
            headers={"Origin": "http://localhost:5173"},
        )
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            "http://localhost:5173",
        )

    def test_sample_vehicles_list_and_selection(self):
        response = self.client.get("/api/sample-vehicles")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["default_id"], "maruti_suzuki_omni")
        vehicles = payload["vehicles"]
        self.assertEqual(
            [v["label"] for v in vehicles],
            ["Maruti Suzuki Omni", "Hyundai i20", "Honda City"],
        )
        for item in vehicles:
            self.assertIn("data", item)
            validated = self.client.post("/api/validate", json=item["data"])
            self.assertEqual(validated.status_code, 200)

        i20 = self.client.get("/api/sample-vehicle?id=hyundai_i20")
        self.assertEqual(i20.status_code, 200)
        self.assertEqual(i20.get_json()["data"]["vehicle"]["model"], "i20")

        city = self.client.get("/api/sample-vehicle?id=honda_city")
        self.assertEqual(city.status_code, 200)
        self.assertEqual(city.get_json()["data"]["vehicle"]["model"], "City")

        missing = self.client.get("/api/sample-vehicle?id=unknown")
        self.assertEqual(missing.status_code, 404)

    def test_validate_returns_structured_field_errors(self):
        self.sample["vehicle"]["mass_kg"] = -10
        self.sample["engine"]["redline_rpm"] = 4500
        self.sample["transmission"]["gear_ratios"][0] = 0
        response = self.client.post("/api/validate", json=self.sample)
        self.assertEqual(response.status_code, 400)
        result = response.get_json()
        self.assertFalse(result["valid"])
        field_errors = result["field_errors"]
        self.assertIn("vehicle.mass_kg", field_errors)
        self.assertIn("engine.redline_rpm", field_errors)
        self.assertIn("transmission.gear_ratios.0", field_errors)


if __name__ == "__main__":
    unittest.main()