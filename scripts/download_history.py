"""Download historical temperature/humidity data from Govee BLE sensors."""

import argparse
import asyncio
import csv
import functools
import sys
from datetime import datetime
from pathlib import Path

# Ensure all prints flush immediately (BLE scans can block for seconds)
print = functools.partial(print, flush=True)  # type: ignore[assignment]

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from govee_ble import download_history
from sensors_config import load_sensors

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
MAX_DAYS = 20
MAX_MINUTES = MAX_DAYS * 24 * 60  # 28800


def read_existing_csv(path: Path) -> list[tuple[datetime, float, float]]:
    """Read an existing CSV and return rows as (timestamp, temp, humidity)."""
    if not path.exists():
        return []
    rows = []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ts = datetime.fromisoformat(row["timestamp"])
            temp = float(row["temperature_c"])
            hum = float(row["humidity_pct"])
            rows.append((ts, temp, hum))
    return rows


def write_csv(path: Path, rows: list[tuple[datetime, float, float]]):
    """Write rows to CSV, sorted and deduplicated by timestamp."""
    # Deduplicate by rounding timestamps to the minute
    seen: dict[str, tuple[datetime, float, float]] = {}
    for ts, temp, hum in rows:
        key = ts.replace(second=0, microsecond=0).isoformat()
        seen[key] = (ts.replace(second=0, microsecond=0), temp, hum)
    sorted_rows = sorted(seen.values(), key=lambda r: r[0])

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", "temperature_c", "humidity_pct"])
        for ts, temp, hum in sorted_rows:
            writer.writerow([ts.isoformat(), f"{temp:.1f}", f"{hum:.1f}"])
    return len(sorted_rows)


def compute_start_minutes(csv_path: Path, overwrite: bool, days: int) -> int:
    """Determine how many minutes back to request.

    If overwrite or no existing CSV: use full range (days * 24 * 60).
    Otherwise: minutes since last CSV timestamp (+ small overlap).
    """
    max_minutes = min(days * 24 * 60, MAX_MINUTES)

    if overwrite or not csv_path.exists():
        return max_minutes

    existing = read_existing_csv(csv_path)
    if not existing:
        return max_minutes

    latest = max(row[0] for row in existing)
    delta = datetime.now() - latest
    minutes_since = int(delta.total_seconds() / 60) + 5  # 5-minute overlap for safety
    return min(minutes_since, max_minutes)


async def main():
    parser = argparse.ArgumentParser(
        description="Download historical data from Govee BLE sensors."
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Re-download all data (ignore existing CSVs)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=MAX_DAYS,
        help=f"Number of days to download (default: {MAX_DAYS}, max: {MAX_DAYS})",
    )
    args = parser.parse_args()
    days = min(args.days, MAX_DAYS)

    sensors = load_sensors()
    if not sensors:
        print("No sensors configured in sensors.json.")
        return

    print(f"Govee History Downloader")
    print(f"========================")
    print(f"Sensors: {len(sensors)}, Days: {days}, Overwrite: {args.overwrite}\n")

    for sensor in sensors:
        csv_path = DATA_DIR / f"{sensor.id}.csv"
        print(f"[{sensor.name}] ({sensor.id})")

        start_minutes = compute_start_minutes(csv_path, args.overwrite, days)
        if start_minutes <= 0:
            print(f"  Already up to date.\n")
            continue

        samples = await download_history(
            device_name=sensor.id,
            start_minutes=start_minutes,
            end_minutes=0,
        )

        if not samples:
            print(f"  No data received.\n")
            continue

        # Merge with existing data
        existing = [] if args.overwrite else read_existing_csv(csv_path)
        merged = existing + samples
        count = write_csv(csv_path, merged)
        print(f"  Wrote {count} records to {csv_path}\n")

    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
