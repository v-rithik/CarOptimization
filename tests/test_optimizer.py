"""Real stage grids, objective ranking, hard constraints and Pareto correctness."""
import math
import unittest
from backend.optimizer import GridSearchOptimizer, identify_pareto_front
from backend.tuning import validate_optimization_settings
from tests.tests_helpers import sample_vehicle


class TestOptimizer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {}
        for objective in ("performance", "efficiency", "balanced"):
            cls.results[objective] = GridSearchOptimizer().optimize(
                sample_vehicle(), stage=1, objective=objective, perf_weight=0.7, eff_weight=0.3)

    def test_stage_one_objectives(self):
        for objective, result in self.results.items():
            with self.subTest(objective=objective):
                self.assertEqual(result["status"], "success")
                self.assertEqual(result["evaluated_count"], 324)
                self.assertEqual(len(result["top_5"]), 5)
                scores = [candidate["score"] for candidate in result["top_5"]]
                self.assertEqual(scores, sorted(scores, reverse=True))
                rec = result["recommended"]["metrics"]
                stock = result["stock"]["metrics"]
                self.assertLessEqual(rec["time_0_100_sec"], stock["time_0_100_sec"] * 1.15)
                self.assertGreaterEqual(rec["combined_km_per_liter"], stock["combined_km_per_liter"] * 0.9)
        perf = self.results["performance"]
        eco = self.results["efficiency"]
        self.assertLess(perf["recommended"]["metrics"]["time_0_100_sec"], perf["stock"]["metrics"]["time_0_100_sec"])
        self.assertGreater(eco["recommended"]["metrics"]["combined_km_per_liter"], eco["stock"]["metrics"]["combined_km_per_liter"])

    def test_pareto_points_are_non_dominated(self):
        result = self.results["balanced"]
        valid = [item for item in result["all_evaluated_summary"] if not item["violates_constraints"]]
        for item in result["pareto_front"]:
            t, e = item["metrics"]["time_0_100_sec"], item["metrics"]["combined_km_per_liter"]
            self.assertFalse(any(
                other["time_0_100_sec"] <= t and other["combined_km_per_liter"] >= e and
                (other["time_0_100_sec"] < t or other["combined_km_per_liter"] > e)
                for other in valid))

    def test_stage_two_and_strict_constraints(self):
        result = GridSearchOptimizer().optimize(
            sample_vehicle(), stage=2, objective="balanced", max_fuel_loss_pct=0, max_perf_loss_pct=0)
        self.assertEqual(result["evaluated_count"], 1200)
        self.assertEqual(result["status"], "success")
        stock = result["stock"]["metrics"]
        for item in result["all_evaluated_summary"]:
            if not item["violates_constraints"]:
                self.assertLessEqual(item["time_0_100_sec"], stock["time_0_100_sec"])
                self.assertGreaterEqual(item["combined_km_per_liter"], stock["combined_km_per_liter"])
        self.assertTrue(any(item["violates_constraints"] for item in result["all_evaluated_summary"]))

    def test_diesel_baseline_uses_diesel_bsfc(self):
        result = GridSearchOptimizer().optimize(sample_vehicle("diesel"), stage=1, objective="efficiency")
        self.assertEqual(result["stock"]["metrics"]["combined_km_per_liter"], 25.68)

    def test_unreachable_baseline_returns_no_solution(self):
        vehicle = sample_vehicle()
        vehicle.curb_mass_kg = 10000
        result = GridSearchOptimizer().optimize(vehicle)
        self.assertEqual(result["status"], "no_feasible_solution")
        self.assertIsNone(result["recommended"])
        self.assertIsNone(result["stock"]["metrics"]["time_0_100_sec"])

    def test_empty_valid_grid_returns_no_solution(self):
        vehicle = sample_vehicle()
        vehicle.wheels["nominal_tyre_pressure_psi"] = 100
        vehicle.wheels["tyre_pressure_psi"] = 100
        result = GridSearchOptimizer().optimize(vehicle)
        self.assertEqual(result["status"], "no_feasible_solution")
        self.assertEqual(result["valid_count"], 0)

    def test_duplicate_pareto_metrics_share_one_point(self):
        candidates = [{"metrics": {"time_0_100_sec": t, "combined_km_per_liter": e}}
                      for t, e in ((10, 15), (10, 15), (12, 16), (15, 14))]
        self.assertEqual(len(identify_pareto_front(candidates)), 2)

    def test_invalid_options_and_weight_normalization(self):
        for raw in ({"stage": "2"}, {"stage": True}, {"perf_weight": math.nan},
                    {"perf_weight": 0, "eff_weight": 0}, {"max_fuel_loss_pct": -1}):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                validate_optimization_settings(raw)
        options = validate_optimization_settings({"perf_weight": 0.6, "eff_weight": 0.2})
        self.assertAlmostEqual(options["perf_weight"], 0.75)
