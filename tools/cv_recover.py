"""Offline interface audit. The second pass remeasures scripts independently."""

import json
import sys
from pathlib import Path

from heliades.cv import packet, score
from heliades.cv_agent import concise, load_pins
from heliades.data import write_json
from heliades.survey import digest


def recover(folder, out):
    dev = packet(folder, load_pins(folder, "dev"), "dev")
    results = []
    for path in sorted(out.glob("*/trajectory.json")):
        record = json.loads(path.read_text())
        if record["source"] != dev["source"]:
            raise ValueError("different development input")
        for turn in record["turns"]:
            error = turn.get("feedback", {}).get("error", "")
            if "invalid redefinition of parameter name" not in error:
                continue
            body = turn["action"]["script"]
            entry = {"arm": record["name"], "trial": turn["id"], "digest": digest(body)}
            try:
                entry.update(concise(score(dev, body)))
            except ValueError as exc:
                entry["error"] = str(exc)
            results.append(entry)
            write_json(out / "diagnostics.json", results)


if __name__ == "__main__":
    recover(Path(sys.argv[1]), Path(sys.argv[2]))
