"""API integration through the actual calculation services."""
import json
import unittest
from unittest.mock import patch
from backend.app import create_app
from tests.tests_helpers import sample_data


class TestWorkflowAPI(unittest.TestCase):
    def setUp(self):
        app = create_app()
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_stock_and_tuned_simulation(self):
        data = sample_data()
        for tuning in ({}, {"ignition_timing_deg": 3, "fuel_trim_pct": 5}):
            with self.subTest(tuning=tuning):
                response = self.client.post("/api/simulate", json={"vehicle_data": data, "tuning": tuning})
                self.assertEqual(response.status_code, 200)
                result = response.get_json()
                self.assertIn("telemetry", result["stock"])
                self.assertIn("fuel_breakdown", result["stock"])
                self.assertAlmostEqual(result["stock"]["metrics"]["time_0_100_sec"], 36.06)
                self.assertTrue(result["recommended"]["metrics"]["cycle_feasible"])

    def test_optimization_api(self):
        response = self.client.post("/api/optimize", json={
            "vehicle_data": sample_data(), "stage": 1, "objective": "balanced",
            "perf_weight": 0.7, "eff_weight": 0.3})
        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["evaluated_count"], 324)
        self.assertTrue(result["recommended"]["engine_curves"]["rpm"])
        json.dumps(result, allow_nan=False)

    def test_bad_tuning_and_optimizer_options_are_json(self):
        cases = [
            ("/api/simulate", {"tuning": {"fuel_trim_pct": "3"}}),
            ("/api/simulate", {"tuning": {"unknown": 1}}),
            ("/api/simulate", {"tuning": []}),
            ("/api/optimize", {"stage": "abc"}),
            ("/api/optimize", {"perf_weight": True}),
            ("/api/optimize", {"objective": "unknown"}),
        ]
        for path, extra in cases:
            with self.subTest(path=path, extra=extra):
                response = self.client.post(path, json={"vehicle_data": sample_data(), **extra})
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.is_json)

    def test_no_fake_metrics_for_slow_vehicle(self):
        data = sample_data()
        data["vehicle"]["mass_kg"] = 10000
        result = self.client.post("/api/simulate", json={"vehicle_data": data}).get_json()
        self.assertIsNone(result["stock"]["metrics"]["time_0_100_sec"])
        self.assertTrue(result["warnings"])

    def test_non_finite_metadata_and_large_numbers_rejected(self):
        for section, field, value in (("vehicle", "description", float("nan")),
                                      ("transmission", "gear_ratios", [10 ** 400, 2, 1, 0.9]),
                                      ("engine", "stock_power_ps", 1e300)):
            with self.subTest(field=field):
                data = sample_data()
                data[section][field] = value
                response = self.client.post("/api/validate", json=data)
                self.assertEqual(response.status_code, 400)

    def test_options_and_malformed_requests(self):
        options = self.client.get("/api/options").get_json()["data"]
        self.assertEqual([s["combination_count"] for s in options["stages"]], [324, 1200])
        for endpoint in ("/api/simulate", "/api/optimize"):
            response = self.client.post(endpoint, json=[])
            self.assertEqual(response.status_code, 400)
            self.assertTrue(response.is_json)

    def test_unexpected_service_error_returns_json_without_internal_details(self):
        with patch("backend.app.evaluate_vehicle", side_effect=RuntimeError("private diagnostic detail")):
            with self.assertLogs(self.client.application.logger, level="ERROR"):
                response = self.client.post("/api/simulate", json={"vehicle_data": sample_data()})
        self.assertEqual(response.status_code, 500)
        self.assertTrue(response.is_json)
        self.assertNotIn("private diagnostic", response.get_json()["message"])

    def test_all_three_sample_vehicles_simulate_and_optimize(self):
        samples = self.client.get("/api/sample-vehicles").get_json()["vehicles"]
        self.assertEqual(len(samples), 3)
        for sample in samples:
            with self.subTest(sample=sample["id"]):
                sim = self.client.post("/api/simulate", json={"vehicle_data": sample["data"], "tuning": {}})
                self.assertEqual(sim.status_code, 200)
                sim_json = sim.get_json()
                self.assertTrue(sim_json["stock"]["metrics"]["reached_100_kmh"])
                self.assertTrue(sim_json["stock"]["metrics"]["cycle_feasible"])

                opt = self.client.post("/api/optimize", json={
                    "vehicle_data": sample["data"], "stage": 1, "objective": "balanced",
                    "perf_weight": 0.7, "eff_weight": 0.3,
                })
                self.assertEqual(opt.status_code, 200)
                self.assertEqual(opt.get_json()["status"], "success")

    def test_tuning_field_errors_returned(self):
        response = self.client.post("/api/simulate", json={
            "vehicle_data": sample_data(),
            "tuning": {"ignition_timing_deg": 25, "fuel_trim_pct": -50},
        })
        self.assertEqual(response.status_code, 400)
        result = response.get_json()
        self.assertIn("tuning.ignition_timing_deg", result["field_errors"])
        self.assertIn("tuning.fuel_trim_pct", result["field_errors"])
