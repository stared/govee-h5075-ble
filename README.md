# vibe-govee

Minimal Python/[bleak](https://github.com/hbldh/bleak) scripts to read temperature and humidity from Govee H5075 BLE sensors. Works on macOS (where `gatttool`/`hcitool` don't exist).

## Setup

```bash
uv sync
cp sensors.json.template sensors.json  # fill in your sensor IDs
```

## Usage

**Live monitor** — reads BLE advertisements (no pairing needed):

```bash
uv run scripts/scan_govee.py
```

**Download history** — connects via GATT and saves 1-minute resolution data to CSV:

```bash
uv run scripts/download_history.py                  # fetch only new data since last run
uv run scripts/download_history.py --overwrite       # re-download everything
uv run scripts/download_history.py --days 5          # limit to last 5 days (default: 20)
```

CSVs are written to `data/<sensor_id>.csv`.

Close the Govee app on your phone before connecting — only one GATT client can connect at a time.

## See also

More feature-complete alternatives if you need them:

- [GoveeBTTempLogger](https://github.com/wcbonner/GoveeBTTempLogger) — C++, Linux-focused, supports 15+ Govee models, MQTT, runs as a daemon
- [Heckie75/govee-h5075-thermo-hygrometer](https://github.com/Heckie75/govee-h5075-thermo-hygrometer) — Python/shell with full H5075 support, but uses `gatttool` (Linux only)

## Credits

- [bleak](https://github.com/hbldh/bleak) — cross-platform Python BLE library (CoreBluetooth on macOS)
- [GoveeWatcher](https://github.com/Thrilleratplay/GoveeWatcher) — BLE advertisement protocol documentation
- The two projects above for reverse-engineered GATT protocol details
