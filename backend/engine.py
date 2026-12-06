"""Deterministic torque curves, power, and reference tuning response."""

from bisect import bisect_right

from backend.physics import (
    finite_number,
    positive_number,
    integer_number,
    ps_to_kw,
    kw_to_ps,
)


class Engine:
    def __init__(
        self,
        displacement_cc,
        cylinders,
        fuel_type,
        aspiration,
        stock_power_ps,
        power_rpm,
        peak_torque_nm,
        peak_torque_rpm,
        idle_rpm=850,
        redline_rpm=5500,
        custom_curve_points=None,
    ):
        self.displacement_cc = positive_number(
            displacement_cc, "displacement_cc"
        )
        self.cylinders = integer_number(cylinders, "cylinders", 1)
        self.fuel_type = fuel_type
        self.aspiration = aspiration
        self.stock_power_ps = positive_number(
            stock_power_ps, "stock_power_ps"
        )
        self.power_rpm = integer_number(power_rpm, "power_rpm", 1)
        self.peak_torque_nm = positive_number(
            peak_torque_nm, "peak_torque_nm"
        )
        self.peak_torque_rpm = integer_number(
            peak_torque_rpm, "peak_torque_rpm", 1
        )
        self.idle_rpm = integer_number(idle_rpm, "idle_rpm", 401)
        self.redline_rpm = integer_number(
            redline_rpm, "redline_rpm", 1
        )

        if not (
            self.idle_rpm
            < self.peak_torque_rpm
            < self.power_rpm
            < self.redline_rpm
        ):
            raise ValueError(
                "Engine RPMs must satisfy idle < torque < power < redline."
            )

        if fuel_type not in ("petrol", "diesel"):
            raise ValueError("fuel_type must be petrol or diesel.")

        if aspiration not in ("naturally_aspirated", "turbocharged"):
            raise ValueError("Unsupported aspiration.")

        self.stock_power_kw = ps_to_kw(self.stock_power_ps)
        self.torque_at_power_rpm = (
            9550.0 * self.stock_power_kw / self.power_rpm
        )

        if custom_curve_points is None:
            self.stock_curve_points = (
                self._generate_modelled_torque_curve()
            )
            self.curve_type = "modelled_engineering_estimate"
        else:
            self.stock_curve_points = self._prepare_custom_curve(
                custom_curve_points
            )
            self.curve_type = "user_provided_dyno"

        self._curve_rpms = [
            rpm for rpm, _ in self.stock_curve_points
        ]
        self.ignition_timing_deg = 0.0
        self.fuel_trim_pct = 0.0

    def _prepare_custom_curve(self, points):
        if not isinstance(points, (list, tuple)) or len(points) < 3:
            raise ValueError(
                "A custom torque curve needs at least three points."
            )

        clean = []

        for point in points:
            if (
                not isinstance(point, (list, tuple))
                or len(point) != 2
            ):
                raise ValueError(
                    "Each torque point must contain RPM and torque."
                )

            rpm = integer_number(
                point[0], "curve RPM", self.idle_rpm
            )
            torque = positive_number(point[1], "curve torque")

            if rpm > self.redline_rpm:
                raise ValueError("Curve RPM exceeds redline.")

            clean.append((rpm, torque))

        if len({rpm for rpm, _ in clean}) != len(clean):
            raise ValueError("Curve RPM values must be unique.")

        return sorted(clean)

    def _generate_modelled_torque_curve(self):
        idle, peak, power, redline = (
            self.idle_rpm,
            self.peak_torque_rpm,
            self.power_rpm,
            self.redline_rpm,
        )

        rpms = set(range(idle, redline + 1, 100))
        rpms.update((idle, peak, power, redline))

        idle_torque = self.peak_torque_nm * 0.68
        power_torque = self.torque_at_power_rpm
        redline_torque = power_torque * 0.78
        points = []

        for rpm in sorted(rpms):
            if rpm <= peak:
                u = (rpm - idle) / (peak - idle)
                torque = (
                    idle_torque
                    + (self.peak_torque_nm - idle_torque)
                    * (2 * u - u ** 2)
                )

            elif rpm <= power:
                u = (rpm - peak) / (power - peak)
                blend = 3 * u ** 2 - 2 * u ** 3
                torque = (
                    self.peak_torque_nm
                    - (self.peak_torque_nm - power_torque) * blend
                )

            else:
                u = (rpm - power) / (redline - power)
                blend = 3 * u ** 2 - 2 * u ** 3
                torque = (
                    power_torque
                    - (power_torque - redline_torque) * blend
                )

            points.append((rpm, round(torque, 2)))

        return points

    def set_tuning_parameters(
        self, ignition_timing_deg, fuel_trim_pct
    ):
        ignition = finite_number(
            ignition_timing_deg, "ignition_timing_deg"
        )
        fuel = finite_number(fuel_trim_pct, "fuel_trim_pct")

        if not -4.0 <= ignition <= 6.0:
            raise ValueError(
                "Ignition adjustment must be between -4 and +6 degrees."
            )

        if not -8.0 <= fuel <= 10.0:
            raise ValueError(
                "Fuel trim must be between -8 and +10 percent."
            )

        self.ignition_timing_deg = ignition
        self.fuel_trim_pct = fuel

    def calculate_tuning_torque_multiplier(self):
        ignition = self.ignition_timing_deg
        fuel = self.fuel_trim_pct

        if ignition < 0:
            ignition_effect = 0.012 * ignition
        elif ignition <= 3:
            ignition_effect = 0.008 * ignition
        else:
            delta = ignition - 3
            ignition_effect = (
                0.024 + 0.003 * delta - 0.001 * delta ** 2
            )

        if fuel < 0:
            fuel_effect = 0.006 * fuel
        elif fuel <= 5:
            fuel_effect = 0.0035 * fuel
        else:
            delta = fuel - 5
            fuel_effect = (
                0.0175 + 0.001 * delta - 0.0008 * delta ** 2
            )

        return max(
            0.85,
            min(1.25, 1.0 + ignition_effect + fuel_effect),
        )

    def _clamp_rpm(self, rpm):
        return max(
            self.idle_rpm,
            min(self.redline_rpm, finite_number(rpm, "rpm")),
        )

    def get_engine_torque(self, rpm, apply_tuning=True):
        rpm = self._clamp_rpm(rpm)
        points = self.stock_curve_points

        if rpm <= points[0][0]:
            torque = points[0][1]
        elif rpm >= points[-1][0]:
            torque = points[-1][1]
        else:
            index = bisect_right(self._curve_rpms, rpm)
            r0, t0 = points[index - 1]
            r1, t1 = points[index]

            torque = (
                t0 + (rpm - r0) / (r1 - r0) * (t1 - t0)
            )

        multiplier = (
            self.calculate_tuning_torque_multiplier()
            if apply_tuning
            else 1.0
        )

        return torque * multiplier

    def get_engine_power_kw(self, rpm, apply_tuning=True):
        rpm = self._clamp_rpm(rpm)

        return (
            self.get_engine_torque(rpm, apply_tuning)
            * rpm
            / 9550.0
        )

    def get_engine_power_ps(self, rpm, apply_tuning=True):
        return kw_to_ps(
            self.get_engine_power_kw(rpm, apply_tuning)
        )

    def get_full_torque_and_power_curve(
        self, apply_tuning=False
    ):
        rpms = list(self._curve_rpms)

        torques = [
            round(self.get_engine_torque(r, apply_tuning), 2)
            for r in rpms
        ]
        powers_kw = [
            round(self.get_engine_power_kw(r, apply_tuning), 2)
            for r in rpms
        ]
        powers_ps = [
            round(self.get_engine_power_ps(r, apply_tuning), 2)
            for r in rpms
        ]

        return {
            "rpm": rpms,
            "torque_nm": torques,
            "power_kw": powers_kw,
            "power_ps": powers_ps,
            "peak_torque_nm": max(torques),
            "peak_torque_rpm": rpms[
                torques.index(max(torques))
            ],
            "peak_power_ps": max(powers_ps),
            "peak_power_rpm": rpms[
                powers_ps.index(max(powers_ps))
            ],
            "curve_type": self.curve_type,
            "is_tuned": apply_tuning,
        }