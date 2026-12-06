"""Validate tuning controls and objective settings before expensive work."""
from backend.physics import finite_number, integer_number


TUNING_BOUNDS = {
    "ignition_timing_deg": (-4.0, 6.0),
    "fuel_trim_pct": (-8.0, 10.0),
    "final_drive_multiplier": (0.8, 1.2),
    "shift_rpm_delta": (-1000, 1000),
    "tyre_pressure_psi": (20.0, 50.0),
}


class TuningValidationError(ValueError):
    """ValueError carrying structured per-field tuning validation errors."""

    def __init__(self, errors, field_errors):
        super().__init__("; ".join(errors))
        self.errors = errors
        self.field_errors = field_errors


def bounded(value, name, minimum, maximum, integer=False):
    number = integer_number(value, name) if integer else finite_number(value, name)
    if not minimum <= number <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}.")
    return number


def validate_tuning_fields(raw, vehicle=None):
    """Validate tuning controls, collecting all field-level errors without short-circuiting."""
    errors = []
    field_errors = {}
    if not isinstance(raw, dict):
        return None, ["tuning must be a JSON object."], {}

    unknown = set(raw) - set(TUNING_BOUNDS)
    if unknown:
        errors.append("Unknown tuning parameters: " + ", ".join(sorted(unknown)))

    defaults = {
        "ignition_timing_deg": 0.0,
        "fuel_trim_pct": 0.0,
        "final_drive_multiplier": 1.0,
        "shift_rpm_delta": 0,
        "tyre_pressure_psi": vehicle.wheels["nominal_tyre_pressure_psi"] if vehicle else 30.0,
    }
    for name, value in raw.items():
        if name not in TUNING_BOUNDS:
            continue
        minimum, maximum = TUNING_BOUNDS[name]
        try:
            defaults[name] = bounded(value, name, minimum, maximum, integer=(name == "shift_rpm_delta"))
        except ValueError as error:
            msg = str(error)
            errors.append(msg)
            field_errors[f"tuning.{name}"] = f"Must be between {minimum} and {maximum}." if "between" in msg else msg

    if vehicle is not None and "tuning.shift_rpm_delta" not in field_errors:
        threshold = min(vehicle.transmission.base_shift_rpm + defaults["shift_rpm_delta"],
                        vehicle.engine.redline_rpm - 50)
        if threshold <= vehicle.engine.idle_rpm:
            msg = "The effective shift threshold must exceed idle RPM."
            errors.append(msg)
            field_errors["tuning.shift_rpm_delta"] = (
                f"Effective shift RPM ({threshold}) must exceed idle RPM ({vehicle.engine.idle_rpm})."
            )

    return (defaults if not errors else None), errors, field_errors


def validate_tuning(raw, vehicle):
    validated, errors, field_errors = validate_tuning_fields(raw, vehicle)
    if errors:
        raise TuningValidationError(errors, field_errors)
    return validated


def validate_optimization_settings(raw):
    stage = integer_number(raw.get("stage", 1), "stage")
    if stage not in (1, 2):
        raise ValueError("stage must be 1 or 2.")
    objective = raw.get("objective", "performance")
    if objective not in ("performance", "efficiency", "balanced"):
        raise ValueError("objective must be performance, efficiency, or balanced.")
    perf = bounded(raw.get("perf_weight", 0.5), "perf_weight", 0, 1)
    eff = bounded(raw.get("eff_weight", 0.5), "eff_weight", 0, 1)
    if perf + eff <= 0:
        raise ValueError("At least one objective weight must be positive.")
    return {
        "stage": stage, "objective": objective,
        "perf_weight": perf / (perf + eff), "eff_weight": eff / (perf + eff),
        "max_fuel_loss_pct": bounded(raw.get("max_fuel_loss_pct", 10), "max_fuel_loss_pct", 0, 25),
        "max_perf_loss_pct": bounded(raw.get("max_perf_loss_pct", 15), "max_perf_loss_pct", 0, 30),
    }
