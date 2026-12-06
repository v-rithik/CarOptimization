"""Standing-start longitudinal simulation; all internal units are SI."""
from backend.physics import (
    calculate_aerodynamic_drag, calculate_rolling_resistance, calculate_effective_mass,
    calculate_tractive_limit, calculate_net_force, calculate_acceleration,
    mps_to_kmh, kmh_to_mps, positive_number, STANDARD_GRAVITY,
)


class AccelerationSimulator:
    def __init__(self, dt=0.05, max_duration_sec=65.0):
        self.dt = positive_number(dt, "dt")
        self.max_duration_sec = positive_number(max_duration_sec, "max_duration_sec")
        if self.dt > 0.2 or self.dt < 0.001:
            raise ValueError("dt must be between 0.001 and 0.2 seconds.")

    def run_simulation(self, vehicle, record_telemetry=True):
        engine, gearbox = vehicle.engine, vehicle.transmission
        mass, radius = vehicle.total_mass_kg, vehicle.wheels["wheel_radius_m"]
        rolling = calculate_rolling_resistance(
            mass, vehicle.resistance["rolling_resistance_coeff"],
            vehicle.wheels["nominal_tyre_pressure_psi"], vehicle.wheels["tyre_pressure_psi"])
        traction = calculate_tractive_limit(mass, gearbox.drivetrain)
        top_gear_limit = gearbox.calculate_speed_from_engine_rpm(
            engine.redline_rpm, gearbox.num_gears, radius)
        launch_rpm = max(engine.idle_rpm + 500, min(2400, engine.peak_torque_rpm - 400))
        launch_rpm = min(launch_rpm, engine.redline_rpm)
        t, speed, distance, peak_acceleration, peak_speed = 0.0, 0.0, 0.0, 0.0, 0.0
        gear, shifting, shift_timer, clutch_locked = 1, False, 0.0, False
        milestones = {60: None, 100: None}
        telemetry = {name: [] for name in (
            "time_sec", "speed_kmh", "rpm", "gear", "acceleration_mps2", "distance_m",
            "engine_torque_nm", "engine_power_kw", "drive_force_n", "drag_force_n")}
        reason = "duration_limit"
        step = 0
        while t <= self.max_duration_sec + 1e-9:
            raw_rpm = gearbox.calculate_engine_rpm_from_speed(speed, gear, radius)
            if gear == 1 and not clutch_locked:
                rpm = max(launch_rpm, raw_rpm)
                clutch_locked = raw_rpm >= launch_rpm
            else:
                rpm = max(engine.idle_rpm, min(engine.redline_rpm, raw_rpm))
            if shifting:
                shift_timer += self.dt
                if shift_timer + 1e-9 >= gearbox.shift_delay_sec:
                    shifting, shift_timer = False, 0.0
                    gear += 1
                    raw_rpm = gearbox.calculate_engine_rpm_from_speed(speed, gear, radius)
                    rpm = max(engine.idle_rpm, min(engine.redline_rpm, raw_rpm))
            elif gearbox.should_upshift(rpm, gear):
                shifting, shift_timer = True, 0.0

            torque = engine.get_engine_torque(rpm)
            wheel_force = gearbox.calculate_wheel_force(
                gearbox.calculate_wheel_torque(torque, gear), radius)
            drive = 0.0 if shifting or raw_rpm >= engine.redline_rpm else min(wheel_force, traction)
            drag = calculate_aerodynamic_drag(
                speed, vehicle.aerodynamics["drag_coefficient"], vehicle.aerodynamics["frontal_area_m2"])
            acceleration = calculate_acceleration(
                calculate_net_force(drive, drag, rolling),
                calculate_effective_mass(mass, gearbox.get_total_ratio(gear)))
            if speed <= 0 and acceleration < 0:
                acceleration = 0.0
            peak_acceleration = max(peak_acceleration, acceleration)

            if record_telemetry and (step % 2 == 0):
                values = (round(t, 2), round(mps_to_kmh(speed), 2),
                          round(min(rpm, engine.redline_rpm)), gear,
                          round(acceleration, 3), round(distance, 2), round(torque, 2),
                          round(engine.get_engine_power_kw(rpm), 3),
                          round(drive, 2), round(drag, 2))
                for key, value in zip(telemetry, values):
                    telemetry[key].append(value)
            if milestones[100] is not None and t >= milestones[100] + 1.0:
                reason = "target_reached"
                break
            if gear == gearbox.num_gears and not shifting and speed > 10 and abs(acceleration) < 0.01:
                reason = "equilibrium"
                break
            if t > 5 and speed < 0.01 and acceleration <= 0:
                reason = "stalled"
                break
            if t + self.dt > self.max_duration_sec + 1e-9:
                break
            next_speed = max(0.0, speed + acceleration * self.dt)
            if gear == gearbox.num_gears:
                next_speed = min(next_speed, top_gear_limit)
            for target in milestones:
                target_mps = kmh_to_mps(target)
                if milestones[target] is None and speed < target_mps <= next_speed:
                    fraction = (target_mps - speed) / (next_speed - speed)
                    milestones[target] = round(t + fraction * self.dt, 2)
            # Preserve reference velocity integration and updated-speed distance integration.
            distance += next_speed * self.dt
            speed = next_speed
            peak_speed = max(peak_speed, speed)
            t += self.dt
            step += 1

        terminal_speed = self.calculate_analytical_top_speed(vehicle)
        return {
            "time_0_60_sec": milestones[60], "time_0_100_sec": milestones[100],
            "reached_60_kmh": milestones[60] is not None,
            "reached_100_kmh": milestones[100] is not None,
            "max_acceleration_mps2": round(peak_acceleration, 3),
            "max_acceleration_g": round(peak_acceleration / STANDARD_GRAVITY, 3),
            "top_speed_kmh": round(terminal_speed, 1),
            "analytical_top_speed_kmh": round(terminal_speed, 1),
            "simulated_top_speed_kmh": round(mps_to_kmh(peak_speed), 1),
            "simulation_duration_sec": round(t, 2), "termination_reason": reason,
            "telemetry": telemetry,
        }

    def calculate_analytical_top_speed(self, vehicle):
        """Top-gear force equilibrium, bounded by redline; separate from timed run."""
        engine, gearbox = vehicle.engine, vehicle.transmission
        radius, mass = vehicle.wheels["wheel_radius_m"], vehicle.total_mass_kg
        gear = gearbox.num_gears
        ceiling = gearbox.calculate_speed_from_engine_rpm(engine.redline_rpm, gear, radius)
        rolling = calculate_rolling_resistance(
            mass, vehicle.resistance["rolling_resistance_coeff"],
            vehicle.wheels["nominal_tyre_pressure_psi"], vehicle.wheels["tyre_pressure_psi"])
        traction = calculate_tractive_limit(mass, gearbox.drivetrain)

        def net_force(speed):
            rpm = gearbox.calculate_engine_rpm_from_speed(speed, gear, radius)
            drive = min(traction, gearbox.calculate_wheel_force(
                gearbox.calculate_wheel_torque(engine.get_engine_torque(rpm), gear), radius))
            drag = calculate_aerodynamic_drag(
                speed, vehicle.aerodynamics["drag_coefficient"], vehicle.aerodynamics["frontal_area_m2"])
            return drive - drag - rolling

        if net_force(ceiling) >= 0:
            return mps_to_kmh(ceiling)
        # Locate the last positive-force interval, including engine-curve anchors.
        samples = {ceiling * index / 50 for index in range(51)}
        samples.update(gearbox.calculate_speed_from_engine_rpm(rpm, gear, radius)
                       for rpm, _ in engine.stock_curve_points)
        positives = [speed for speed in sorted(samples) if net_force(speed) > 0]
        if not positives:
            return 0.0
        low = max(positives)
        high = min(speed for speed in sorted(samples) if speed > low)
        for _ in range(35):
            middle = (low + high) / 2
            if net_force(middle) > 0:
                low = middle
            else:
                high = middle
        return mps_to_kmh((low + high) / 2)
