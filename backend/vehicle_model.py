"""Compose validated specifications; keep stock data separate from tuning."""
import copy
from backend.engine import Engine
from backend.transmission import Transmission
from backend.physics import positive_number
from backend.validation import validate_vehicle_input


class Vehicle:
    def __init__(self, data):
        checked = validate_vehicle_input(data)
        if not checked["valid"]:
            raise ValueError("; ".join(checked["errors"]))
        self._spec = checked["data"]
        meta, engine, transmission = (
            self._spec["vehicle"], self._spec["engine"], self._spec["transmission"])
        self.manufacturer, self.model = meta["manufacturer"], meta["model"]
        self.year = meta["year"]
        self.curb_mass_kg, self.driver_mass_kg = meta["mass_kg"], meta["driver_mass_kg"]
        self.engine = Engine(
            displacement_cc=engine["displacement_cc"], cylinders=engine["cylinders"],
            fuel_type=engine["fuel_type"], aspiration=engine["aspiration"],
            stock_power_ps=engine["stock_power_ps"], power_rpm=engine["power_rpm"],
            peak_torque_nm=engine["peak_torque_nm"], peak_torque_rpm=engine["peak_torque_rpm"],
            idle_rpm=engine["idle_rpm"], redline_rpm=engine["redline_rpm"],
            custom_curve_points=engine.get("torque_curve_points"))
        base_shift = min(self.engine.redline_rpm - 150, self.engine.power_rpm + 300)
        self.transmission = Transmission(
            num_gears=transmission["num_gears"], gear_ratios=transmission["gear_ratios"],
            final_drive=transmission["final_drive"], drivetrain=transmission["drivetrain"],
            drivetrain_efficiency=transmission["drivetrain_efficiency"],
            base_shift_rpm=transmission.get("base_shift_rpm", base_shift),
            redline_rpm=self.engine.redline_rpm)
        self.wheels = copy.deepcopy(self._spec["wheels"])
        self.wheels["nominal_tyre_pressure_psi"] = self.wheels["tyre_pressure_psi"]
        self.aerodynamics = copy.deepcopy(self._spec["aerodynamics"])
        self.resistance = copy.deepcopy(self._spec["resistance"])
        self.provenance = copy.deepcopy(self._spec.get("provenance_and_scientific_notes", {}))

    @property
    def name(self):
        return f"{self.manufacturer} {self.model}".strip()

    @property
    def total_mass_kg(self):
        return self.curb_mass_kg + self.driver_mass_kg

    @classmethod
    def from_dict(cls, data):
        return cls(data)

    def clone(self):
        return copy.deepcopy(self)

    def apply_tuning(self, ignition_timing_deg=0.0, fuel_trim_pct=0.0,
                     final_drive_multiplier=1.0, shift_rpm_delta=0,
                     tyre_pressure_psi=None):
        pressure = self.wheels["tyre_pressure_psi"] if tyre_pressure_psi is None else positive_number(
            tyre_pressure_psi, "tyre_pressure_psi")
        # Commit only after the entire tuning package has passed checks.
        engine, transmission = copy.deepcopy(self.engine), copy.deepcopy(self.transmission)
        engine.set_tuning_parameters(ignition_timing_deg, fuel_trim_pct)
        transmission.set_tuning_parameters(final_drive_multiplier, shift_rpm_delta)
        self.engine, self.transmission = engine, transmission
        self.wheels["tyre_pressure_psi"] = pressure

    def reset_tuning(self):
        self.apply_tuning(tyre_pressure_psi=self.wheels["nominal_tyre_pressure_psi"])

    def get_tuning_parameters(self):
        return {
            "ignition_timing_deg": self.engine.ignition_timing_deg,
            "fuel_trim_pct": self.engine.fuel_trim_pct,
            "final_drive_multiplier": self.transmission.final_drive_multiplier,
            "effective_final_drive": round(self.transmission.effective_final_drive, 4),
            "shift_rpm_delta": self.transmission.shift_rpm_delta,
            "effective_shift_rpm": self.transmission.effective_shift_rpm,
            "tyre_pressure_psi": self.wheels["tyre_pressure_psi"],
        }

    def to_dict(self):
        """Export stock specifications, preserving description and provenance."""
        data = copy.deepcopy(self._spec)
        data["vehicle"].update(
            manufacturer=self.manufacturer, model=self.model, year=self.year,
            mass_kg=self.curb_mass_kg, driver_mass_kg=self.driver_mass_kg)
        data["transmission"].update(
            num_gears=self.transmission.num_gears,
            gear_ratios=list(self.transmission.gear_ratios),
            final_drive=self.transmission.base_final_drive,
            drivetrain=self.transmission.drivetrain,
            drivetrain_efficiency=self.transmission.drivetrain_efficiency,
            base_shift_rpm=self.transmission.base_shift_rpm)
        data["wheels"] = copy.deepcopy(self.wheels)
        data["wheels"]["tyre_pressure_psi"] = data["wheels"].pop("nominal_tyre_pressure_psi")
        data["aerodynamics"] = copy.deepcopy(self.aerodynamics)
        data["resistance"] = copy.deepcopy(self.resistance)
        data["provenance_and_scientific_notes"] = copy.deepcopy(self.provenance)
        return data
