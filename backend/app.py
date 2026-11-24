"""Flask application and JSON API routes."""

import json
from pathlib import Path

from flask import Flask, abort, jsonify, request
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from backend.validation import validate_vehicle_input


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_FILE = PROJECT_ROOT / "data" / "sample_vehicle.json"


def create_app():
    app = Flask(__name__)

    CORS(
        app,
        resources={
            r"/api/.*": {
                "origins": [
                    "http://localhost:5173",
                    "http://127.0.0.1:5173",
                ]
            }
        },
    )

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        return jsonify(
            status="error",
            message=error.description,
        ), error.code

    @app.get("/api/health")
    def health():
        return jsonify(
            status="ok",
            service="vehicle-simulation-api",
        )

    @app.get("/api/sample-vehicle")
    def sample_vehicle():
        try:
            data = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))
        except FileNotFoundError:
            abort(404, description="Reference vehicle data file not found.")
        except (OSError, json.JSONDecodeError):
            app.logger.exception("Unable to read the reference dataset.")
            abort(500, description="Unable to load reference vehicle data.")

        checked = validate_vehicle_input(data)
        if not checked["valid"]:
            app.logger.error(
                "Reference dataset validation failed: %s",
                checked["errors"],
            )
            abort(500, description="Reference vehicle data is invalid.")

        return jsonify(
            status="success",
            data=checked["data"],
            warnings=checked["warnings"],
        )

    @app.post("/api/validate")
    def validate_vehicle():
        if not request.is_json:
            abort(
                415,
                description="Send JSON with Content-Type: application/json.",
            )

        checked = validate_vehicle_input(request.get_json())
        status_code = 200 if checked["valid"] else 400

        return jsonify(
            status="success" if checked["valid"] else "invalid",
            **checked,
        ), status_code

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="127.0.0.1", port=5000, debug=True)