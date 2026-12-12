"""Export the published month/day tables after checking frozen signatures."""

import argparse
import csv
import json
from pathlib import Path

from heliades.data import sha256
from .audit_discovery import signatures
from .kso_pairs import matched

CFG = Path(__file__).resolve().parents[1] / "configs"


def export(report, july, out):
    study = json.loads(report.read_text())
    if signatures(study) != json.loads((CFG / "discovery/transfer-checks.json").read_text()):
        raise ValueError("GONG evidence drifted")
    if sha256(july / "controls.json") != (CFG / "survey/july-checks.sha256").read_text().strip():
        raise ValueError("KSO estimates drifted")
    controls = json.loads((july / "controls.json").read_text())
    _, examples = matched(json.loads((july / "july-frames.json").read_text()))
    if len(examples) != controls["test_examples"]:
        raise ValueError("KSO example count changed")
    out.mkdir(parents=True, exist_ok=True)
    with (out / "gong-months.csv").open("x", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["month", "dates", "tail", "bandpass", "tail_blur", "bandpass_blur", "vs_chance"])
        for month, row in study["outcome"]["measurements"].items():
            writer.writerow([month, len(row["dates"]), *row["aligned"], *row["blurred"], row["effect"]])
    with (out / "kso-days.csv").open("x", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        arms = ["both", "ha", "wl", "lagged", "persistence"]
        writer.writerow(["day", "n", *["mae_" + arm for arm in arms]])
        for day, row in controls["mae"].items():
            writer.writerow([day, sum(r["day"] == day for r in examples), *[row[arm] for arm in arms]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("july", type=Path)
    parser.add_argument("out", type=Path)
    a = parser.parse_args()
    export(a.report, a.july, a.out)
