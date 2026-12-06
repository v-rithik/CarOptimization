"""SI equations and shared numeric checks for the engineering models."""

import math


AIR_DENSITY_SEA_LEVEL = 1.225
STANDARD_GRAVITY = 9.80665
ROAD_TYRE_FRICTION_COEFF = 0.88


def finite_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")

    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(f"{name} must be a finite number.") from None

    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")

    return number


def positive_number(value, name):
    number = finite_number(value, name)

    if number <= 0:
        raise ValueError(f"{name} must be positive.")

    return number


def integer_number(value, name, minimum=None):
    number = finite_number(value, name)

    if not number.is_integer():
        raise ValueError(f"{name} must be a whole number.")

    if minimum is not None and number < minimum:
        raise ValueError(f"{name} must be at least {minimum}.")

    return int(number)


def calculate_aerodynamic_drag(
    velocity_mps,
    drag_coeff,
    frontal_area_m2,
    air_density=AIR_DENSITY_SEA_LEVEL,
):
    speed = max(0.0, finite_number(velocity_mps, "velocity_mps"))
    cd = positive_number(drag_coeff, "drag_coeff")
    area = positive_number(frontal_area_m2, "frontal_area_m2")
    density = positive_number(air_density, "air_density")

    return 0.5 * density * cd * area * speed ** 2


def calculate_rolling_resistance(
    mass_kg,
    crr_base,
    nominal_pressure_psi=30.0,
    actual_pressure_psi=30.0,
    gravity=STANDARD_GRAVITY,
):
    mass = positive_number(mass_kg, "mass_kg")
    crr = positive_number(crr_base, "crr_base")
    nominal = positive_number(
        nominal_pressure_psi, "nominal_pressure_psi"
    )
    actual = positive_number(
        actual_pressure_psi, "actual_pressure_psi"
    )

    pressure_ratio = max(0.5, min(2.0, nominal / actual))

    return (
        crr
        * math.sqrt(pressure_ratio)
        * mass
        * positive_number(gravity, "gravity")
    )


def calculate_effective_mass(static_mass_kg, total_gear_ratio):
    mass = positive_number(static_mass_kg, "static_mass_kg")
    ratio = positive_number(total_gear_ratio, "total_gear_ratio")

    rotational_factor = max(
        0.04,
        min(0.35, 0.04 + 0.0018 * ratio ** 2),
    )

    return mass * (1.0 + rotational_factor)


def calculate_tractive_limit(
    mass_kg,
    drivetrain,
    friction_coeff=ROAD_TYRE_FRICTION_COEFF,
    gravity=STANDARD_GRAVITY,
):
    fractions = {"FWD": 0.52, "RWD": 0.62, "AWD": 1.0}

    if drivetrain not in fractions:
        raise ValueError("drivetrain must be FWD, RWD, or AWD.")

    return (
        positive_number(mass_kg, "mass_kg")
        * positive_number(gravity, "gravity")
        * positive_number(friction_coeff, "friction_coeff")
        * fractions[drivetrain]
    )


def calculate_net_force(tractive_force, drag_force, rolling_force):
    return (
        finite_number(tractive_force, "tractive_force")
        - finite_number(drag_force, "drag_force")
        - finite_number(rolling_force, "rolling_force")
    )


def calculate_acceleration(net_force, effective_mass_kg):
    return (
        finite_number(net_force, "net_force")
        / positive_number(effective_mass_kg, "effective_mass_kg")
    )


def mps_to_kmh(speed_mps):
    return finite_number(speed_mps, "speed_mps") * 3.6


def kmh_to_mps(speed_kmh):
    return finite_number(speed_kmh, "speed_kmh") / 3.6


def kw_to_ps(power_kw):
    return finite_number(power_kw, "power_kw") * 1.35962


def ps_to_kw(power_ps):
    return finite_number(power_ps, "power_ps") / 1.35962