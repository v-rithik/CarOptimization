"""Validate and normalize vehicle specifications before calculations."""

import copy
import math


SECTIONS = (
    "vehicle",
    "engine",
    "transmission",
    "wheels",
    "aerodynamics",
    "resistance",
)


def _is_finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except (ValueError, TypeError, OverflowError):
        return False


def validate_vehicle_input(data):
    errors = []
    field_errors = {}
    warnings = []
    normalized = None

    def add_error(path, reason, message=None):
        text_msg = message or (f"{path}: {reason}" if path else reason)
        if text_msg not in errors:
            errors.append(text_msg)
        if path:
            existing = field_errors.get(path)
            if not existing:
                field_errors[path] = reason
            elif reason not in existing:
                field_errors[path] = f"{existing} {reason}"

    def result():
        valid = not errors
        return {
            "valid": valid,
            "errors": errors,
            "field_errors": field_errors if not valid else {},
            "warnings": warnings,
            "data": normalized if valid else None,
        }

    if not isinstance(data, dict):
        add_error(None, "The request body must be a JSON object.")
        return result()

    for section in SECTIONS:
        if not isinstance(data.get(section), dict):
            add_error(section, f"{section} must be a JSON object.")

    notes = data.get("provenance_and_scientific_notes", {})
    if not isinstance(notes, dict):
        add_error("provenance_and_scientific_notes", "provenance_and_scientific_notes must be an object.")

    if errors:
        return result()

    # JSON may contain non-finite numbers accepted by Python's decoder.
    nonfinite_paths = []
    stack = [(data, 0, "")]
    while stack:
        value, depth, path = stack.pop()
        if depth > 60:
            add_error(None, "Vehicle data is nested too deeply.")
            return result()
        if isinstance(value, dict):
            for key, item in value.items():
                child_path = f"{path}.{key}" if path else str(key)
                stack.append((item, depth + 1, child_path))
        elif isinstance(value, list):
            for index, item in enumerate(value):
                child_path = f"{path}.{index}" if path else str(index)
                stack.append((item, depth + 1, child_path))
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            try:
                finite = math.isfinite(float(value))
            except (ValueError, OverflowError):
                finite = False
            if not finite and path:
                nonfinite_paths.append(path)

    normalized = copy.deepcopy(data)

    def number(section, field, minimum=None, maximum=None,
               integer=False, strict_minimum=False):
        path = f"{section}.{field}"
        raw = data[section].get(field)

        # Booleans are Python integers, but are not valid specifications.
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            add_error(path, "Must be a finite JSON number.", f"{path} must be a finite JSON number.")
            return None

        try:
            value = float(raw)
        except (ValueError, TypeError, OverflowError):
            add_error(path, "Must be a finite JSON number.", f"{path} must be a finite JSON number.")
            return None

        if not math.isfinite(value):
            add_error(path, "Must be a finite JSON number.", f"{path} must be a finite JSON number.")
            return None

        if integer and not value.is_integer():
            add_error(path, "Must be a whole number.", f"{path} must be a whole number.")
            return None

        if minimum is not None:
            too_small = (
                value <= minimum if strict_minimum else value < minimum
            )
            if too_small:
                wording = "greater than" if strict_minimum else "at least"
                add_error(path, f"Must be {wording} {minimum}.", f"{path} must be {wording} {minimum}.")
                return None

        if maximum is not None and value > maximum:
            add_error(path, f"Must be at most {maximum}.", f"{path} must be at most {maximum}.")
            return None

        normalized[section][field] = int(value) if integer else value
        return value

    def text(section, field, choices=None):
        path = f"{section}.{field}"
        raw = data[section].get(field)

        if not isinstance(raw, str) or not raw.strip():
            add_error(path, "Must be a non-empty string.", f"{path} must be a non-empty string.")
            return

        value = raw.strip()
        if choices and value not in choices:
            allowed = ", ".join(choices)
            add_error(path, f"Must be one of: {allowed}.", f"{path} must be one of: {allowed}.")
            return

        normalized[section][field] = value

    text("vehicle", "manufacturer")
    text("vehicle", "model")
    number("vehicle", "year", 1886, 2100, integer=True)
    mass = number("vehicle", "mass_kg", 0, 1000000, strict_minimum=True)
    number("vehicle", "driver_mass_kg", 0, 100000)

    number("engine", "displacement_cc", 0, 12000, strict_minimum=True)
    number("engine", "cylinders", 1, 16, integer=True)
    text("engine", "fuel_type", ("petrol", "diesel"))
    text("engine", "aspiration",
         ("naturally_aspirated", "turbocharged"))
    number("engine", "stock_power_ps", 0, 2000, strict_minimum=True)
    number("engine", "peak_torque_nm", 0, 3000, strict_minimum=True)

    idle = number("engine", "idle_rpm", 400, 18000,
                  integer=True, strict_minimum=True)
    torque_rpm = number("engine", "peak_torque_rpm", 1, 18000,
                        integer=True)
    power_rpm = number("engine", "power_rpm", 1, 18000,
                       integer=True)
    redline = number("engine", "redline_rpm", 1, 18000,
                     integer=True)

    if idle is not None and torque_rpm is not None and torque_rpm <= idle:
        add_error(
            "engine.peak_torque_rpm",
            f"Must be greater than Idle RPM ({int(idle)}).",
        )
    if torque_rpm is not None and power_rpm is not None and power_rpm <= torque_rpm:
        add_error(
            "engine.power_rpm",
            f"Must be greater than Peak Torque RPM ({int(torque_rpm)}).",
        )
    if power_rpm is not None and redline is not None and redline <= power_rpm:
        add_error(
            "engine.redline_rpm",
            f"Must be greater than Rated Power RPM ({int(power_rpm)}).",
        )
    if idle is not None and redline is not None and redline - idle <= 200:
        add_error(
            "engine.redline_rpm",
            f"Must exceed Idle RPM ({int(idle)}) by more than 200 RPM for the shift model.",
        )

    if "base_shift_rpm" in data["transmission"]:
        base = number("transmission", "base_shift_rpm", 1, 18000, integer=True)
        if base is not None and idle is not None and base <= idle:
            add_error(
                "transmission.base_shift_rpm",
                f"Must exceed Idle RPM ({int(idle)}).",
            )

    if "type" in data["transmission"]:
        text("transmission", "type", ("manual", "automatic"))

    gear_count = number("transmission", "num_gears", 1, 10,
                        integer=True)
    number("transmission", "final_drive", 0.1, 20)
    number("transmission", "drivetrain_efficiency", 0.40, 0.98,
           strict_minimum=True)
    text("transmission", "drivetrain", ("FWD", "RWD", "AWD"))

    ratios = data["transmission"].get("gear_ratios")
    if not isinstance(ratios, list) or not ratios:
        add_error(
            "transmission.gear_ratios",
            "Must be a non-empty list.",
            "transmission.gear_ratios must be a non-empty list.",
        )
    else:
        if gear_count is not None and len(ratios) != gear_count:
            add_error(
                "transmission.num_gears",
                f"Must match the number of gear ratios ({len(ratios)}).",
                "transmission.num_gears must match the number of gear ratios.",
            )

        for index, ratio in enumerate(ratios):
            gear_number = index + 1
            if (
                not _is_finite_number(ratio)
                or not 0.05 <= float(ratio) <= 20
            ):
                add_error(
                    f"transmission.gear_ratios.{index}",
                    "Must be a finite number between 0.05 and 20.",
                    f"Gear {gear_number} ratio must be a finite number between 0.05 and 20.",
                )

    width = number("wheels", "tyre_width_mm", 50, 450,
                   strict_minimum=True)
    aspect = number("wheels", "aspect_ratio", 20, 120,
                    strict_minimum=True)
    rim = number("wheels", "rim_diameter_in", 8, 30,
                 strict_minimum=True)
    pressure = number("wheels", "tyre_pressure_psi", 0,
                      strict_minimum=True)

    supplied_radius = None
    if "wheel_radius_m" in data["wheels"]:
        supplied_radius = number(
            "wheels", "wheel_radius_m", 0, strict_minimum=True
        )

    if all(value is not None for value in (width, aspect, rim)):
        radius = round(
            rim * 0.0254 / 2 + width * aspect / 100 / 1000,
            4,
        )

        if supplied_radius is not None and not math.isclose(
            supplied_radius, radius, rel_tol=0, abs_tol=0.0001
        ):
            add_error(
                "wheels.wheel_radius_m",
                f"Does not match tyre dimensions; expected {radius} m.",
                f"wheels.wheel_radius_m does not match the tyre dimensions; expected {radius} m.",
            )

        normalized["wheels"]["wheel_radius_m"] = radius

    number("aerodynamics", "drag_coefficient", 0.10, 1.50,
           strict_minimum=True)
    number("aerodynamics", "frontal_area_m2", 0.5, 8.0,
           strict_minimum=True)
    number("resistance", "rolling_resistance_coeff", 0.002, 0.10,
           strict_minimum=True)

    # Optional measured torque points: [[rpm, torque_nm], ...].
    points = data["engine"].get("torque_curve_points")
    if points is not None:
        clean_points = []

        if not isinstance(points, list) or len(points) < 3:
            add_error(
                "engine.torque_curve_points",
                "Needs at least three [RPM, torque_nm] points.",
                "engine.torque_curve_points needs at least three points.",
            )
        else:
            for point in points:
                valid_point = (
                    isinstance(point, list)
                    and len(point) == 2
                    and all(_is_finite_number(value) for value in point)
                )

                if not valid_point:
                    add_error(
                        "engine.torque_curve_points",
                        "Each torque point must contain finite RPM and torque numbers.",
                        "Each torque point must contain finite RPM and torque numbers.",
                    )
                    continue

                rpm, torque = point
                if not float(rpm).is_integer() or rpm <= 0 or torque <= 0:
                    add_error(
                        "engine.torque_curve_points",
                        "Torque-point RPM must be a positive whole number and torque must be positive.",
                        "Torque-point RPM must be a positive whole number and torque must be positive.",
                    )
                    continue

                if idle is not None and redline is not None:
                    if not idle <= rpm <= redline:
                        add_error(
                            "engine.torque_curve_points",
                            f"Torque-point RPM must be between idle ({int(idle)}) and redline ({int(redline)}).",
                            "Torque-point RPM must be between idle and redline.",
                        )
                        continue

                clean_points.append([int(rpm), float(torque)])

            if len({point[0] for point in clean_points}) != len(clean_points):
                add_error(
                    "engine.torque_curve_points",
                    "Torque-point RPM values must be unique.",
                    "Torque-point RPM values must be unique.",
                )

            normalized["engine"]["torque_curve_points"] = sorted(
                clean_points, key=lambda point: point[0]
            )

    for nf_path in nonfinite_paths:
        if nf_path not in field_errors and not nf_path.startswith("engine.torque_curve_points."):
            add_error(nf_path, "Must be a finite JSON number.", f"{nf_path} must be a finite JSON number.")

    if mass is not None and not 200 <= mass <= 10000:
        warnings.append("Vehicle mass is unusual for a passenger vehicle.")

    if pressure is not None and not 20 <= pressure <= 50:
        warnings.append(
            "Tyre pressure is outside the dashboard's usual passenger-car "
            "range. Verify the vehicle's tyre specifications."
        )

    return result()