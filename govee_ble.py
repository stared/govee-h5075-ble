"""Shared Govee BLE decode functions, GATT constants, and history download logic."""

import asyncio
import functools
import struct
from datetime import datetime, timedelta

from bleak import BleakClient, BleakScanner

# Ensure prints flush immediately during long BLE operations
print = functools.partial(print, flush=True)  # type: ignore[assignment]

# ---------------------------------------------------------------------------
# Manufacturer IDs used by Govee thermometer/hygrometer devices
# ---------------------------------------------------------------------------
GOVEE_MFR_IDS = {
    60552,  # 0xEC88 - H5072, H5074, H5075, H5101, H5102, H5177
    392,    # 0x0188 - H5179
    1,      # 0x0001 - H5178
}

# ---------------------------------------------------------------------------
# GATT characteristic UUIDs (INTELLI_ROCKS_HW service)
# ---------------------------------------------------------------------------
UUID_DEVICE = "494e5445-4c4c-495f-524f-434b535f2011"
UUID_COMMAND = "494e5445-4c4c-495f-524f-434b535f2012"
UUID_DATA = "494e5445-4c4c-495f-524f-434b535f2013"


# ---------------------------------------------------------------------------
# Decode functions (shared with scan_govee.py)
# ---------------------------------------------------------------------------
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
    """Try to decode manufacturer data from a Govee advertisement."""
    if "5074" in name:
        return decode_govee_packed(mfr_data, temp_offset=3)
    if "5179" in name:
        return decode_govee_packed(mfr_data, temp_offset=6)
    if len(mfr_data) >= 5:
        return decode_govee_3byte(mfr_data[1:5])
    return None


# ---------------------------------------------------------------------------
# History decode: 3-byte sample from history packets
# ---------------------------------------------------------------------------
def decode_history_3byte(b0: int, b1: int, b2: int) -> tuple[float, float] | None:
    """Decode a 3-byte history sample into (temperature_c, humidity_pct).

    Returns None if the sample is the missing-data marker (0xFF 0xFF 0xFF).
    """
    if b0 == 0xFF and b1 == 0xFF and b2 == 0xFF:
        return None
    raw = (b0 << 16) | (b1 << 8) | b2
    is_negative = bool(raw & 0x800000)
    raw &= 0x7FFFFF
    temperature = (raw // 1000) / 10.0
    humidity = (raw % 1000) / 10.0
    if is_negative:
        temperature *= -1.0
    if temperature < -40 or temperature > 100 or humidity < 0 or humidity > 100:
        return None
    return (temperature, humidity)


# ---------------------------------------------------------------------------
# Build the 20-byte download command
# ---------------------------------------------------------------------------
def build_download_command(start_minutes: int, end_minutes: int) -> bytearray:
    """Build a 20-byte history request packet.

    start_minutes / end_minutes are "minutes in the past"
    (e.g. start=28800, end=0 means 20 days ago to now).
    """
    packet = bytearray(20)
    packet[0] = 0x33
    packet[1] = 0x01
    packet[2] = (start_minutes >> 8) & 0xFF
    packet[3] = start_minutes & 0xFF
    packet[4] = (end_minutes >> 8) & 0xFF
    packet[5] = end_minutes & 0xFF
    # Byte 19 = XOR checksum of bytes 0..18
    checksum = 0
    for i in range(19):
        checksum ^= packet[i]
    packet[19] = checksum
    return packet


# ---------------------------------------------------------------------------
# Parse a history notification packet from UUID_DATA
# ---------------------------------------------------------------------------
def parse_history_packet(
    data: bytes, reference_time: datetime
) -> list[tuple[datetime, float, float]]:
    """Parse a 20-byte history notification packet.

    Returns list of (timestamp, temperature_c, humidity_pct) tuples.
    Each packet contains a 2-byte minutes-back index + 6 x 3-byte samples.
    """
    if len(data) < 20:
        return []
    minutes_back = struct.unpack(">H", data[0:2])[0]
    results = []
    for i in range(6):
        offset = 2 + 3 * i
        sample = decode_history_3byte(data[offset], data[offset + 1], data[offset + 2])
        if sample is None:
            continue
        ts = reference_time - timedelta(minutes=minutes_back - i)
        results.append((ts, sample[0], sample[1]))
    return results


# ---------------------------------------------------------------------------
# Find a device by name via BLE scan
# ---------------------------------------------------------------------------
async def find_device_by_name(name: str, timeout: float = 15.0):
    """Scan BLE for a device matching the given name. Returns BLEDevice or None."""
    found = None

    def detection_callback(device, adv):
        nonlocal found
        adv_name = adv.local_name or device.name or ""
        if adv_name == name:
            found = device

    scanner = BleakScanner(detection_callback=detection_callback)
    await scanner.start()
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while found is None and loop.time() < deadline:
        await asyncio.sleep(0.2)
    await scanner.stop()
    return found


# ---------------------------------------------------------------------------
# Download history from a single device
# ---------------------------------------------------------------------------
async def download_history(
    device_name: str,
    start_minutes: int = 28800,
    end_minutes: int = 0,
    scan_timeout: float = 15.0,
) -> list[tuple[datetime, float, float]]:
    """Connect to a Govee sensor and download its stored history.

    Returns list of (timestamp, temperature_c, humidity_pct) tuples sorted by time.
    """
    print(f"  Scanning for {device_name}...")
    device = await find_device_by_name(device_name, timeout=scan_timeout)
    if device is None:
        print(f"  Device {device_name} not found after {scan_timeout}s scan.")
        return []

    print(f"  Found {device_name} ({device.address}), connecting...")

    samples: list[tuple[datetime, float, float]] = []
    download_complete = asyncio.Event()
    reference_time = datetime.now()

    def on_data_notification(_sender, data: bytearray):
        parsed = parse_history_packet(bytes(data), reference_time)
        samples.extend(parsed)

    def on_command_notification(_sender, data: bytearray):
        if len(data) >= 2 and data[0] == 0xEE and data[1] == 0x01:
            download_complete.set()

    def on_device_notification(_sender, data: bytearray):
        pass  # Not needed for history download

    async with BleakClient(device) as client:
        print(f"  Connected. Subscribing to notifications...")
        await client.start_notify(UUID_DEVICE, on_device_notification)
        await client.start_notify(UUID_COMMAND, on_command_notification)
        await client.start_notify(UUID_DATA, on_data_notification)
        await asyncio.sleep(0.3)

        cmd = build_download_command(start_minutes, end_minutes)
        print(
            f"  Requesting history ({start_minutes} to {end_minutes} minutes back)..."
        )
        await client.write_gatt_char(UUID_COMMAND, cmd, response=True)

        try:
            await asyncio.wait_for(download_complete.wait(), timeout=120.0)
            print(f"  Download complete: {len(samples)} samples received.")
        except asyncio.TimeoutError:
            print(
                f"  Download timed out after 120s. Got {len(samples)} samples so far."
            )

    samples.sort(key=lambda s: s[0])
    return samples
