"""Flask REST API: validation, simulation, optimization and built dashboard."""
import json
from pathlib import Path
from flask import Flask, abort, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import HTTPException
from backend.validation import validate_vehicle_input
from backend.vehicle_model import Vehicle
from backend.evaluation import evaluate_vehicle
from backend.optimizer import GridSearchOptimizer, improvement_percentages, optimization_options
from backend.tuning import (
    validate_tuning,
    validate_tuning_fields,
    validate_optimization_settings,
    TUNING_BOUNDS,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_FILE = PROJECT_ROOT / "data" / "sample_vehicle.json"
SAMPLE_VEHICLES = [
    {
        "id": "maruti_suzuki_omni",
        "label": "Maruti Suzuki Omni",
        "file": SAMPLE_FILE,
    },
    {
        "id": "hyundai_i20",
        "label": "Hyundai i20",
        "file": PROJECT_ROOT / "data" / "sample_hyundai_i20.json",
    },
    {
        "id": "honda_city",
        "label": "Honda City",
        "file": PROJECT_ROOT / "data" / "sample_honda_city.json",
    },
]
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


def _load_sample_entry(entry, logger):
    try:
        data = json.loads(entry["file"].read_text(encoding="utf-8"))
    except FileNotFoundError:
        abort(404, description="Reference vehicle data file not found.")
    except (OSError, json.JSONDecodeError):
        logger.exception("Unable to read the reference dataset.")
        abort(500, description="Unable to load reference vehicle data.")
    checked = validate_vehicle_input(data)
    if not checked["valid"]:
        logger.error("Reference validation failed: %s", checked["errors"])
        abort(500, description="Reference vehicle data is invalid.")
    return {
        "id": entry["id"],
        "label": entry["label"],
        "data": checked["data"],
        "warnings": checked["warnings"],
    }


def create_app():
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
    CORS(app, resources={r"/api/.*": {"origins": [
        "http://localhost:5173", "http://127.0.0.1:5173"]}})

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        return jsonify(status="error", message=error.description), error.code

    @app.errorhandler(ValueError)
    def handle_value_error(error):
        errors = getattr(error, "errors", [str(error)])
        field_errors = getattr(error, "field_errors", {})
        return jsonify(status="invalid", message=str(error), errors=errors, field_errors=field_errors), 400

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        app.logger.exception("Unexpected server error.")
        return jsonify(status="error", message="An unexpected server error occurred. Check the backend terminal."), 500

    def json_object():
        if not request.is_json:
            abort(415, description="Send JSON with Content-Type: application/json.")
        payload = request.get_json()
        if not isinstance(payload, dict):
            abort(400, description="The request body must be a JSON object.")
        return payload

    def requested_vehicle(payload):
        checked = validate_vehicle_input(payload.get("vehicle_data"))
        if not checked["valid"]:
            return None, (jsonify(status="invalid", **checked), 400)
        return Vehicle.from_dict(checked["data"]), checked["warnings"]

    @app.get("/api/health")
    def health():
        return jsonify(status="ok", service="vehicle-simulation-api")

    @app.get("/api/options")
    def options():
        return jsonify(status="success", data={
            **optimization_options(), "tuning_bounds": TUNING_BOUNDS,
            "simulation": {"dt_sec": 0.05, "max_duration_sec": 65},
        })

    @app.get("/api/sample-vehicle")
    def sample_vehicle():
        sample_id = request.args.get("id")
        if sample_id is None:
            entry = SAMPLE_VEHICLES[0]
        else:
            entry = next((item for item in SAMPLE_VEHICLES if item["id"] == sample_id), None)
            if entry is None:
                abort(404, description="Requested sample vehicle not found.")
        loaded = _load_sample_entry(entry, app.logger)
        return jsonify(status="success", **loaded)

    @app.get("/api/sample-vehicles")
    def sample_vehicles():
        vehicles = [_load_sample_entry(entry, app.logger) for entry in SAMPLE_VEHICLES]
        return jsonify(status="success", default_id=SAMPLE_VEHICLES[0]["id"], vehicles=vehicles)

    @app.post("/api/validate")
    def validate_vehicle():
        checked = validate_vehicle_input(json_object())
        return jsonify(status="success" if checked["valid"] else "invalid", **checked), (
            200 if checked["valid"] else 400)

    @app.post("/api/simulate")
    def simulate():
        payload = json_object()
        checked = validate_vehicle_input(payload.get("vehicle_data"))
        if not checked["valid"]:
            _, tuning_errors, tuning_field_errors = validate_tuning_fields(payload.get("tuning", {}), None)
            merged_errors = list(checked["errors"]) + tuning_errors
            merged_field_errors = {**checked["field_errors"], **tuning_field_errors}
            return jsonify(
                status="invalid",
                valid=False,
                errors=merged_errors,
                field_errors=merged_field_errors,
                warnings=checked["warnings"],
                data=None,
            ), 400
        vehicle = Vehicle.from_dict(checked["data"])
        warnings = checked["warnings"]
        tuning = validate_tuning(payload.get("tuning", {}), vehicle)
        stock = evaluate_vehicle(vehicle)
        tuned_vehicle = vehicle.clone()
        tuned_vehicle.apply_tuning(**tuning)
        recommended = evaluate_vehicle(tuned_vehicle)
        recommended["improvements_pct"] = improvement_percentages(stock["metrics"], recommended["metrics"])
        messages = list(warnings)
        if not recommended["metrics"]["reached_100_kmh"]:
            messages.append("The configured vehicle did not reach 100 km/h within 65 seconds.")
        if not recommended["metrics"]["cycle_feasible"]:
            messages.append("Combined fuel economy is unavailable because a reference cruise mode is infeasible.")
        return jsonify(
            status="success", mode="simulation", vehicle_name=vehicle.name,
            stock=stock, recommended=recommended, warnings=messages, evaluated_count=1,
            top_5=[], pareto_front=[], all_evaluated_summary=[],
            why_this_configuration="Single configuration simulation. Stock and supplied tuning are compared using the same deterministic models.")

    @app.post("/api/optimize")
    def optimize():
        payload = json_object()
        vehicle, warnings = requested_vehicle(payload)
        if vehicle is None:
            return warnings
        settings = validate_optimization_settings(payload)
        results = GridSearchOptimizer().optimize(vehicle, **settings)
        results["warnings"] = warnings
        return jsonify(results)

    @app.get("/")
    def index():
        if not (FRONTEND_DIST / "index.html").is_file():
            abort(404, description="Build the frontend, or use the Vite development server on port 5173.")
        return send_from_directory(FRONTEND_DIST, "index.html")

    @app.get("/<path:path>")
    def frontend_asset(path):
        if path == "api" or path.startswith("api/"):
            abort(404)
        if not FRONTEND_DIST.is_dir():
            abort(404)
        if (FRONTEND_DIST / path).is_file():
            return send_from_directory(FRONTEND_DIST, path)
        # Client-side paths share the application entry point.
        return send_from_directory(FRONTEND_DIST, "index.html")

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=True)
