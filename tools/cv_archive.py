"""Sample aligned GONG H-alpha site pairs using timestamps only."""

import argparse
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen

BASE = "https://gong2.nso.edu/HA/haf"
DAYS = [
    f"{year}{month:02}{day:02}"
    for year in range(2021, 2026)
    for month in range(1, 13)
    for day in (5, 12, 19, 26)
]


EXTRA = [f"2026{m:02}{d:02}" for m in range(1, 12) for d in (5, 12, 19, 26)]


TRANSFER = [
    f"{y}{m:02}{d:02}" for y in range(2022, 2026) for m in range(1, 13) for d in (4, 11, 18, 25)
]


FOLLOWUP = [
    f"{year}{month:02}{day:02}"
    for year in (2020, 2021, 2026)
    for month in range(1, 12 if year == 2026 else 13)
    for day in (4, 11, 18, 25)
]


HOLDOUT = [
    f"{year}{month:02}{day:02}"
    for year in range(2017, 2021)
    for month in range(1, 13)
    for day in (5, 12, 19, 26)
]


CONFIRM = [
    f"{year}{month:02}{day:02}"
    for year in range(2012, 2017)
    for month in range(1, 13)
    for day in (4, 11, 18, 25)
]


def read(url):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=40) as stream:
                payload = stream.read(15_000_001)
            if len(payload) > 15_000_000:
                raise ValueError("unexpected file size")
            return payload
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def choose(day, listing, stations="LU", hour=6):
    if stations not in ("LU", "BC"):
        raise ValueError("invalid site pair")
    names = re.findall('href="(' + day + r"\d{6}[" + stations + r']h\.fits\.fz)"', listing)
    if not re.search(day + r"\d{6}[A-Z]h\.fits\.fz", listing):
        raise ValueError("unrecognized or empty directory")
    offsets = {site: [] for site in stations}
    for name in names:
        t = datetime.strptime(name[:14], "%Y%m%d%H%M%S")
        dt = (t.hour - hour) * 3600 + t.minute * 60 + t.second
        if abs(dt) <= 2700:
            offsets[name[14]].append((dt, name))
    options = [
        (max(abs(a), abs(b)), abs(a - b), x, y)
        for a, x in offsets[stations[0]]
        for b, y in offsets[stations[1]]
        if abs(a - b) <= 60
    ]
    return list(min(options)[2:]) if options else []


def fetch(folder, day, pin=None, stations="LU", hour=6):
    base = f"{BASE}/{day[:6]}/{day}/"
    slot = folder / f"{day}.json"
    if pin is None and slot.exists():
        pin = json.loads(slot.read_text())
    names = choose(day, read(base).decode(), stations, hour) if pin is None else list(pin)
    hashes = {}
    for name in names:
        if not re.fullmatch(day + r"\d{6}[" + stations + r"]h\.fits\.fz", name):
            raise ValueError("invalid archive name")
        path = folder / name
        if not path.exists():
            blob = read(base + name)
            if not blob.startswith(b"SIMPLE"):
                raise ValueError("not FITS")
            tmp = path.with_suffix(".part")
            tmp.write_bytes(blob)
            tmp.replace(path)
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        if pin is not None and hashes[name] != pin[name]:
            raise ValueError("changed FITS")
    slot.write_text(json.dumps(hashes))
    return hashes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--pins", type=Path)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--extension", action="store_true")
    group.add_argument("--transfer", action="store_true")
    group.add_argument("--followup", action="store_true")
    group.add_argument("--holdout", action="store_true")
    group.add_argument("--confirm", action="store_true")
    args = p.parse_args()
    dates, stations, hour = DAYS, "LU", 6
    if args.extension:
        dates = EXTRA
    elif args.holdout:
        dates = HOLDOUT
    elif args.transfer or args.followup or args.confirm:
        stations, hour = "BC", 18
        dates = CONFIRM if args.confirm else FOLLOWUP if args.followup else TRANSFER
    args.folder.mkdir(exist_ok=True, parents=True)
    pins = json.loads(args.pins.read_text()) if args.pins else None

    if pins is not None and set(pins) != set(dates):
        p.error("wrong archive schedule")

    def job(day):
        try:
            fetch(args.folder, day, pins[day] if pins is not None else None, stations, hour)
        except (OSError, ValueError) as exc:
            print(day, str(exc)[:120], flush=True)
            return False
        return True

    with ThreadPoolExecutor(max_workers=6) as pool:
        done = list(pool.map(job, dates))
    if not all(done):
        raise SystemExit("incomplete archive, resume with same command")
    print("pairs", sum(bool(json.loads((args.folder / f"{d}.json").read_text())) for d in dates))


if __name__ == "__main__":
    main()
