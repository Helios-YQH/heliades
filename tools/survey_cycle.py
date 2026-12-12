"""Single-coordinator 2025 archive experiment: seal all arms before any validation."""

import argparse
import json
import os
import sqlite3
from pathlib import Path

from heliades.data import sha256, write_json
from heliades.deepseek import complete
from heliades.survey import cohort, digest, explore, validate

from .gong_followup import diagnose, followup, source

ARMS = ("fixed", "coding", "research")


def saved(path):
    value = json.loads(path.read_text())
    if value["status"] == "running":
        raise ValueError(f"unfinished request, review cost before retrying {path}")
    return value


def cycle(root, out, call, diagnostic=diagnose):
    a, b, c = [root / f"{s}.json" for s in ("exploration", "confirmation", "prospective")]
    cohort(a, 2023)
    cohort(b, 2024)
    signature = digest([sha256(a), sha256(b)])
    out.mkdir(parents=True, exist_ok=True)
    db = out / "memory.sqlite"
    if db.exists():
        with sqlite3.connect(db) as con:
            if con.execute("SELECT count(*) FROM validations").fetchone()[0] and not all(
                (out / arm / "trajectory.json").exists() for arm in ARMS
            ):
                raise ValueError("cannot launch new arms after validation")
    report = {
        "training_sha256": signature,
        "arms": {},
        "estimated_peak_usd": 0.0,
        "billing_unknown": False,
    }

    def account(record):
        report["estimated_peak_usd"] += record["estimated_peak_usd"]
        report["billing_unknown"] |= record.get("billing_unknown", False)

    for arm in ARMS:
        folder = out / arm
        if not folder.exists():
            explore(b, folder, arm, call, a)
        t = saved(folder / "trajectory.json")
        if t["arm"] != arm or t["input_sha256"] != signature:
            raise ValueError("different scope on resume")
        report["arms"][arm] = {"status": t["status"], "turns": len(t["turns"])}
        account(t)
    for arm, entry in report["arms"].items():
        if entry["status"] == "frozen":
            entry["validation"] = validate(c, out / arm, db)
    result = report["arms"]["research"].get("validation")
    if (
        result
        and result["status"] == "inconclusive"
        and {result["counts"]["x"], result["counts"]["y"]} == {"bright_fraction", "dark_fraction"}
    ):
        frames, parent = source(root, out / "research", db.resolve())
        child = out / "posthoc"
        if not child.exists():
            followup(parent, child, call, lambda name: diagnostic(frames, name))
        f = saved(child / "followup.json")
        if f["parent"] != parent:
            raise ValueError("changed diagnostic parent")
        account(f)
        report["posthoc"] = {
            "status": f["status"],
            "lesson": f.get("lesson"),
            "scope": f["scope"],
            "evidence_sha256": sha256(child / "followup.json"),
        }
    write_json(out / "summary.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cohort", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        parser.error(
            "DEEPSEEK_API_KEY required for live exploration. For replay use tools.replay_survey"
        )
    cycle(args.cohort, args.out, lambda m: complete(key, m))
    print(args.out / "summary.json")
