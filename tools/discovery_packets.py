"""Rebuild a discovery study from date-pinned BB/CT science frames."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from heliades.data import sha256, write_json

from .cv_archive import fetch
from .lab_frames import prepare_pairs

DEV = [f"2022{m:02}{d:02}" for m in range(1, 6) for d in (4, 11, 18, 25)]
TEST = [
    f"{y}{m:02}{d:02}"
    for y in range(2018, 2021)
    for m in range(1, 13)
    for d in (3, 10, 17, 24)
]
REPLICATION = [
    f"{y}{m:02}{d:02}"
    for y in (2017, 2021)
    for m in range(1, 13)
    for d in (7, 14, 21, 28)
]
GOAL = (
    "Find a falsifiable way to measure repeatable structure in solar H-alpha surveys. "
    "Use literature and the paired image data. Investigate competing explanations "
    "including image degradation. Use the development sample for engineering only. "
    "A held-out test can falsify a plausible candidate even when development is mixed."
)


def build(root, pins, replication=False):
    calendar = REPLICATION if replication else TEST
    if set(pins) != set(DEV + calendar):
        raise ValueError("wrong discovery calendar")
    raw = root / "archive"
    raw.mkdir(parents=True, exist_ok=True)

    def acquire(day):
        return fetch(raw, day, pins[day], "BC", 18)

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(acquire, DEV + calendar))
    inputs = {}
    for split, dates in (("development", DEV), ("confirmation", calendar)):
        path = root / (split + ".npz")
        with TemporaryDirectory(dir=root) as temp:
            packet = Path(temp) / path.name
            prepare_pairs(raw, split, packet, pins, dates, ("BB", "CT"), 18)
            checksum = sha256(packet)
            if path.exists() and sha256(path) != checksum:
                raise ValueError(f"changed {split} packet, use a fresh directory")
            if not path.exists():
                packet.replace(path)
        inputs[split] = {"path": path.name, "sha256": checksum}
    goal = GOAL
    if replication:
        goal = (
            "Independently replicate or falsify a literature-motivated above-chance "
            "ordering result for the solar survey. Propose an image measurement and "
            "include repeatability as a primary candidate. Assess sensitivity to blur "
            "and the strong bandpass baseline separately."
        )
    write_json(root / "project.json", {"goal": goal, "inputs": {"gong": inputs}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("pins", type=Path)
    parser.add_argument("--replication", action="store_true")
    args = parser.parse_args()
    build(args.root, json.loads(args.pins.read_text()), args.replication)
