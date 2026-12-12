"""Explore GONG cohorts and prospectively evaluate frozen directional questions."""

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
from collections import defaultdict
from datetime import datetime
from itertools import combinations
from pathlib import Path

from .data import sha256, write_json
from .deepseek import MODEL, complete, estimate_usd

COLUMNS = ("bright_fraction", "dark_fraction", "north_south", "sharpness", "sky_brightness")
ALPHA = 0.05 / 3
METHOD = "paired-month-sign-v1"
TASK = """Study a real GONG H-alpha survey. One Learmonth frame near 02:00 UTC
on the 2nd and 17th of each month. The observational unit for testing is a
complete month. The two core fractions count pixels above 115% or below 85%
of that frame's median inside 0.75 solar radii. north_south is northern minus
southern bright fraction. sharpness and sky_brightness come from the image
headers. Discuss the recorded image and quality measures, not plasma causality.
Choose one measurable association, using at least one solar image fraction.
Tools (return exactly one JSON object per turn):
{"action":"code","body":"return ...;"} executes your JavaScript function on
rows (array of numeric columns plus date). Return small JSON. No host I/O.
{"action":"measure","x":"column","y":"other column"} returns month-paired
direction counts. A positive relation means the later-minus-earlier differences
in x and y have equal signs. Zero differences drop the pair.
{"action":"freeze","x":"column","y":"column","direction":"positive or negative",
"question":"short plain language","limitation":"one concrete alternative explanation"}
Freezing sends your specification to an independent evaluator on a later year.
The primary test uses an exact one-sided sign test, minimum six non-tied
month pairs, alpha 0.05/3, assuming independent equiprobable pair signs
under the null. No changes after unblinding.
{"action":"abstain","reason":"why the evidence is insufficient"}.
Avoid inferring solar events from these snapshots. Use concise JSON."""
RESEARCH = """ Keep an evidence ledger. Inspect at least one alternative measurement or
sensitivity before freezing, and cite the IDs of the successful tool outputs
in an extra "evidence" array. Cite a measure of your chosen pair and a measure of a different pair. Reconsider whether observed quality explains
your candidate. You can pause with abstain."""


def reject_constant(name):
    raise ValueError("expected finite JSON values")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def cohort(path, year):
    if year not in (2023, 2024, 2025):
        raise ValueError("unregistered year")
    return validate_slots(json.loads(path.read_text()), year, 12)


def validate_slots(records, year, months):
    if len(records) != 2 * months:
        raise ValueError("expected all prespecified date slots including misses")
    expected = {f"{year}-{month:02}-{day:02}" for month in range(1, months + 1) for day in (2, 17)}
    if {r["date"] for r in records} != expected:
        raise ValueError("cohort dates do not match split")
    rows = []
    hashes = set()
    for r in records:
        if r["status"] == "outside_window":
            continue
        if r["status"] != "ok":
            raise ValueError(f"unresolved acquisition error on {r['date']}")
        if r["site"] != "LE" or r["utc"][:10] != r["date"] or r["sha256"] in hashes:
            raise ValueError("duplicate or inconsistent frame")
        dt = datetime.fromisoformat(r["utc"])
        if (
            not re.fullmatch(r"[0-9a-f]{64}", r["sha256"])
            or abs((dt - dt.replace(hour=2, minute=0, second=0, microsecond=0)).total_seconds())
            > 1800
        ):
            raise ValueError("invalid hash or time window")
        hashes.add(r["sha256"])
        if (
            not all(type(r[c]) in (float, int) and math.isfinite(r[c]) for c in COLUMNS)
            or not 0 <= r["bright_fraction"] <= 1
            or not 0 <= r["dark_fraction"] <= 1
            or r["bright_fraction"] + r["dark_fraction"] > 1
            or abs(r["north_south"]) > 1
        ):
            raise ValueError("invalid measurement")
        rows.append({c: r[c] for c in ("date", *COLUMNS)})
    return sorted(rows, key=lambda r: r["date"])


def check_pair(x, y):
    if x not in COLUMNS or y not in COLUMNS or x == y or {x, y} == set(COLUMNS[-2:]):
        raise ValueError("choose distinct columns including an image feature")


def measure(rows, x, y):
    check_pair(x, y)
    return paired_counts(rows, x, y)


def paired_counts(rows, x, y):
    grouped = defaultdict(list)
    for r in rows:
        grouped[r["date"][:7]].append(r)
    positive = negative = tied = 0
    for pair in grouped.values():
        if len(pair) == 2:
            a, b = sorted(pair, key=lambda r: r["date"])
            sign = (a[x] - b[x]) * (a[y] - b[y])
            positive += sign > 0
            negative += sign < 0
            tied += sign == 0
    return {
        "x": x,
        "y": y,
        "positive": positive,
        "negative": negative,
        "tied": tied,
        "days": len(rows),
    }


def code(rows, body):
    import quickjs

    if not isinstance(body, str) or len(body) > 2400:
        raise ValueError("code length outside tool limit")
    vm = quickjs.Context()
    vm.set_memory_limit(12 * 1024**2)
    vm.set_time_limit(0.4)
    vm.set_max_stack_size(128 * 1024)
    try:
        result = vm.eval(
            "JSON.stringify((function(rows){" + body + "\n})(" + json.dumps(rows) + "))"
        )
        if not isinstance(result, str) or len(result.encode()) > 1200:
            raise ValueError("return a compact JSON result under 1200 bytes")
        value = json.loads(result)
        json.dumps(value, allow_nan=False)
        return value
    except (quickjs.JSException, RecursionError, OverflowError) as exc:
        raise ValueError(str(exc)[:240]) from None


def freeze(action, log, rows, source_hash, arm):
    x, y = action.get("x"), action.get("y")
    check_pair(x, y)
    direction = action.get("direction")
    if direction not in ("positive", "negative"):
        raise ValueError("specify a direction")
    for k in ("question", "limitation"):
        if not isinstance(action.get(k), str) or not action[k].strip():
            raise ValueError(f"missing {k}")
    if arm == "research":
        refs = action.get("evidence")
        available = {row["id"] for row in log if "result" in row}
        if not isinstance(refs, list) or len(set(refs)) < 2 or not set(refs) <= available:
            raise ValueError("cite two completed tool results")
        pairs = {
            frozenset((e["action"]["x"], e["action"]["y"]))
            for e in log
            if e["id"] in refs and e["action"]["action"] == "measure"
        }
        if frozenset((x, y)) not in pairs or len(pairs) < 2:
            raise ValueError("cite a measure for the chosen pair and one distinct comparison")
    return {
        "method": METHOD,
        "arm": arm,
        "alpha": ALPHA,
        "min_pairs": 6,
        "exploration_sha256": source_hash,
        "x": x,
        "y": y,
        "direction": direction,
        "question": action["question"],
        "limitation": action["limitation"],
        "evidence": action.get("evidence", []),
        "training_counts": measure(rows, x, y),
    }


def explore(path, out, arm, call, history=None):
    if arm not in ("fixed", "coding", "research"):
        raise ValueError("unknown arm")
    training_year = 2023 if history is None else 2024
    rows = cohort(path, training_year)
    source_hash = sha256(path)
    if history is not None:
        rows = cohort(history, 2023) + rows
        source_hash = digest([sha256(history), source_hash])
    out.mkdir(parents=True, exist_ok=False)
    log = []
    record = {
        "arm": arm,
        "model": MODEL if arm != "fixed" else None,
        "turns": log,
        "estimated_peak_usd": 0.0,
        "status": "running",
        "input_sha256": source_hash,
    }
    write_json(out / "trajectory.json", record)
    messages = [
        {"role": "system", "content": TASK + (RESEARCH if arm == "research" else "")},
        {
            "role": "user",
            "content": json.dumps({"columns": COLUMNS, "days": len(rows), "turns_available": 6}),
        },
    ]
    if history is not None:
        summary = [
            measure(rows, x, y) for x, y in combinations(COLUMNS, 2) if {x, y} != set(COLUMNS[-2:])
        ]
        messages.append(
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "exploratory_screen": summary,
                        "instructions": "The screen is exploratory. Choose a scientifically interpretable question. Freezing is a proposal, not a claim of significance. Final turn is reserved for freeze or abstain.",
                    }
                ),
            }
        )
        record["history_sha256"] = sha256(history)
        record["screen"] = summary
    for step in range(1, 7):
        if history is not None and step == 6:
            messages.append(
                {"role": "user", "content": "Final decision now. Submit freeze or abstain."}
            )
        entry = {"id": f"T{step}"}
        log.append(entry)
        try:
            if arm == "fixed":
                action = {
                    "action": "freeze",
                    "x": "sharpness",
                    "y": "dark_fraction",
                    "direction": "positive",
                    "question": "Do sharper frames show greater dark area?",
                    "limitation": "Solar evolution and viewing conditions vary between dates.",
                }
            else:
                reply, usage = call(messages)
                entry["usage"] = usage
                record["estimated_peak_usd"] += estimate_usd(usage)
                action = json.loads(reply, parse_constant=reject_constant)
                json.dumps(action, allow_nan=False)
            if not isinstance(action, dict):
                raise TypeError("expected an action object")
            entry["action"] = action
            name = action.get("action")
            if name == "freeze":
                protocol = freeze(action, log, rows, source_hash, arm)
                protocol["confirmation_year"] = training_year + 1
                write_json(out / "protocol.json", protocol)
                record.update(status="frozen", protocol_sha256=sha256(out / "protocol.json"))
                break
            if name == "abstain" and action.get("reason"):
                record["status"] = "abstained"
                break
            if name == "measure":
                entry["result"] = measure(rows, action.get("x"), action.get("y"))
            elif name == "code":
                entry["result"] = code(rows, action.get("body"))
            else:
                raise ValueError("invalid action")
        except (KeyError, TypeError, ValueError) as exc:
            entry["error"] = str(exc)
            if arm != "fixed" and "usage" not in entry:
                record["status"] = "provider_error"
                record["billing_unknown"] = True
                break
        write_json(out / "trajectory.json", record)
        messages.append(
            {"role": "user", "content": json.dumps({"completed": entry, "remaining": 6 - step})}
        )
    else:
        record["status"] = "turn_limit"
    write_json(out / "trajectory.json", record)
    return record["status"]


def evaluate_protocol(path, p, protocol_hash):
    """Pure analysis for either a registered validation or a labeled replay."""
    year = p.get("confirmation_year", 2024)
    if (p["method"], p["alpha"], p["min_pairs"]) != (METHOD, ALPHA, 6):
        raise ValueError("protocol does not match registered evaluator")
    rows = cohort(path, year)
    counts = measure(rows, p["x"], p["y"])
    n = counts["positive"] + counts["negative"]
    k = counts[p["direction"]]
    tail = sum(math.comb(n, i) for i in range(k, n + 1)) / 2**n if n else None
    reverse = sum(math.comb(n, i) for i in range(n - k, n + 1)) / 2**n if n else None
    status = "inconclusive"
    if n >= p["min_pairs"] and tail <= p["alpha"]:
        status = "supported_within_scope"
    elif n >= p["min_pairs"] and reverse <= p["alpha"]:
        status = "opposite_direction_descriptive"
    result = {
        "status": status,
        "confirmation_sha256": sha256(path),
        "protocol_sha256": protocol_hash,
        "counts": counts,
        "matches": k,
        "n": n,
        "one_sided_p": tail,
        "arm": p["arm"],
        "question": p["question"],
        "limitation": p["limitation"],
    }
    return result


def validate(path, out, memory):
    protocol_path = out / "protocol.json"
    record = json.loads((out / "trajectory.json").read_text())
    if record["status"] != "frozen" or sha256(protocol_path) != record["protocol_sha256"]:
        raise ValueError("frozen protocol mismatch")
    p = json.loads(protocol_path.read_text())
    if (p["method"], p["alpha"], p["min_pairs"]) != (METHOD, ALPHA, 6):
        raise ValueError("protocol does not match registered evaluator")
    year = p.get("confirmation_year", 2024)
    if (
        year not in (2024, 2025)
        or p["arm"] not in ("fixed", "coding", "research")
        or p["arm"] != record["arm"]
        or p["exploration_sha256"] != record["input_sha256"]
        or p["direction"] not in ("positive", "negative")
        or ("history_sha256" in record) != (year == 2025)
    ):
        raise ValueError("invalid protocol binding")
    result = evaluate_protocol(path, p, record["protocol_sha256"])
    target = out / "validation.json"
    if target.exists() and json.loads(target.read_text()) != result:
        raise ValueError("refuse to overwrite a different validation")
    with sqlite3.connect(memory) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS validations (arm TEXT, cohort TEXT, protocol TEXT, result TEXT, PRIMARY KEY(arm, cohort))"
        )
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute(
            "SELECT protocol FROM validations WHERE arm=? AND cohort=?", (p["arm"], str(year))
        ).fetchone()
        if previous and previous[0] != digest(result):
            raise ValueError("confirmation cohort already consumed for this arm")
        db.execute(
            "INSERT OR IGNORE INTO validations VALUES(?,?,?,?)",
            (p["arm"], str(year), digest(result), json.dumps(result)),
        )
    write_json(target, result)
    return result


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    e = sub.add_parser("explore")
    e.add_argument(
        "--history", type=Path, help="include the 2023 cohort for the 2025 prospective replay"
    )
    e.add_argument("arm", choices=["fixed", "coding", "research"])
    v = sub.add_parser("validate")
    v.add_argument("--memory", required=True, type=Path)
    for cmd in (e, v):
        cmd.add_argument("cohort", type=Path)
        cmd.add_argument("out", type=Path)
    a = parser.parse_args()
    if a.action == "explore":
        key = os.getenv("DEEPSEEK_API_KEY")
        if a.arm != "fixed" and not key:
            parser.error("DEEPSEEK_API_KEY required")
        print(explore(a.cohort, a.out, a.arm, lambda m: complete(key, m), a.history))
    else:
        print(json.dumps(validate(a.cohort, a.out, a.memory)))


if __name__ == "__main__":
    main()
