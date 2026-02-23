"""Scan for Govee GVH5075 temperature/humidity sensors via BLE advertisements."""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

from bleak import BleakScanner

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from govee_ble import GOVEE_MFR_IDS, try_decode
from sensors_config import get_sensor_name, load_sensors

sensor_configs = load_sensors()
last_readings: dict[str, dict] = {}


def handle_detection(device, adv):
    device_id = adv.local_name or device.name or ""

    for mfr_id, mfr_data in adv.manufacturer_data.items():
        if mfr_id not in GOVEE_MFR_IDS:
            continue
        result = try_decode(device_id, mfr_data)
        if not result:
            continue

        addr = device.address
        prev = last_readings.get(addr)
        result["device_id"] = device_id
        result["rssi"] = adv.rssi
        last_readings[addr] = result

        # Print on first detection or when values change
        if prev is None or prev["temperature_c"] != result["temperature_c"] or prev["humidity_pct"] != result["humidity_pct"]:
            temp_f = result["temperature_c"] * 9 / 5 + 32
            now = datetime.now().strftime("%H:%M:%S")
            label = get_sensor_name(device_id, sensor_configs) or device_id
            print(
                f"[{now}] {label} ({device_id}): "
                f"{result['temperature_c']:.1f}°C / {temp_f:.1f}°F, "
                f"{result['humidity_pct']:.1f}% RH, "
                f"battery {result['battery_pct']}%, "
                f"RSSI {adv.rssi} dBm"
            )


async def main():
    print("Govee BLE Sensor Monitor")
    print("========================")
    print("Scanning continuously... Press Ctrl+C to stop.\n")

    scanner = BleakScanner(detection_callback=handle_detection)
    await scanner.start()
    try:
        while True:
            await asyncio.sleep(1.0)
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass
    finally:
        await scanner.stop()

    print("\n\nFinal readings:")
    for addr, s in last_readings.items():
        temp_f = s["temperature_c"] * 9 / 5 + 32
        label = get_sensor_name(s["device_id"], sensor_configs) or s["device_id"]
        print(
            f"  {label} ({s['device_id']}): "
            f"{s['temperature_c']:.1f}°C / {temp_f:.1f}°F, "
            f"{s['humidity_pct']:.1f}% RH, "
            f"battery {s['battery_pct']}%"
        )


if __name__ == "__main__":
    asyncio.run(main())
