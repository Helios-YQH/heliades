"""Reconstruct the development sample, or acquire the registered 2015–16 dates."""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .cv_archive import fetch
from .discovery_packets import DEV
from .lab_frames import prepare_pairs

CALENDAR = [f"{y}{m:02}{d:02}" for y in (2015, 2016)
            for m in range(1, 13) for d in (7, 14, 21, 28)]


def build(root, confirmation=False):
    raw = root / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    split = "confirmation" if confirmation else "development"
    dates = CALENDAR if confirmation else DEV
    plans = root / "transfer.json" if confirmation else Path("configs/discovery/pins.json")
    pins = json.loads(plans.read_text()) if plans.exists() else {}
    if confirmation and pins and set(pins) != set(dates):
        raise ValueError("calendar mismatch")
    with ThreadPoolExecutor(5) as pool:
        pairs = dict(zip(dates, pool.map(lambda d: fetch(raw, d, pins.get(d), "BC", 18), dates), strict=True))
    if not plans.exists():
        plans.write_text(json.dumps(pairs, sort_keys=True, indent=2))
    prepare_pairs(raw, split, root / f"{split}.npz", pairs, dates, ("BB", "CT"), 18)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--confirmation", action="store_true")
    args = parser.parse_args()
    build(args.root, args.confirmation)
