"""Deterministic exhaustive grid search, hard constraints, and Pareto analysis."""
import itertools
import math
import time
from backend.evaluation import evaluate_vehicle
from backend.tuning import validate_optimization_settings, validate_tuning


STAGE_GRIDS = {
    1: {"ignition_timing_deg": [0, 1.5, 3], "fuel_trim_pct": [-2.5, 0, 2.5, 5],
        "final_drive_multiplier": [0.96, 1, 1.04], "shift_rpm_delta": [-150, 0, 150],
        "tyre_pressure_delta_psi": [-2, 0, 4]},
    2: {"ignition_timing_deg": [-1.5, 0, 2, 4], "fuel_trim_pct": [-4, -2, 0, 3, 6],
        "final_drive_multiplier": [0.92, 0.96, 1, 1.04, 1.08],
        "shift_rpm_delta": [-300, 0, 300], "tyre_pressure_delta_psi": [-2, 0, 4, 8]},
}


def optimization_options():
    return {"stages": [{
        "id": stage, "label": "Mild calibration" if stage == 1 else "Extended calibration",
        "combination_count": math.prod(len(values) for values in grid.values()), "grid": grid,
    } for stage, grid in STAGE_GRIDS.items()],
        "objectives": ["performance", "efficiency", "balanced"],
        "tyre_pressure_note": "Pressure candidates are relative to your stock pressure. Model bounds do not certify tyre safety."}


def improvement_percentages(stock, recommended):
    result = {}
    for metric in ("time_0_60_sec", "time_0_100_sec", "combined_km_per_liter",
                   "power_ps", "torque_nm", "top_speed_kmh"):
        before, after = stock.get(metric), recommended.get(metric)
        if before is None or after is None or before == 0:
            result[metric] = None
        else:
            value = (after - before) / before * 100
            result[metric] = round(-value if metric.startswith("time_") else value, 2)
    return result


def identify_pareto_front(candidates):
    """Non-dominated configurations; equivalent metric pairs share one chart point."""
    eligible = [item for item in candidates if item["metrics"]["time_0_100_sec"] is not None
                and item["metrics"]["combined_km_per_liter"] is not None]
    ordered = sorted(eligible, key=lambda item: (
        item["metrics"]["time_0_100_sec"], -item["metrics"]["combined_km_per_liter"]))
    frontier, best_economy = [], float("-inf")
    for item in ordered:
        economy = item["metrics"]["combined_km_per_liter"]
        if economy > best_economy:
            frontier.append(item)
            best_economy = economy
    return frontier


def engineering_explanation(stock, recommended, objective):
    p, metrics = recommended["parameters"], recommended["metrics"]
    points = [
        f"Selected for the {objective} objective after enforcing both operating constraints.",
        "All changes are model predictions, not verified ECU settings.",
    ]
    ignition, fuel, multiplier = p["ignition_timing_deg"], p["fuel_trim_pct"], p["final_drive_multiplier"]
    points.append(f"Ignition adjustment {ignition:+g} degrees changes torque through the reference timing-response model.")
    points.append(f"Fuel trim {fuel:+g}% changes the modelled mixture torque and BSFC.")
    if multiplier > 1:
        points.append("Shorter final-drive gearing increases wheel torque and engine RPM at a given road speed.")
    elif multiplier < 1:
        points.append("Taller final-drive gearing reduces cruising RPM; acceleration can also benefit from altered shift locations.")
    else:
        points.append("Stock final-drive gearing is retained.")
    points.append(f"The applied shift threshold is {p['effective_shift_rpm']} RPM, capped below redline.")
    points.append(f"Tyre pressure {p['tyre_pressure_psi']:g} psi affects rolling resistance; confirm manufacturer limits before any physical change.")
    points.append(f"Modelled 0–100 time: {stock['time_0_100_sec']} → {metrics['time_0_100_sec']} s; "
                  f"combined economy: {stock['combined_km_per_liter']} → {metrics['combined_km_per_liter']} km/L.")
    return " ".join(points)


class GridSearchOptimizer:
    def optimize(self, base_vehicle, **raw_settings):
        settings = validate_optimization_settings(raw_settings)
        stage, objective = settings["stage"], settings["objective"]
        started = time.perf_counter()
        stock_vehicle = base_vehicle.clone()
        stock_vehicle.reset_tuning()
        stock = evaluate_vehicle(stock_vehicle)
        metrics = stock["metrics"]
        common = {
            "mode": "optimization", "vehicle_name": base_vehicle.name,
            "stage": stage, "objective": objective,
            "weights": {"performance": settings["perf_weight"], "efficiency": settings["eff_weight"]},
            "constraints": {"max_fuel_loss_pct": settings["max_fuel_loss_pct"],
                            "max_perf_loss_pct": settings["max_perf_loss_pct"]},
            "stock": stock,
        }
        if metrics["time_0_100_sec"] is None or not metrics["cycle_feasible"]:
            return {**common, "status": "no_feasible_solution",
                    "message": "Optimization requires stock 0–100 time within 65 seconds and a feasible reference fuel cycle.",
                    "evaluated_count": 0, "valid_count": 0, "recommended": None,
                    "top_5": [], "pareto_front": [], "all_evaluated_summary": [],
                    "elapsed_seconds": round(time.perf_counter() - started, 3)}
        min_economy = metrics["combined_km_per_liter"] * (1 - settings["max_fuel_loss_pct"] / 100)
        max_time = metrics["time_0_100_sec"] * (1 + settings["max_perf_loss_pct"] / 100)
        grid = STAGE_GRIDS[stage]
        evaluated, valid = [], []
        for values in itertools.product(*grid.values()):
            parameters = dict(zip(grid, values))
            delta = parameters.pop("tyre_pressure_delta_psi")
            parameters["tyre_pressure_psi"] = stock_vehicle.wheels["nominal_tyre_pressure_psi"] + delta
            reasons, result = [], None
            try:
                parameters = validate_tuning(parameters, stock_vehicle)
                candidate = stock_vehicle.clone()
                candidate.apply_tuning(**parameters)
                result = evaluate_vehicle(candidate, record_telemetry=False)
                cm = result["metrics"]
                if cm["time_0_100_sec"] is None:
                    reasons.append("100 km/h was not reached within the simulation window.")
                elif cm["time_0_100_sec"] > max_time + 1e-9:
                    reasons.append("Acceleration slowdown exceeds the configured limit.")
                if not cm["cycle_feasible"]:
                    reasons.append("One or more reference cruise speeds are infeasible.")
                elif cm["combined_km_per_liter"] < min_economy - 1e-9:
                    reasons.append("Fuel economy loss exceeds the configured limit.")
            except ValueError as error:
                reasons.append(str(error))
            if result is None:
                result = {"parameters": parameters, "metrics": {
                    "time_0_100_sec": None, "combined_km_per_liter": None}}
            item = {"parameters": result["parameters"], "metrics": result["metrics"],
                    "violates_constraints": bool(reasons), "violation_reasons": reasons, "score": 0.0}
            evaluated.append(item)
            if not reasons:
                valid.append(item)

        summaries = [{
            "time_0_100_sec": item["metrics"]["time_0_100_sec"],
            "combined_km_per_liter": item["metrics"]["combined_km_per_liter"],
            "violates_constraints": item["violates_constraints"],
            "violation_reasons": item["violation_reasons"],
            "parameters": item["parameters"],
        } for item in evaluated]
        if not valid:
            return {**common, "status": "no_feasible_solution",
                    "message": "No grid candidate satisfies both constraints and the model input bounds.",
                    "recommended": None, "evaluated_count": len(evaluated), "valid_count": 0,
                    "top_5": [], "pareto_front": [], "all_evaluated_summary": summaries,
                    "elapsed_seconds": round(time.perf_counter() - started, 3)}
        times = [item["metrics"]["time_0_100_sec"] for item in valid]
        economies = [item["metrics"]["combined_km_per_liter"] for item in valid]
        low_time, high_time, low_eco, high_eco = min(times), max(times), min(economies), max(economies)
        for item in valid:
            cm = item["metrics"]
            perf = (high_time - cm["time_0_100_sec"]) / (high_time - low_time) if high_time > low_time else 1.0
            eco = (cm["combined_km_per_liter"] - low_eco) / (high_eco - low_eco) if high_eco > low_eco else 1.0
            item["score"] = perf if objective == "performance" else eco if objective == "efficiency" else (
                settings["perf_weight"] * perf + settings["eff_weight"] * eco)
        valid.sort(key=lambda item: (-item["score"], item["metrics"]["time_0_100_sec"],
                                    item["metrics"]["time_0_60_sec"], -item["metrics"]["combined_km_per_liter"]))
        best = valid[0]
        rec_vehicle = stock_vehicle.clone()
        rec_vehicle.apply_tuning(**{key: best["parameters"][key] for key in (
            "ignition_timing_deg", "fuel_trim_pct", "final_drive_multiplier", "shift_rpm_delta", "tyre_pressure_psi")})
        recommended = evaluate_vehicle(rec_vehicle)
        recommended["score"] = best["score"]
        recommended["improvements_pct"] = improvement_percentages(metrics, recommended["metrics"])
        return {
            **common, "status": "success", "evaluated_count": len(evaluated), "valid_count": len(valid),
            "recommended": recommended, "top_5": valid[:5],
            "pareto_front": identify_pareto_front(valid),
            "best_performance": min(valid, key=lambda item: item["metrics"]["time_0_100_sec"]),
            "best_efficiency": max(valid, key=lambda item: item["metrics"]["combined_km_per_liter"]),
            "all_evaluated_summary": summaries,
            "why_this_configuration": engineering_explanation(metrics, recommended, objective),
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        }
