"""Determinism, physical sensitivity, telemetry and infeasible-cycle tests."""
import unittest
from tests.tests_helpers import sample_vehicle
from backend.simulation import AccelerationSimulator
from backend.fuel_model import FuelConsumptionModel


class TestSimulation(unittest.TestCase):
    def setUp(self):
        self.vehicle = sample_vehicle()
        self.simulator = AccelerationSimulator()

    def test_reference_baseline_and_terminal_speed(self):
        result = self.simulator.run_simulation(self.vehicle)
        self.assertAlmostEqual(result["time_0_60_sec"], 10.18, delta=0.03)
        self.assertAlmostEqual(result["time_0_100_sec"], 36.06, delta=0.03)
        self.assertAlmostEqual(result["top_speed_kmh"], 111.7, delta=0.2)
        self.assertGreater(result["top_speed_kmh"], result["simulated_top_speed_kmh"])

    def test_deterministic_and_telemetry_alignment(self):
        first = self.simulator.run_simulation(self.vehicle)
        self.assertEqual(first, self.simulator.run_simulation(self.vehicle))
        telemetry = first["telemetry"]
        count = len(telemetry["time_sec"])
        self.assertTrue(all(len(values) == count for values in telemetry.values()))
        self.assertEqual(telemetry["speed_kmh"][0], 0)
        self.assertEqual(telemetry["time_sec"], sorted(telemetry["time_sec"]))
        self.assertLessEqual(max(telemetry["rpm"]), self.vehicle.engine.redline_rpm)
        self.assertGreater(max(telemetry["gear"]), 1)
        self.assertTrue(all(value >= 0 for value in telemetry["distance_m"]))

    def test_mass_drag_and_gearing_sensitivity(self):
        heavier = self.vehicle.clone()
        heavier.curb_mass_kg += 300
        self.assertGreater(self.simulator.run_simulation(heavier)["time_0_60_sec"],
                           self.simulator.run_simulation(self.vehicle)["time_0_60_sec"])
        higher_drag = self.vehicle.clone()
        higher_drag.aerodynamics["drag_coefficient"] = 0.65
        self.assertLess(self.simulator.calculate_analytical_top_speed(higher_drag),
                        self.simulator.calculate_analytical_top_speed(self.vehicle))
        shorter = self.vehicle.clone()
        shorter.apply_tuning(final_drive_multiplier=1.05)
        self.assertLess(self.simulator.run_simulation(shorter)["time_0_60_sec"],
                        self.simulator.run_simulation(self.vehicle)["time_0_60_sec"])

    def test_unreached_milestone_stays_null(self):
        result = AccelerationSimulator(max_duration_sec=2).run_simulation(self.vehicle)
        self.assertIsNone(result["time_0_100_sec"])
        self.assertFalse(result["reached_100_kmh"])

    def test_no_telemetry_optimization_path(self):
        full = self.simulator.run_simulation(self.vehicle)
        compact = self.simulator.run_simulation(self.vehicle, False)
        for key in full:
            if key != "telemetry":
                self.assertEqual(full[key], compact[key])
        self.assertTrue(all(values == [] for values in compact["telemetry"].values()))

    def test_time_step_convergence(self):
        coarse = AccelerationSimulator(dt=0.05).run_simulation(self.vehicle)
        finer = AccelerationSimulator(dt=0.025).run_simulation(self.vehicle)
        self.assertAlmostEqual(coarse["time_0_100_sec"], finer["time_0_100_sec"], delta=0.5)


class TestFuel(unittest.TestCase):
    def test_reference_economy_and_pressure(self):
        vehicle = sample_vehicle()
        model = FuelConsumptionModel("petrol")
        stock = model.calculate_composite_cycle_economy(vehicle)
        self.assertEqual(stock["combined_km_per_liter"], 18.62)
        self.assertEqual(stock["combined_liters_per_100km"], 5.37)
        vehicle.apply_tuning(tyre_pressure_psi=34)
        self.assertGreater(model.calculate_composite_cycle_economy(vehicle)["combined_km_per_liter"], 18.62)

    def test_diesel_model_and_type_mismatch(self):
        vehicle = sample_vehicle("diesel")
        result = FuelConsumptionModel("diesel").calculate_composite_cycle_economy(vehicle)
        self.assertEqual(result["combined_km_per_liter"], 25.68)
        with self.assertRaises(ValueError):
            FuelConsumptionModel("petrol").calculate_composite_cycle_economy(vehicle)

    def test_infeasible_cruise_is_not_fabricated(self):
        vehicle = sample_vehicle()
        vehicle.engine.stock_curve_points = [(rpm, 1.0) for rpm, _ in vehicle.engine.stock_curve_points]
        result = FuelConsumptionModel().calculate_composite_cycle_economy(vehicle)
        self.assertFalse(result["cycle_feasible"])
        self.assertIsNone(result["combined_km_per_liter"])

    def test_idle_economy_is_undefined(self):
        result = FuelConsumptionModel().calculate_steady_fuel_consumption(sample_vehicle(), 0, 1)
        self.assertIsNone(result["km_per_liter"])
        self.assertGreater(result["fuel_rate_l_per_hour"], 0)

    def test_cruise_below_idle_is_infeasible(self):
        vehicle = sample_vehicle()
        vehicle.transmission.gear_ratios[-1] = 0.05
        result = FuelConsumptionModel().calculate_steady_fuel_consumption(vehicle, 65, vehicle.transmission.num_gears)
        self.assertFalse(result["feasible"])
        self.assertIsNone(result["km_per_liter"])

    def test_low_drivetrain_efficiency_is_not_silently_clamped(self):
        vehicle = sample_vehicle()
        model = FuelConsumptionModel()
        stock = model.calculate_steady_fuel_consumption(vehicle, 65, 4)
        vehicle.transmission.drivetrain_efficiency = 0.45
        lower = model.calculate_steady_fuel_consumption(vehicle, 65, 4)
        self.assertAlmostEqual(lower["power_demand_kw"], stock["power_demand_kw"] * 0.86 / 0.45, delta=0.03)
