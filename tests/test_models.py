"""Equation and composed-model regression tests."""
import json
from pathlib import Path
import unittest
from backend.vehicle_model import Vehicle
from backend.engine import Engine
from backend.transmission import Transmission
from backend.physics import (
    calculate_aerodynamic_drag, calculate_rolling_resistance, calculate_effective_mass,
    calculate_tractive_limit, calculate_net_force, calculate_acceleration,
    mps_to_kmh, kmh_to_mps, ps_to_kw, kw_to_ps,
)

def sample():
    return json.loads((Path(__file__).resolve().parents[1] / "data/sample_vehicle.json").read_text(encoding="utf-8"))


class TestPhysics(unittest.TestCase):
    def test_drag_equation(self):
        self.assertAlmostEqual(calculate_aerodynamic_drag(10, 0.48, 2.05), 60.27)
        self.assertAlmostEqual(calculate_aerodynamic_drag(20, 0.48, 2.05), 241.08)

    def test_pressure_and_rolling(self):
        baseline = calculate_rolling_resistance(875, 0.015)
        self.assertAlmostEqual(baseline, 128.71228125)
        self.assertLess(calculate_rolling_resistance(875, 0.015, 30, 34), baseline)

    def test_inertia_cap(self):
        self.assertAlmostEqual(calculate_effective_mass(875, 4), 935.2)
        self.assertAlmostEqual(calculate_effective_mass(875, 20), 1181.25)

    def test_traction_distribution(self):
        self.assertAlmostEqual(calculate_tractive_limit(875, "RWD"), 4681.69471)
        self.assertLess(calculate_tractive_limit(875, "FWD"), calculate_tractive_limit(875, "AWD"))

    def test_force_and_acceleration(self):
        self.assertEqual(calculate_net_force(2500, 250, 125), 2125)
        self.assertEqual(calculate_acceleration(2125, 1000), 2.125)
        with self.assertRaises(ValueError):
            calculate_acceleration(1, 0)

    def test_units(self):
        self.assertEqual(mps_to_kmh(20), 72)
        self.assertEqual(kmh_to_mps(72), 20)
        self.assertAlmostEqual(kw_to_ps(ps_to_kw(37)), 37)


class TestModels(unittest.TestCase):
    def setUp(self):
        self.vehicle = Vehicle.from_dict(sample())

    def test_reference_engine_ratings(self):
        self.assertEqual(self.vehicle.engine.get_engine_torque(3000, False), 62)
        self.assertAlmostEqual(self.vehicle.engine.get_engine_power_ps(5000, False), 37, places=1)

    def test_curve_and_interpolation(self):
        engine = Engine(**sample()["engine"], custom_curve_points=[[5000, 52], [850, 42], [3000, 62]])
        self.assertAlmostEqual(engine.get_engine_torque(4000, False), 57)
        self.assertEqual(engine.get_full_torque_and_power_curve()["curve_type"], "user_provided_dyno")

    def test_tuning_equation(self):
        self.vehicle.apply_tuning(3, 5)
        self.assertAlmostEqual(self.vehicle.engine.calculate_tuning_torque_multiplier(), 1.0415)

    def test_clamping(self):
        engine = self.vehicle.engine
        self.assertEqual(engine.get_engine_power_ps(10000), engine.get_engine_power_ps(5500))

    def test_wheel_torque(self):
        self.assertAlmostEqual(self.vehicle.transmission.get_total_ratio(1), 15.869524)
        self.assertAlmostEqual(self.vehicle.transmission.calculate_wheel_torque(62, 1), 846.16301968)

    def test_speed_rpm_inverse(self):
        trans = self.vehicle.transmission
        for gear in range(1, 5):
            speed = trans.calculate_speed_from_engine_rpm(2500, gear, 0.2684)
            self.assertAlmostEqual(trans.calculate_engine_rpm_from_speed(speed, gear, 0.2684), 2500)

    def test_shift_redline_cap(self):
        trans = self.vehicle.transmission
        trans.set_tuning_parameters(1, 300)
        self.assertEqual(trans.effective_shift_rpm, 5450)
        self.assertFalse(trans.should_upshift(5449, 1))
        self.assertTrue(trans.should_upshift(5450, 1))
        self.assertFalse(trans.should_upshift(5500, 4))

    def test_clone_and_stock_export(self):
        clone = self.vehicle.clone()
        clone.apply_tuning(3, 5, 1.04, 150, 34)
        clone.transmission.gear_ratios[0] = 4
        self.assertEqual(self.vehicle.transmission.gear_ratios[0], 3.571)
        self.assertEqual(self.vehicle.wheels["tyre_pressure_psi"], 30)
        self.assertEqual(clone.to_dict()["wheels"]["tyre_pressure_psi"], 30)
        self.assertIn("description", clone.to_dict()["vehicle"])

    def test_failed_tuning_is_atomic(self):
        self.vehicle.apply_tuning(3, 5, 1.04, 150, 34)
        before = self.vehicle.get_tuning_parameters()
        with self.assertRaises(ValueError):
            self.vehicle.apply_tuning(0, 0, 0, 0, 30)
        self.assertEqual(before, self.vehicle.get_tuning_parameters())

    def test_zero_driver(self):
        data = sample()
        data["vehicle"]["driver_mass_kg"] = 0
        self.assertEqual(Vehicle.from_dict(data).total_mass_kg, 800)

    def test_bad_constructor_inputs(self):
        with self.assertRaises(ValueError):
            Transmission(4, [1, 2], 4.444)
        with self.assertRaises(ValueError):
            self.vehicle.engine.set_tuning_parameters(float("nan"), 0)
