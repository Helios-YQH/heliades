"""Rebuild the GONG transfer study without opening the 109-pair reserve."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from heliades.data import sha256, write_json
from heliades.discovery import run
from .audit_discovery import signatures
from .cv_archive import fetch
from .discovery_packets import DEV, GOAL
from .lab_frames import prepare_pairs

CFG = Path(__file__).resolve().parents[1] / "configs/discovery"
DAYS = [f"{y}{m:02}{d:02}" for y in (2015, 2016) for m in range(1, 13)
        for d in (7, 14, 21, 28)]
QUESTION = ("Find a falsifiable measurement that can be reused as solar survey conditions "
            "change. Examine data, literature, competing explanations and prior failures. "
            "Revise if warranted or stop if the evidence is uninformative.")


def packet(root, split, days, pins):
    raw = root / "archive"
    raw.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda d: fetch(raw, d, pins[d], "BC", 18), days))
    path = root / (split + ".npz")
    prepare_pairs(raw, split, path, pins, days, ("BB", "CT"), 18)
    return {"path": path.name, "sha256": sha256(path)}


def configure(root, sources):
    dev = root / "development.npz"
    inputs = {"development": {"path": dev.name, "sha256": sha256(dev)},
              "confirmation": {"path": "unmounted.npz", "sha256": "0" * 64}}
    write_json(root / "source.json", {"goal": GOAL, "inputs": {"gong": inputs}})
    run(root / "source.json", root / "prior", sources=sources,
        actions=json.loads((CFG / "actions.json").read_text()))
    checks = signatures(json.loads((root / "prior/discovery.json").read_text()))
    expected = json.loads((CFG / "checks.json").read_text())
    # Only the absent confirmation file changes the source config fingerprint.
    for obj in (checks, expected):
        del obj["config"]
    if checks != expected:
        raise ValueError("development trajectory drifted")
    inputs["confirmation"] = {"path": "confirmation.npz", "sha256": sha256(root / "confirmation.npz")}
    write_json(root / "project.json", {"goal": QUESTION, "inputs": {"gong": inputs}})


def rebuild(root, sources):
    old = json.loads((CFG / "pins.json").read_text())
    new = json.loads((CFG / "transfer-pins.json").read_text())
    if set(new) != set(DAYS) or set(new).intersection(old):
        raise ValueError("unexpected transfer calendar")
    packet(root, "development", DEV, old)
    packet(root, "confirmation", DAYS, new)
    configure(root, sources)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--sources", type=Path, default=Path("papers/sources.json"))
    args = parser.parse_args()
    rebuild(args.root, args.sources)
