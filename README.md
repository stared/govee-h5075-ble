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

## Credits

- [bleak](https://github.com/hbldh/bleak) — cross-platform Python BLE library (using CoreBluetooth on macOS)
- [GoveeWatcher](https://github.com/Thrilleratplay/GoveeWatcher) — BLE advertisement protocol documentation for Govee sensors
- [Heckie75/govee-h5075-thermo-hygrometer](https://github.com/Heckie75/govee-h5075-thermo-hygrometer) — reverse-engineered GATT protocol for historical data download
- [GoveeBTTempLogger](https://github.com/wcbonner/GoveeBTTempLogger) — multi-model support reference and protocol details
