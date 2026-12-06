"""Evaluate one vehicle consistently for both simulation and optimization."""
from backend.simulation import AccelerationSimulator
from backend.fuel_model import FuelConsumptionModel


def evaluate_vehicle(vehicle, record_telemetry=True):
    simulation = AccelerationSimulator().run_simulation(vehicle, record_telemetry)
    fuel = FuelConsumptionModel(vehicle.engine.fuel_type).calculate_composite_cycle_economy(vehicle)
    curves = vehicle.engine.get_full_torque_and_power_curve(apply_tuning=True)
    metrics = {key: simulation[key] for key in (
        "time_0_60_sec", "time_0_100_sec", "top_speed_kmh",
        "simulated_top_speed_kmh", "max_acceleration_mps2", "max_acceleration_g",
        "reached_60_kmh", "reached_100_kmh")}
    metrics.update(
        combined_km_per_liter=fuel["combined_km_per_liter"],
        combined_liters_per_100km=fuel["combined_liters_per_100km"],
        cycle_feasible=fuel["cycle_feasible"],
        power_ps=curves["peak_power_ps"], torque_nm=curves["peak_torque_nm"],
        rated_power_ps=round(vehicle.engine.get_engine_power_ps(vehicle.engine.power_rpm), 2),
        simulation_duration_sec=simulation["simulation_duration_sec"],
        termination_reason=simulation["termination_reason"])
    return {"metrics": metrics, "parameters": vehicle.get_tuning_parameters(),
            "telemetry": simulation["telemetry"], "engine_curves": curves,
            "fuel_breakdown": fuel["breakdown"], "fuel_economy": fuel,
            "gearbox_summary": vehicle.transmission.get_gearbox_summary(vehicle.wheels["wheel_radius_m"])}
