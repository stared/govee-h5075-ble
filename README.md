# vibe-govee

Read temperature and humidity from Govee H5075 BLE sensors on macOS.

## Setup

```bash
uv sync
cp sensors.json.template sensors.json  # fill in your sensor IDs
```

## Usage

```bash
uv run scripts/scan_govee.py
```

Sensors broadcast via BLE advertisements — no pairing needed. Close the Govee app on your phone first, as it can hold an exclusive connection.
