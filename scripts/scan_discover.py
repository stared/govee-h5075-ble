"""Discover all nearby BLE devices. Highlights Govee sensors with full advertisement data.
Useful for finding new sensor IDs to add to sensors.json."""

import asyncio

from bleak import BleakScanner

GOVEE_MFR_IDS = {60552, 392, 1}
GOVEE_SERVICE = "0000ec88-0000-1000-8000-00805f9b34fb"
INTELLI_SERVICE = "494e5445-4c4c-495f-524f-434b535f4857"


def is_govee(name: str, mfr_ids: set[int], services: set[str]) -> bool:
    return (
        "GVH" in name
        or "govee" in name.lower()
        or bool(mfr_ids & GOVEE_MFR_IDS)
        or GOVEE_SERVICE in services
        or INTELLI_SERVICE in services
    )


async def main():
    print("Scanning BLE devices (20 seconds)...\n")

    all_devices: dict[str, dict] = {}

    def callback(device, adv):
        addr = device.address
        name = adv.local_name or device.name or ""
        if addr not in all_devices:
            all_devices[addr] = {
                "name": name,
                "rssi": adv.rssi,
                "mfr_data": {},
                "services": set(),
            }
        d = all_devices[addr]
        if adv.rssi > d["rssi"]:
            d["rssi"] = adv.rssi
        if name and not d["name"]:
            d["name"] = name
        for k, v in adv.manufacturer_data.items():
            d["mfr_data"][k] = v.hex()
        for s in adv.service_uuids:
            d["services"].add(str(s))

    scanner = BleakScanner(detection_callback=callback)
    await scanner.start()
    await asyncio.sleep(20.0)
    await scanner.stop()

    sorted_devices = sorted(all_devices.items(), key=lambda x: x[1]["rssi"], reverse=True)
    print(f"Total BLE devices found: {len(sorted_devices)}\n")

    print("=== Govee sensors ===")
    found_any = False
    for addr, d in sorted_devices:
        if is_govee(d["name"], set(d["mfr_data"].keys()), d["services"]):
            found_any = True
            print(f"  {d['name'] or '(no name)'} [{addr}]")
            print(f"    RSSI: {d['rssi']} dBm")
            print(f"    Manufacturer data: {d['mfr_data']}")
            print(f"    Services: {d['services']}")
            print()
    if not found_any:
        print("  (none found — is the Govee app closed?)\n")

    print("=== Other BLE devices ===")
    for addr, d in sorted_devices:
        if not is_govee(d["name"], set(d["mfr_data"].keys()), d["services"]):
            name = d["name"] or "(no name)"
            print(f"  {name} [{addr[:12]}...] RSSI={d['rssi']}")


if __name__ == "__main__":
    asyncio.run(main())
