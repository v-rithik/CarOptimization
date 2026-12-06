import json
from pathlib import Path
from backend.vehicle_model import Vehicle


def sample_data():
    return json.loads((Path(__file__).resolve().parents[1] / "data/sample_vehicle.json").read_text(encoding="utf-8"))


def sample_vehicle(fuel_type="petrol"):
    data = sample_data()
    data["engine"]["fuel_type"] = fuel_type
    return Vehicle.from_dict(data)
