"""Sensor configuration, loaded from sensors.json."""

import json
from pathlib import Path

from pydantic import BaseModel

SENSORS_PATH = Path(__file__).parent / "sensors.json"


class SensorConfig(BaseModel):
    id: str
    model: str
    name: str


def load_sensors() -> list[SensorConfig]:
    if not SENSORS_PATH.exists():
        raise FileNotFoundError(
            f"{SENSORS_PATH} not found. Copy sensors.json.template to sensors.json and fill in your sensor IDs."
        )
    data = json.loads(SENSORS_PATH.read_text())
    return [SensorConfig.model_validate(s) for s in data]


def get_sensor_name(device_id: str, sensors: list[SensorConfig]) -> str | None:
    for s in sensors:
        if s.id == device_id:
            return s.name
    return None
