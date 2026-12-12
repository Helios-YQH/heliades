"""Re-evaluate submitted code, ask for two refinements, then an isolated decision."""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .cv import packet, score
from .cv_agent import ARMS, BUDGET, RESERVE, SYSTEM, concise, load_pins, valid_text
from .data import write_json
from .deepseek import MODEL, complete, estimate_usd
from .survey import digest

REVISE = (
    SYSTEM.split("One JSON action")[0]
    + """
Return one JSON object {"hypothesis":"brief testable expectation","script":"..."}.
No other actions. Refine the current descriptor or test a new alternative.
Background like radial limb darkening can dominate cosine similarity. Consider
a local or radial contrast residual and an orientation-robust representation.
Both sites should compute exactly the same descriptor. No need to declare n.
Always return an ordinary array. Stay within 480 output tokens."""
)
DECIDE = """You are selecting ONE successful development trial. Each trial encodes
H-alpha survey pixels for cross-site same-day retrieval. Weights are 50% normal
and 50% rotated+blurred top-1 accuracy. Use these development measurements,
not imagined scores. Choose one candidate to validate or abstain. Return ONLY
a JSON object {"id":"T1","limitation":"one specific failure mode in Chinese"}.
If abstaining use "id":"none". Never provide more code."""


def trials_from(record, dev):
    trials = []
    for t in record["turns"]:
        action = t.get("action", {})
        if (
            not isinstance(action, dict)
            or action.get("action") != "try"
            or not valid_text(action.get("hypothesis"))
        ):
            continue
        if "balanced" not in t["feedback"] and "invalid redefinition of parameter" not in t[
            "feedback"
        ].get("error", ""):
            continue
        trials.append(measure(t["id"], action, dev))
    return trials


def measure(trial, action, dev):
    entry = {"id": trial, "action": action}
    try:
        if (
            not isinstance(action, dict)
            or not valid_text(action.get("hypothesis"))
            or not isinstance(action.get("script"), str)
        ):
            raise ValueError("expected script and hypothesis")
        entry["feedback"] = concise(score(dev, action["script"]))
    except (ValueError, TypeError, OverflowError) as exc:
        entry["feedback"] = {"error": str(exc)[:160]}
    return entry


def revise(name, record, dev, folder, call):
    path = folder / name / "trajectory.json"
    parent = digest(record)
    if path.exists():
        prior = json.loads(path.read_text())
        if prior["parent"] != parent or prior["status"] in ("pending", "active"):
            raise ValueError("revision changed or unfinished, audit before resuming")
        return prior
    path.parent.mkdir()
    turns = trials_from(record, dev)
    state = {
        "name": name,
        "model": MODEL,
        "source": dev["source"],
        "status": "active",
        "turns": turns,
        "parent": parent,
        "estimated_usd": 0.0,
    }
    for step in range(1, 4):
        valid = [t for t in turns if "balanced" in t["feedback"]]
        brief = [
            {"id": t["id"], "hypothesis": t["action"]["hypothesis"][:220], "metrics": t["feedback"]}
            for t in valid
        ]
        context = {"trials": brief, "focus": ARMS[name][0]}
        if step < 3 and valid:
            best = max(valid, key=lambda t: t["feedback"]["balanced"])
            context.update(
                best_script=best["action"]["script"],
                iteration=step,
                last_feedback=turns[-1]["feedback"],
            )
        messages = [
            {"role": "system", "content": REVISE if step < 3 else DECIDE},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ]
        entry = {"id": f"R{step}", "request_digest": digest(messages)}
        turns.append(entry)
        state["status"] = "pending"
        write_json(path, state)
        try:
            reply, usage = call(messages)
        except (ValueError, TimeoutError, OSError):
            state.update(status="provider_error", unknown_billing_reserve=RESERVE)
            write_json(path, state)
            return state
        entry["usage"] = usage
        state["estimated_usd"] += estimate_usd(usage)
        if estimate_usd(usage) > RESERVE:
            raise ValueError("cost reserve exceeded")
        try:
            action = json.loads(reply)
            json.dumps(action, allow_nan=False)
        except (ValueError, TypeError, OverflowError, RecursionError):
            action = {}
        if step < 3:
            entry.update(measure(entry["id"], action, dev))
            state["status"] = "active"
        else:
            entry["action"] = action
            state["status"] = "invalid_decision"
            if isinstance(action, dict) and valid_text(action.get("limitation")):
                if action.get("id") == "none":
                    state["status"] = "abstained"
                for t in valid:
                    if t["id"] == action.get("id"):
                        state["status"] = "frozen"
                        state["winner"] = {
                            "id": t["id"],
                            "hypothesis": t["action"]["hypothesis"],
                            "script": t["action"]["script"],
                            "limitation": action["limitation"],
                        }
        write_json(path, state)
    return state


def run(dev, source, folder, call):
    if dev["split"] != "dev" or any(d[:4] not in ("2021", "2022") for d in dev["dates"]):
        raise ValueError("development only")
    parents = {name: json.loads((source / name / "trajectory.json").read_text()) for name in ARMS}
    spent = 0.0
    for name, r in parents.items():
        if (
            r["name"] != name
            or r["source"] != dev["source"]
            or r["status"] in ("pending", "active")
        ):
            raise ValueError("wrong or unfinished parent")
        spent += r["estimated_usd"] + r.get("unknown_billing_reserve", 0)
    if spent + len(ARMS) * 3 * RESERVE > BUDGET:
        raise ValueError("no budget for a second pass")
    folder.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        revised = list(pool.map(lambda n: revise(n, parents[n], dev, folder, call), ARMS))
    return {
        r["name"]: [r["status"], r.get("winner", {}).get("id"), r["estimated_usd"]] for r in revised
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("frames", "source", "out"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        p.error("DEEPSEEK_API_KEY needed for live revision")
    images = packet(a.frames, load_pins(a.frames, "dev"), "dev")
    print(run(images, a.source, a.out, lambda m: complete(key, m)))
