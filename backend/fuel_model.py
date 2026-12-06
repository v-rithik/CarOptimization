"""Reference BSFC road-load model; economy estimates are not measured results."""
from backend.physics import (
    positive_number, finite_number, calculate_aerodynamic_drag,
    calculate_rolling_resistance, kmh_to_mps,
)


class FuelConsumptionModel:
    def __init__(self, fuel_type="petrol"):
        if fuel_type not in ("petrol", "diesel"):
            raise ValueError("Unsupported fuel type.")
        self.fuel_type = fuel_type
        self.fuel_density = 835.0 if fuel_type == "diesel" else 740.0
        self.base_bsfc = 225.0 if fuel_type == "diesel" else 275.0

    def calculate_operating_bsfc(self, engine_rpm, engine_load_fraction,
                                 ignition_timing_deg=0.0, fuel_trim_pct=0.0):
        rpm = positive_number(engine_rpm, "engine_rpm")
        load = max(0.08, min(1.0, finite_number(engine_load_fraction, "engine_load_fraction")))
        ignition = finite_number(ignition_timing_deg, "ignition_timing_deg")
        fuel = finite_number(fuel_trim_pct, "fuel_trim_pct")
        load_factor = 1.0 + 0.65 * (1.0 - load) ** 1.7
        rpm_factor = 1.0 + 0.12 * (abs(rpm - 2800.0) / 3000.0) ** 1.8
        ignition_factor = 1.0 - min(0.03, 0.007 * ignition) if ignition > 0 else 1.0 - 0.009 * ignition
        bsfc = self.base_bsfc * load_factor * rpm_factor * ignition_factor * (1.0 + fuel / 100)
        return max(180.0, min(650.0, bsfc))

    def calculate_steady_fuel_consumption(self, vehicle, speed_kmh, gear_number):
        speed = finite_number(speed_kmh, "speed_kmh")
        if speed < 0:
            raise ValueError("speed_kmh cannot be negative.")
        if vehicle.engine.fuel_type != self.fuel_type:
            raise ValueError("Fuel model must match the vehicle fuel type.")
        vehicle.transmission.get_gear_ratio(gear_number)
        if speed <= 1:
            return {"speed_kmh": 0.0, "engine_rpm": vehicle.engine.idle_rpm,
                    "power_demand_kw": 0.2, "engine_load_fraction": 0.05,
                    "fuel_rate_l_per_hour": round(0.65 * vehicle.engine.displacement_cc / 800, 3),
                    "liters_per_100km": None, "km_per_liter": None, "feasible": True}
        mps = kmh_to_mps(speed)
        drag = calculate_aerodynamic_drag(
            mps, vehicle.aerodynamics["drag_coefficient"], vehicle.aerodynamics["frontal_area_m2"])
        rolling = calculate_rolling_resistance(
            vehicle.total_mass_kg, vehicle.resistance["rolling_resistance_coeff"],
            vehicle.wheels["nominal_tyre_pressure_psi"], vehicle.wheels["tyre_pressure_psi"])
        power = max(0.1, (drag + rolling) * mps /
                    vehicle.transmission.drivetrain_efficiency / 1000)
        raw_rpm = vehicle.transmission.calculate_engine_rpm_from_speed(
            mps, gear_number, vehicle.wheels["wheel_radius_m"])
        rpm = max(vehicle.engine.idle_rpm, min(vehicle.engine.redline_rpm, raw_rpm))
        available = vehicle.engine.get_engine_power_kw(rpm)
        feasible = vehicle.engine.idle_rpm <= raw_rpm <= vehicle.engine.redline_rpm and power <= available
        load = min(1.0, power / max(1.0, available))
        bsfc = self.calculate_operating_bsfc(
            rpm, load, vehicle.engine.ignition_timing_deg, vehicle.engine.fuel_trim_pct)
        flow = bsfc * power / self.fuel_density
        consumption = flow / speed * 100
        return {
            "speed_kmh": speed, "engine_rpm": round(rpm),
            "power_demand_kw": round(power, 2), "engine_load_fraction": round(load, 3),
            "bsfc_g_kwh": round(bsfc, 1), "fuel_rate_l_per_hour": round(flow, 2),
            "liters_per_100km": round(consumption, 2) if feasible else None,
            "km_per_liter": round(100 / max(0.01, consumption), 2) if feasible else None,
            "feasible": feasible,
        }

    def calculate_composite_cycle_economy(self, vehicle):
        top = vehicle.transmission.num_gears
        urban = max(1, min(3, top - 1))
        breakdown = {
            "urban_45kmh": self.calculate_steady_fuel_consumption(vehicle, 45, urban),
            "suburban_65kmh": self.calculate_steady_fuel_consumption(vehicle, 65, top),
            "highway_85kmh": self.calculate_steady_fuel_consumption(vehicle, 85, top),
        }
        feasible = all(mode["feasible"] for mode in breakdown.values())
        consumption = None
        if feasible:
            consumption = 1.08 * sum(
                weight * mode["liters_per_100km"]
                for weight, mode in zip((0.35, 0.40, 0.25), breakdown.values()))
        return {
            "combined_km_per_liter": round(100 / max(0.01, consumption), 2) if feasible else None,
            "combined_liters_per_100km": round(consumption, 2) if feasible else None,
            "breakdown": breakdown, "cycle_feasible": feasible,
            "disclaimer": "Modelled steady-state estimates with 8% transient overhead; not a measured driving cycle.",
        }
