import copy
import json
from pathlib import Path
import unittest

from backend.validation import validate_vehicle_input


SAMPLE_FILE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "sample_vehicle.json"
)


class TestVehicleValidation(unittest.TestCase):
    def setUp(self):
        self.sample = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))

    def changed(self, path, value):
        data = copy.deepcopy(self.sample)
        section, field = path.split(".")
        data[section][field] = value
        return data

    def assert_invalid(self, data):
        result = validate_vehicle_input(data)
        self.assertFalse(result["valid"])
        self.assertTrue(result["errors"])
        self.assertIsNone(result["data"])

    def test_reference_vehicle_valid(self):
        original = copy.deepcopy(self.sample)
        result = validate_vehicle_input(self.sample)

        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(result["warnings"], [])
        self.assertEqual(self.sample, original)

    def test_zero_driver_mass_preserved(self):
        result = validate_vehicle_input(
            self.changed("vehicle.driver_mass_kg", 0)
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["data"]["vehicle"]["driver_mass_kg"], 0)

    def test_invalid_roots_rejected(self):
        for value in (None, [], "vehicle", 123, True):
            with self.subTest(value=value):
                self.assert_invalid(value)

    def test_missing_or_invalid_sections_rejected(self):
        for section in (
            "vehicle", "engine", "transmission",
            "wheels", "aerodynamics", "resistance",
        ):
            for replacement in (None, []):
                with self.subTest(section=section, replacement=replacement):
                    data = copy.deepcopy(self.sample)
                    data[section] = replacement
                    self.assert_invalid(data)

    def test_invalid_numbers_rejected(self):
        for value in (
            float("nan"), float("inf"), float("-inf"),
            "800", True, None, 0, -1,
        ):
            with self.subTest(value=value):
                self.assert_invalid(
                    self.changed("vehicle.mass_kg", value)
                )

        for path in (
            "engine.stock_power_ps",
            "engine.peak_torque_nm",
            "wheels.tyre_pressure_psi",
        ):
            with self.subTest(path=path):
                self.assert_invalid(self.changed(path, 0))

    def test_rpm_order_rejected(self):
        cases = (
            ("engine.peak_torque_rpm", 850),
            ("engine.power_rpm", 2500),
            ("engine.redline_rpm", 5000),
        )
        for path, value in cases:
            with self.subTest(path=path):
                self.assert_invalid(self.changed(path, value))

    def test_gear_mismatch_and_invalid_ratios_rejected(self):
        self.assert_invalid(
            self.changed("transmission.num_gears", 6)
        )

        for value in (-1, 0, True, "3.571", float("inf")):
            with self.subTest(value=value):
                data = copy.deepcopy(self.sample)
                data["transmission"]["gear_ratios"][0] = value
                self.assert_invalid(data)

    def test_wheel_radius_derived_and_checked(self):
        data = copy.deepcopy(self.sample)
        del data["wheels"]["wheel_radius_m"]
        result = validate_vehicle_input(data)

        self.assertTrue(result["valid"])
        self.assertAlmostEqual(
            result["data"]["wheels"]["wheel_radius_m"],
            0.2684,
            places=4,
        )

        for value in (-0.1, 0, 0.4):
            with self.subTest(value=value):
                self.assert_invalid(
                    self.changed("wheels.wheel_radius_m", value)
                )

    def test_invalid_choices_and_nonintegers_rejected(self):
        cases = (
            ("engine.fuel_type", "electric"),
            ("engine.aspiration", "unknown"),
            ("transmission.drivetrain", "unknown"),
            ("vehicle.year", 2005.5),
            ("engine.cylinders", 3.5),
            ("transmission.num_gears", 4.5),
        )
        for path, value in cases:
            with self.subTest(path=path):
                self.assert_invalid(self.changed(path, value))

    def test_optional_torque_curve(self):
        # Synthetic points used only to exercise input validation.
        points = [[5000, 52], [850, 42], [3000, 62]]
        result = validate_vehicle_input(
            self.changed("engine.torque_curve_points", points)
        )
        self.assertTrue(result["valid"])
        self.assertEqual(
            [point[0] for point in result["data"]["engine"]["torque_curve_points"]],
            [850, 3000, 5000],
        )

        invalid_curves = (
            [[850, 42], [3000, 62]],
            [[850, 42], [850, 43], [3000, 62]],
            [[850, 42], [3000, -1], [5000, 52]],
            [[100, 42], [3000, 62], [5000, 52]],
            [[850, 42], [3000, float("nan")], [5000, 52]],
        )
        for points in invalid_curves:
            with self.subTest(points=points):
                self.assert_invalid(
                    self.changed("engine.torque_curve_points", points)
                )

    def test_unusual_mass_warning(self):
        result = validate_vehicle_input(
            self.changed("vehicle.mass_kg", 150)
        )
        self.assertTrue(result["valid"])
        self.assertTrue(result["warnings"])
        self.assertEqual(result["field_errors"], {})

    def test_multiple_field_errors_reported_together(self):
        data = copy.deepcopy(self.sample)
        data["vehicle"]["mass_kg"] = 0
        data["engine"]["redline_rpm"] = 4000
        data["transmission"]["gear_ratios"][1] = -2
        data["engine"]["torque_curve_points"] = [[850, 40], [3000, 55]]

        result = validate_vehicle_input(data)
        self.assertFalse(result["valid"])
        field_errors = result["field_errors"]
        self.assertIn("vehicle.mass_kg", field_errors)
        self.assertIn("engine.redline_rpm", field_errors)
        self.assertIn("transmission.gear_ratios.1", field_errors)
        self.assertIn("engine.torque_curve_points", field_errors)
        self.assertIn("Rated Power RPM", field_errors["engine.redline_rpm"])


if __name__ == "__main__":
    unittest.main()