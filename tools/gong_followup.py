"""Post-validation research. The original trial and its verdict stay immutable."""

import argparse
import json
import os
import sqlite3
from pathlib import Path

from heliades.data import sha256, write_json
from heliades.deepseek import MODEL, complete, estimate_usd
from heliades.survey import cohort, digest, measure

from .gong_cohort import extract

TASK = """You have received a completed H-alpha trial and are doing post hoc
diagnostics on the same unblinded frames. Never call these a replication.
Each month compares two days. Positive counts mean same-sign changes in bright
and dark fractions of the disk core. Default cutoffs are +/-15% of the frame
core median within radius 0.75 R. You have at most 4 turns. Give ONE JSON
object per turn. Choose diagnostics yourself, then close the study in Chinese.
{"action":"diagnose","name":"threshold"} compares +/-10% and +/-20% cutoffs.
{"action":"diagnose","name":"radius"} repeats at radius 0.50 R with its own median.
{"action":"close","evidence":["D1"],"lesson":"bounded interpretation",
"next_question":"testable follow-up using fresh data","limitation":"specific caveat"}
Cite only completed IDs. Avoid claims of causality, proven nulls, or physics."""
SETTINGS = {"threshold": [(0.75, 0.10), (0.75, 0.20)], "radius": [(0.50, 0.15)]}


def source(root, run, memory):
    p = json.loads((run / "protocol.json").read_text())
    v = json.loads((run / "validation.json").read_text())
    with sqlite3.connect(memory.as_uri() + "?mode=ro", uri=True) as db:
        saved = db.execute(
            "SELECT result FROM validations WHERE arm=? AND cohort=?", (p["arm"], "2025")
        ).fetchone()
    paths = [root / f"{split}.json" for split in ("exploration", "confirmation", "prospective")]
    if (
        not saved
        or json.loads(saved[0]) != v
        or sha256(run / "protocol.json") != v["protocol_sha256"]
        or v["confirmation_sha256"] != sha256(paths[2])
        or p["exploration_sha256"] != digest([sha256(f) for f in paths[:2]])
        or {p["x"], p["y"]} != {"bright_fraction", "dark_fraction"}
        or p.get("confirmation_year") != 2025
    ):
        raise ValueError("expected a recorded 2025 bright/dark validation and its original inputs")
    frames = []
    for year, path in enumerate(paths, 2023):
        cohort(path, year)
        for r in json.loads(path.read_text()):
            if r["status"] == "ok":
                frame = root / "fits" / Path(r["url"]).name
                if sha256(frame) != r["sha256"]:
                    raise ValueError("raw FITS mismatch")
                frames.append((r["date"], frame))
    return frames, {"protocol": p, "validation": v}


def diagnose(frames, name):
    results = []
    for radius, threshold in SETTINGS[name]:
        rows = [dict(date=d, **extract(f, radius, threshold)) for d, f in frames]
        counts = {}
        for year in ("2023", "2024", "2025"):
            c = measure(
                [r for r in rows if r["date"].startswith(year)], "bright_fraction", "dark_fraction"
            )
            counts[year] = [c["positive"], c["negative"], c["tied"]]
        results.append({"radius": radius, "threshold": threshold, "positive_negative_tied": counts})
    return results


def followup(parent, out, call, diagnostic):
    out.mkdir(parents=True, exist_ok=False)
    log = []
    state = {
        "model": MODEL,
        "scope": "post_hoc_only",
        "parent": parent,
        "turns": log,
        "status": "running",
        "estimated_peak_usd": 0.0,
    }
    messages = [
        {"role": "system", "content": TASK},
        {"role": "user", "content": json.dumps(parent)},
    ]
    used = set()
    for i in range(1, 5):
        entry = {"id": f"D{i}"}
        log.append(entry)
        write_json(out / "followup.json", state)
        if i == 4:
            messages.append({"role": "user", "content": "Final turn. Close now."})
        try:
            reply, usage = call(messages)
            entry["usage"] = usage
            state["estimated_peak_usd"] += estimate_usd(usage)
            action = json.loads(reply)
            if not isinstance(action, dict):
                raise TypeError("expected JSON object")
            entry["action"] = action
            name = action.get("name")
            if action.get("action") == "diagnose" and name in SETTINGS and name not in used:
                entry["result"] = diagnostic(name)
                used.add(name)
            elif action.get("action") == "close":
                refs = action.get("evidence")
                valid = {t["id"] for t in log if "result" in t}
                if not isinstance(refs, list) or not refs or not set(refs) <= valid:
                    raise ValueError("cite successful diagnostics")
                for key in ("lesson", "next_question", "limitation"):
                    if not isinstance(action.get(key), str) or not action[key].strip():
                        raise ValueError(f"missing {key}")
                state.update(status="closed", lesson=action)
                break
            else:
                raise ValueError("choose an unused diagnostic or close")
        except (ValueError, TypeError) as exc:
            entry["error"] = str(exc)
            if "usage" not in entry:
                state["status"] = "provider_error"
                state["billing_unknown"] = True
                break
        write_json(out / "followup.json", state)
        messages.append({"role": "user", "content": json.dumps(entry)})
    else:
        state["status"] = "turn_limit"
    write_json(out / "followup.json", state)
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("cohort", "run", "memory", "out"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        parser.error("DEEPSEEK_API_KEY required")
    frames, parent = source(args.cohort, args.run, args.memory.resolve())
    state = followup(
        parent, args.out, lambda m: complete(key, m), lambda name: diagnose(frames, name)
    )
    print(state["status"], state["estimated_peak_usd"])


if __name__ == "__main__":
    main()
