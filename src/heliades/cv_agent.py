"""Six independent, bounded research trajectories over a development-only image packet."""

import argparse
import json
import os
import statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .cv import MASK, SPLITS, packet, score
from .data import write_json
from .deepseek import MODEL, complete, estimate_usd
from .survey import digest

BRIEFS = {
    "spatial": "Develop a spatial summary of H-alpha structures. Consider bright or dark regions, and what survives orientation errors.",
    "texture": "Explore texture or gradients rather than only mean intensity. Decide what local structure could be portable.",
    "open": "Choose your own hypothesis and descriptor without a prescribed method.",
}
ARMS = {
    f"{family}-{style}": (brief, style)
    for family, brief in BRIEFS.items()
    for style in ("direct", "contrast")
}
BASELINES = ("grid", "symmetric", "hist", "pixels")
TURNS = 6
RESERVE = 0.006
BUDGET = 0.22
SYSTEM = """You are a solar survey researcher. Hypothesize which image information
is repeatable between two observatories. Implement your own per-frame CV
descriptor as JavaScript. You see only development evidence. Do not claim
physical discovery. Optimize repeatability and explain a failure mode.
Each query matches the other site's same-day frame among 2-4 dates within a
month by cosine similarity, both ways. Score = mean of monthly top1 accuracy
on aligned images and a stress variant (second station rotated 180 degrees
and slightly blurred). Scores are 0..1. Compare candidates, revise on errors.
Images: GONG H-alpha disk, radius 50, center (47.5,47.5). n=96. p is a
flat ordinary JS array p[y*n+x], block means divided by disk median MINUS 1,
zero outside radius 45. No file access or imports. No randomness or clock.
Return a fixed-size plain Array of 1..256 finite numbers. 120 ms VM CPU limit
per image, function body <3500 bytes. Use only JS primitives. No markdown.
One JSON action per turn. Stay under 500 output tokens, use compact code.
{"action":"try","hypothesis":"...","script":"let a=...;return a;"}
{"action":"inspect","id":"T1"} gets the worst development months and performance gaps.
{"action":"freeze","id":"T1","limitation":"one specific caveat"}
{"action":"abstain","reason":"..."}
Submit only successful trial IDs. The last turn is for freeze or abstain."""
CONTRAST = """ Test at least two different scripts. Design an alternative or ablation.
Inspect the failures of at least one candidate before freezing."""


def load_pins(root, split):
    dates = [
        f"{year}{month:02}{day:02}"
        for year in SPLITS[split]
        for month in range(1, 12 if year == 2026 else 13)
        for day in (5, 12, 19, 26)
    ]
    return {d: json.loads((root / f"{d}.json").read_text()) for d in dates}


def concise(result):
    return {k: round(result[k], 5) for k in ("normal", "stress", "balanced", "width")}


def valid_text(val):
    return isinstance(val, str) and 0 < len(val.strip()) <= 800


def act(action, turn, successful, seen, data, style):
    if not isinstance(action, dict):
        raise TypeError("expected one JSON object")
    name = action.get("action")
    trial = action.get("id")
    if name == "try":
        if turn == f"T{TURNS}":
            raise ValueError("decision required")
        script = action.get("script")
        if (
            not valid_text(action.get("hypothesis"))
            or not isinstance(script, str)
            or not 0 < len(script.encode()) <= 3500
        ):
            raise ValueError("need a hypothesis and compact script")
        if any(script.strip() == t["script"].strip() for t in successful.values()):
            raise ValueError("duplicate script")
        metrics = score(data, script)
        successful[turn] = {
            "script": script,
            "hypothesis": action["hypothesis"],
            "metrics": metrics,
        }
        return "active", concise(metrics)
    if name == "inspect" and trial in successful:
        metrics = successful[trial]["metrics"]["by_month"]
        worst = sorted(range(len(metrics)), key=lambda i: sum(metrics[i]))[:3]
        seen.add(trial)
        return "active", {
            "worst_months": [
                [i, len(data["groups"][i]), *[round(v, 3) for v in metrics[i]]] for i in worst
            ],
            "fields": ["index", "number_of_dates", "normal", "stress"],
        }
    if name == "freeze" and trial in successful and valid_text(action.get("limitation")):
        if style == "contrast" and (len(successful) < 2 or not seen):
            raise ValueError("test two distinct scripts and inspect one")
        return "frozen", {"selected": trial}
    if name == "abstain" and valid_text(action.get("reason")):
        return "abstained", {}
    raise ValueError("unknown action, invalid ID or missing limitation")


def run_arm(name, data, overview, out, call):
    brief, style = ARMS[name]
    folder = out / name
    path = folder / "trajectory.json"
    if path.exists():
        prior = json.loads(path.read_text())
        if prior["source"] != data["source"] or prior["status"] in ("active", "pending"):
            raise ValueError("source changed or unfinished request: audit before retrying")
        return prior
    folder.mkdir()
    log = []
    state = {
        "name": name,
        "source": data["source"],
        "model": MODEL,
        "status": "active",
        "turns": log,
        "estimated_usd": 0.0,
    }
    successful = {}
    seen = set()
    for i in range(1, TURNS + 1):
        turn = f"T{i}"
        history = [{k: t[k] for k in ("id", "feedback", "action_name") if k in t} for t in log]
        context = {
            "focus": brief,
            "development": overview,
            "history": history,
            "turn": i,
            "max_turns": TURNS,
            "last_script": next(reversed(successful.values()))["script"] if successful else None,
            "decision_required": i == TURNS,
        }
        messages = [
            {"role": "system", "content": SYSTEM + (CONTRAST if style == "contrast" else "")},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ]
        entry = {"id": turn, "request_digest": digest(messages)}
        log.append(entry)
        state["status"] = "pending"
        write_json(path, state)
        try:
            reply, usage = call(messages)
        except (ValueError, TimeoutError, OSError):
            state.update(status="provider_error", unknown_billing_reserve=RESERVE)
            write_json(path, state)
            return state
        entry["usage"] = usage
        cost = estimate_usd(usage)
        state["estimated_usd"] += cost
        if cost > RESERVE:
            raise ValueError("unexpected provider usage, check cost before restarting")
        try:
            action = json.loads(reply)
            if isinstance(action, dict):
                entry["action_name"] = action.get("action")
            json.dumps(action, allow_nan=False)
            entry["action"] = action
            status, feedback = act(action, turn, successful, seen, data, style)
            entry["feedback"] = feedback
            state["status"] = status
            if status == "frozen":
                state["winner"] = {
                    **successful[action["id"]],
                    "limitation": action["limitation"],
                    "id": action["id"],
                }
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError) as exc:
            state["status"] = "active"
            entry["feedback"] = {"error": str(exc)[:180]}
        if state["status"] == "active" and i == TURNS:
            state["status"] = "turn_limit"
        write_json(path, state)
        if state["status"] != "active":
            break
    return state


def train(data, out, call):
    if data["split"] != "dev" or any(int(d[:4]) not in SPLITS["dev"] for d in data["dates"]):
        raise ValueError("only development images allowed")
    if len(ARMS) * TURNS * RESERVE > BUDGET:
        raise ValueError("request budget exceeded")
    out.mkdir(parents=True, exist_ok=True)
    overview = {
        "months": len(data["groups"]),
        "chance": round(statistics.mean(1 / len(g) for g in data["groups"]), 4),
        "pixel_quantiles": np.quantile(data["images"][:, :, MASK], [0.01, 0.1, 0.5, 0.9, 0.99])
        .round(4)
        .tolist(),
        "baselines": {name: concise(score(data, reference=name)) for name in BASELINES},
    }
    write_json(out / "development.json", overview)
    with ThreadPoolExecutor(max_workers=2) as pool:
        trials = list(pool.map(lambda name: run_arm(name, data, overview, out, call), ARMS))
    decisions = {r["name"]: r.get("winner") for r in trials}
    write_json(out / "proposals.json", decisions)
    return {r["name"]: [r["status"], len(r["turns"]), r["estimated_usd"]] for r in trials}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("frames", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        p.error("set DEEPSEEK_API_KEY for a paid run")
    dev = packet(args.frames, load_pins(args.frames, "dev"), "dev")
    print(train(dev, args.out, lambda m: complete(key, m)))
