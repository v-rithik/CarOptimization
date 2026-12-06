"""Gearing, wheel torque, speed/RPM conversion, and shift thresholds."""
import math
from backend.physics import finite_number, positive_number, integer_number, mps_to_kmh


class Transmission:
    def __init__(self, num_gears, gear_ratios, final_drive, drivetrain="RWD",
                 drivetrain_efficiency=0.86, base_shift_rpm=5200,
                 shift_delay_sec=0.25, redline_rpm=5500):
        self.num_gears = integer_number(num_gears, "num_gears", 1)
        if not isinstance(gear_ratios, (list, tuple)) or len(gear_ratios) != self.num_gears:
            raise ValueError("num_gears must match the gear ratio count.")
        self.gear_ratios = [positive_number(r, "gear ratio") for r in gear_ratios]
        self.base_final_drive = positive_number(final_drive, "final_drive")
        if drivetrain not in ("FWD", "RWD", "AWD"):
            raise ValueError("drivetrain must be FWD, RWD, or AWD.")
        self.drivetrain = drivetrain
        self.drivetrain_efficiency = positive_number(drivetrain_efficiency, "drivetrain_efficiency")
        if not 0.40 < self.drivetrain_efficiency <= 0.98:
            raise ValueError("Drivetrain efficiency must be above 0.40 and at most 0.98.")
        self.base_shift_rpm = integer_number(base_shift_rpm, "base_shift_rpm", 1)
        self.redline_rpm = integer_number(redline_rpm, "redline_rpm", 51)
        self.shift_delay_sec = positive_number(shift_delay_sec, "shift_delay_sec")
        self.final_drive_multiplier = 1.0
        self.shift_rpm_delta = 0

    def set_tuning_parameters(self, final_drive_multiplier, shift_rpm_delta):
        multiplier = positive_number(final_drive_multiplier, "final_drive_multiplier")
        delta = integer_number(shift_rpm_delta, "shift_rpm_delta")
        if self.base_shift_rpm + delta <= 0:
            raise ValueError("The requested shift RPM must be positive.")
        self.final_drive_multiplier, self.shift_rpm_delta = multiplier, delta

    @property
    def effective_final_drive(self):
        return self.base_final_drive * self.final_drive_multiplier

    @property
    def effective_shift_rpm(self):
        return min(self.base_shift_rpm + self.shift_rpm_delta, self.redline_rpm - 50)

    def get_gear_ratio(self, gear_number):
        gear = integer_number(gear_number, "gear_number")
        if not 1 <= gear <= self.num_gears:
            raise ValueError(f"gear_number must be between 1 and {self.num_gears}.")
        return self.gear_ratios[gear - 1]

    def get_total_ratio(self, gear_number):
        return self.get_gear_ratio(gear_number) * self.effective_final_drive

    def calculate_wheel_torque(self, engine_torque_nm, gear_number):
        return (finite_number(engine_torque_nm, "engine_torque_nm")
                * self.get_total_ratio(gear_number) * self.drivetrain_efficiency)

    def calculate_wheel_force(self, wheel_torque_nm, wheel_radius_m):
        return finite_number(wheel_torque_nm, "wheel_torque_nm") / positive_number(
            wheel_radius_m, "wheel_radius_m")

    def calculate_engine_rpm_from_speed(self, speed_mps, gear_number, wheel_radius_m):
        radius = positive_number(wheel_radius_m, "wheel_radius_m")
        wheel_rpm = finite_number(speed_mps, "speed_mps") * 60 / (2 * math.pi * radius)
        return wheel_rpm * self.get_total_ratio(gear_number)

    def calculate_speed_from_engine_rpm(self, engine_rpm, gear_number, wheel_radius_m):
        radius = positive_number(wheel_radius_m, "wheel_radius_m")
        return (finite_number(engine_rpm, "engine_rpm") / self.get_total_ratio(gear_number)
                * 2 * math.pi * radius / 60)

    def should_upshift(self, current_rpm, current_gear):
        self.get_gear_ratio(current_gear)
        rpm = finite_number(current_rpm, "current_rpm")
        return current_gear < self.num_gears and rpm >= self.effective_shift_rpm

    def get_gearbox_summary(self, wheel_radius_m):
        return [{
            "gear": gear, "gear_ratio": self.get_gear_ratio(gear),
            "total_ratio": round(self.get_total_ratio(gear), 3),
            "speed_at_1000rpm_kmh": round(mps_to_kmh(
                self.calculate_speed_from_engine_rpm(1000, gear, wheel_radius_m)), 2),
            "speed_at_redline_kmh": round(mps_to_kmh(
                self.calculate_speed_from_engine_rpm(self.redline_rpm, gear, wheel_radius_m)), 2),
        } for gear in range(1, self.num_gears + 1)]
