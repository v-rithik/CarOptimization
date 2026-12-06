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


def validate_vehicle_input(data):
    errors = []
    warnings = []
    normalized = None

    def result():
        valid = not errors
        return {
            "valid": valid,
            "errors": errors,
            "warnings": warnings,
            "data": normalized if valid else None,
        }

    if not isinstance(data, dict):
        errors.append("The request body must be a JSON object.")
        return result()

    for section in SECTIONS:
        if not isinstance(data.get(section), dict):
            errors.append(f"{section} must be a JSON object.")

    notes = data.get("provenance_and_scientific_notes", {})
    if not isinstance(notes, dict):
        errors.append("provenance_and_scientific_notes must be an object.")

    if errors:
        return result()

    # JSON may contain non-finite numbers accepted by Python's decoder.
    stack = [(data, 0)]
    while stack:
        value, depth = stack.pop()
        if depth > 60:
            errors.append("Vehicle data is nested too deeply.")
            return result()
        if isinstance(value, dict):
            stack.extend((item, depth + 1) for item in value.values())
        elif isinstance(value, list):
            stack.extend((item, depth + 1) for item in value)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            try:
                finite = math.isfinite(float(value))
            except (ValueError, OverflowError):
                finite = False
            if not finite:
                errors.append("All numeric values in vehicle data must be finite.")
                return result()

    normalized = copy.deepcopy(data)

    def number(section, field, minimum=None, maximum=None,
               integer=False, strict_minimum=False):
        path = f"{section}.{field}"
        raw = data[section].get(field)

        # Booleans are Python integers, but are not valid specifications.
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            errors.append(f"{path} must be a finite JSON number.")
            return None

        try:
            value = float(raw)
        except (ValueError, TypeError, OverflowError):
            errors.append(f"{path} must be a finite JSON number.")
            return None

        if not math.isfinite(value):
            errors.append(f"{path} must be a finite JSON number.")
            return None

        if integer and not value.is_integer():
            errors.append(f"{path} must be a whole number.")
            return None

        if minimum is not None:
            too_small = (
                value <= minimum if strict_minimum else value < minimum
            )
            if too_small:
                wording = "greater than" if strict_minimum else "at least"
                errors.append(f"{path} must be {wording} {minimum}.")
                return None

        if maximum is not None and value > maximum:
            errors.append(f"{path} must be at most {maximum}.")
            return None

        normalized[section][field] = int(value) if integer else value
        return value

    def text(section, field, choices=None):
        path = f"{section}.{field}"
        raw = data[section].get(field)

        if not isinstance(raw, str) or not raw.strip():
            errors.append(f"{path} must be a non-empty string.")
            return

        value = raw.strip()
        if choices and value not in choices:
            errors.append(f"{path} must be one of: {', '.join(choices)}.")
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

    rpms = (idle, torque_rpm, power_rpm, redline)
    if all(value is not None for value in rpms):
        if not idle < torque_rpm < power_rpm < redline:
            errors.append(
                "Engine RPMs must satisfy: idle < peak torque "
                "< peak power < redline."
            )

    if all(value is not None for value in rpms) and redline - idle <= 200:
        errors.append("Redline must exceed idle by more than 200 RPM for the shift model.")
    if "base_shift_rpm" in data["transmission"]:
        base = number("transmission", "base_shift_rpm", 1, 18000, integer=True)
        if base is not None and idle is not None and base <= idle:
            errors.append("Base shift RPM must exceed idle RPM.")

    gear_count = number("transmission", "num_gears", 1, 10,
                        integer=True)
    number("transmission", "final_drive", 0.1, 20)
    number("transmission", "drivetrain_efficiency", 0.40, 0.98,
           strict_minimum=True)
    text("transmission", "drivetrain", ("FWD", "RWD", "AWD"))

    ratios = data["transmission"].get("gear_ratios")
    if not isinstance(ratios, list) or not ratios:
        errors.append(
            "transmission.gear_ratios must be a non-empty list."
        )
    else:
        if gear_count is not None and len(ratios) != gear_count:
            errors.append(
                "transmission.num_gears must match the number "
                "of gear ratios."
            )

        for index, ratio in enumerate(ratios, start=1):
            if (
                isinstance(ratio, bool)
                or not isinstance(ratio, (int, float))
                or not math.isfinite(ratio)
                or not 0.05 <= ratio <= 20
            ):
                errors.append(
                    f"Gear {index} ratio must be a finite number between 0.05 and 20."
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
            errors.append(
                "wheels.wheel_radius_m does not match the tyre "
                f"dimensions; expected {radius} m."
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
            errors.append(
                "engine.torque_curve_points needs at least three points."
            )
        else:
            for point in points:
                valid_point = (
                    isinstance(point, list)
                    and len(point) == 2
                    and all(
                        isinstance(value, (int, float))
                        and not isinstance(value, bool)
                        and math.isfinite(value)
                        for value in point
                    )
                )

                if not valid_point:
                    errors.append(
                        "Each torque point must contain finite RPM "
                        "and torque numbers."
                    )
                    continue

                rpm, torque = point
                if not float(rpm).is_integer() or rpm <= 0 or torque <= 0:
                    errors.append(
                        "Torque-point RPM must be a positive whole number "
                        "and torque must be positive."
                    )
                    continue

                if idle is not None and redline is not None:
                    if not idle <= rpm <= redline:
                        errors.append(
                            "Torque-point RPM must be between idle "
                            "and redline."
                        )
                        continue

                clean_points.append([int(rpm), float(torque)])

            if len({point[0] for point in clean_points}) != len(clean_points):
                errors.append("Torque-point RPM values must be unique.")

            normalized["engine"]["torque_curve_points"] = sorted(
                clean_points, key=lambda point: point[0]
            )

    if mass is not None and not 200 <= mass <= 10000:
        warnings.append("Vehicle mass is unusual for a passenger vehicle.")

    if pressure is not None and not 20 <= pressure <= 50:
        warnings.append(
            "Tyre pressure is outside the dashboard's usual passenger-car "
            "range. Verify the vehicle's tyre specifications."
        )

    return result()