"""Scan for Govee GVH5075 temperature/humidity sensors via BLE advertisements."""

import asyncio
import struct
import sys
from datetime import datetime
from pathlib import Path

from bleak import BleakScanner

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sensors_config import get_sensor_name, load_sensors

GOVEE_MFR_IDS = {
    60552,  # 0xEC88 - H5072, H5074, H5075, H5101, H5102, H5177
    392,    # 0x0188 - H5179
    1,      # 0x0001 - H5178
}


def decode_govee_3byte(payload: bytes) -> dict | None:
    """Decode the 3-byte combined temp+humidity format (H5072/H5075/H5177)."""
    if len(payload) < 4:
        return None
    raw = (payload[0] << 16) | (payload[1] << 8) | payload[2]
    battery = payload[3]
    is_negative = bool(raw & 0x800000)
    raw &= 0x7FFFFF
    humidity = (raw % 1000) / 10.0
    temperature = (raw // 1000) / 10.0
    if is_negative:
        temperature *= -1.0
    if temperature < -40 or temperature > 100 or humidity < 0 or humidity > 100:
        return None
    return {"temperature_c": temperature, "humidity_pct": humidity, "battery_pct": battery}


def decode_govee_packed(payload: bytes, temp_offset: int = 3) -> dict | None:
    """Decode little-endian packed format (H5074, H5179)."""
    if len(payload) < temp_offset + 5:
        return None
    temp_raw, hum_raw, battery = struct.unpack_from("<HHB", payload, temp_offset)
    if temp_raw & 0x8000:
        temp_raw -= 0x10000
    temperature = temp_raw / 100.0
    humidity = hum_raw / 100.0
    if temperature < -40 or temperature > 100 or humidity < 0 or humidity > 100:
        return None
    return {"temperature_c": temperature, "humidity_pct": humidity, "battery_pct": battery}


def try_decode(name: str, mfr_data: bytes) -> dict | None:
    if "5074" in name:
        return decode_govee_packed(mfr_data, temp_offset=3)
    if "5179" in name:
        return decode_govee_packed(mfr_data, temp_offset=6)
    if len(mfr_data) >= 5:
        return decode_govee_3byte(mfr_data[1:5])
    return None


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
