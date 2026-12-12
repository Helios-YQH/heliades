"""Budgeted, annual H-alpha agenda. Planning only sees closed batches."""

import argparse
import json
import math
import os
import sqlite3
from pathlib import Path

from .data import write_json
from .deepseek import MODEL, complete, estimate_usd
from .survey import digest, paired_counts, validate_slots

# Both reference variants use the identical 0.60 R target pixel set.
PAIRS = {
    "tails": ("bright_fraction", "dark_fraction"),
    "core": ("core_bright", "core_dark"),
    "ring": ("ring_bright", "ring_dark"),
    "dark_quality": ("sharpness", "dark_fraction"),
    "bright_quality": ("sharpness", "bright_fraction"),
    "bright_sky": ("sky_brightness", "bright_fraction"),
    "dark_sky": ("sky_brightness", "dark_fraction"),
}
LIMIT = 6
ALPHA = 0.05 / LIMIT
POLICIES = ("rank", "memory", "model", "grounded")
DESIGN = {"version": 1, "pairs": PAIRS, "budget": LIMIT, "per_round": 2, "alpha": ALPHA}
PROMPT = """Allocate up to two tests on the NEXT annual GONG H-alpha archive.
Only completed years are visible. Choose interpretable, falsifiable questions
or abstain. Never infer solar causation. Counts [same,opposite,ties] refer
to monthly changes from day 2 to 17. tails measures bright (>115%) vs dark
(<85%) pixel fractions in 0.75 R relative to its own median. core and ring
both measure 0.60 R using either its own median or that of a disjoint
0.65-0.75 R annulus. The annulus is not an independent calibration. Quality
is a header sharpness proxy, sky is a background proxy. Review past failures
and consider measurement changes. Choose ONLY ids from eligible. Output one
JSON object {"tests":[{"id":"core","direction":"positive"}],"reason":"..."}.
Directions positive=same, negative=opposite. Give a short reason in Chinese
including what past evidence motivates continuing or switching. No other text."""


def packet(records, year):
    if year not in (2023, 2024, 2025, 2026):
        raise ValueError("unregistered year")
    rows = validate_slots(records, year, 11 if year == 2026 else 12)
    ok = {r["date"]: r for r in records if r["status"] == "ok"}
    for day in rows:
        raw = ok[day["date"]]
        for name in ("core", "ring"):
            b, d = name + "_bright", name + "_dark"
            if (
                any(type(raw[k]) not in (float, int) or not 0 <= raw[k] <= 1 for k in (b, d))
                or raw[b] + raw[d] > 1
            ):
                raise ValueError("invalid core measurements")
            day.update({b: raw[b], d: raw[d]})
    counts = {}
    for name, (x, y) in PAIRS.items():
        c = paired_counts(rows, x, y)
        counts[name] = [c[k] for k in ("positive", "negative", "tied")]

    # Preserve both sides of a discordance, including non-events. No removal action.
    def relation(a, b, ref):
        x, y = PAIRS[ref]
        product = (a[x] - b[x]) * (a[y] - b[y])
        return (product > 0) - (product < 0)

    review = []
    for a in rows:
        if not a["date"].endswith("-02"):
            continue
        b = ok.get(a["date"][:-2] + "17")
        if b and relation(a, b, "core") != relation(a, b, "ring"):
            review.append([a["date"], b["date"]])
    return {
        "year": year,
        "input_digest": digest(records),
        "frames": len(rows),
        "raw": sorted(r["sha256"] for r in ok.values()),
        "counts": counts,
        "audit_pairs": review,
    }


def evaluate(test, counts):
    same, opposite, _ = counts
    n = same + opposite
    k = same if test["direction"] == "positive" else opposite
    p = sum(math.comb(n, i) for i in range(k, n + 1)) / 2**n if n else None
    if n < 6:
        status = "insufficient"
    elif p <= ALPHA:
        status = "supported_in_batch"
    elif k * 2 < n:
        status = "opposite_majority"
    else:
        status = "inconclusive"
    return {**test, "matches": k, "n": n, "p": p, "status": status}


def context(rounds, policy):
    counts = {key: [r["batch"]["counts"][key] for r in rounds] for key in PAIRS}
    past = [dict(t, year=r["batch"]["year"]) for r in rounds for t in r["results"]]
    remaining = LIMIT - len(past)
    last = rounds[-1]
    # One batch of cooling off after an adequately sampled, unsupported test.
    paused = (
        {t["id"] for t in last["results"] if t["status"] in ("inconclusive", "opposite_majority")}
        if policy != "rank"
        else set()
    )
    return {
        "years": [r["batch"]["year"] for r in rounds],
        "counts": counts,
        "history": [] if policy == "rank" else past,
        "paused": sorted(paused),
        "eligible": [k for k in PAIRS if k not in paused],
        "slots": min(2, remaining),
        "remaining": remaining,
        "next_year": last["batch"]["year"] + 1,
    }


def rank(ctx):
    options = []
    for key in ctx["eligible"]:
        a, b, _ = map(sum, zip(*ctx["counts"][key]))
        if a + b >= 6 and a != b:
            options.append(
                (abs(a - b) / math.sqrt(a + b), key, "positive" if a > b else "negative")
            )
    options.sort(key=lambda r: (-r[0], r[1]))
    return {
        "tests": [
            {"id": key, "direction": direction} for _, key, direction in options[: ctx["slots"]]
        ],
        "reason": "Rank by absolute sign imbalance divided by sqrt(non-tied months).",
    }


GROUNDED = (
    PROMPT.split("Choose ONLY")[0]
    + """Choose from the supplied candidates.
Return ONLY one JSON object {"selections":[{"id":"core","basis":"pooled"}]}.
Each basis is either pooled (all exploration years), latest (last year), or
challenge (test the opposite direction to the pooled majority). Use at most
two different ids. The evaluator will compute directions and citations.
Avoid redundant tests of the same mechanism. Use {"selections":[]} to abstain."""
)


def candidates(ctx):
    evidence = {}
    for key in ctx["eligible"]:
        yearly = ctx["counts"][key]
        pool = list(map(sum, zip(*yearly)))
        evidence[key] = {}
        for kind, values in (("pooled", pool), ("latest", yearly[-1]), ("challenge", pool)):
            a, b, t = values
            if a + b < 6 or a == b:
                continue
            positive = (a > b) != (kind == "challenge")
            evidence[key][kind] = {
                "same": a,
                "opposite": b,
                "ties": t,
                "years": ctx["years"][-1:] if kind == "latest" else ctx["years"],
                "direction": "positive" if positive else "negative",
            }
    return {k: v for k, v in evidence.items() if v}


def bind(choice, ctx):
    if (
        not isinstance(choice, dict)
        or set(choice) != {"selections"}
        or not isinstance(choice["selections"], list)
    ):
        raise ValueError("expected structured selections")
    options = candidates(ctx)
    tests, notes = [], []
    for pick in choice["selections"]:
        if not isinstance(pick, dict) or set(pick) != {"id", "basis"}:
            raise ValueError("only an id and basis are accepted")
        key, basis = pick["id"], pick["basis"]
        src = options.get(key, {}).get(basis)
        if src is None:
            raise ValueError("ineligible evidence")
        tests.append({"id": key, "direction": src["direction"]})
        notes.append(
            f"{key} {basis} {src['years']}: same={src['same']}, opposite={src['opposite']}, ties={src['ties']}"
        )
    return {"tests": tests, "reason": " | ".join(notes) or "Abstained"}


def check(choice, ctx):
    if not isinstance(choice, dict) or set(choice) != {"tests", "reason"}:
        raise ValueError("expected tests and reason")
    tests = choice["tests"]
    reason = choice["reason"]
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
        raise ValueError("missing or oversized reason")
    if not isinstance(tests, list) or len(tests) > ctx["slots"]:
        raise ValueError("test budget exceeded")
    seen = set()
    for t in tests:
        if (
            not isinstance(t, dict)
            or set(t) != {"id", "direction"}
            or t["id"] not in ctx["eligible"]
            or t["direction"] not in ("positive", "negative")
            or t["id"] in seen
        ):
            raise ValueError("duplicate, paused or invalid test")
        seen.add(t["id"])


def initialize(db):
    db.execute("CREATE TABLE IF NOT EXISTS rounds (year INTEGER PRIMARY KEY, body TEXT, seal TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS pending (year INTEGER PRIMARY KEY, request TEXT)")
    db.commit()


def read_rounds(db):
    rounds = []
    for year, body, seal in db.execute("SELECT year,body,seal FROM rounds ORDER BY year"):
        item = json.loads(body)
        if (
            digest(item) != seal
            or item["previous"] != (digest(rounds[-1]) if rounds else None)
            or item["batch"]["year"] != year
            or year != 2023 + len(rounds)
            or item["design"] != digest(DESIGN)
        ):
            raise ValueError("study ledger changed")
        rounds.append(item)
    return rounds


def advance(path, year, source, policy, call=None, frozen=None):
    """Consume one packet. Durable reservation precedes any external call."""
    if policy not in POLICIES:
        raise ValueError("unknown policy")
    with sqlite3.connect(path) as db:
        initialize(db)
        db.execute("BEGIN IMMEDIATE")
        rounds = read_rounds(db)
        if rounds and rounds[0]["policy"] != policy:
            raise ValueError("policy drift")
        if year > 2023 + len(rounds) or year < 2023:
            raise ValueError("out-of-order packet")
        batch = packet(json.loads(source.read_text()), year)
        if year < 2023 + len(rounds):
            prior = rounds[year - 2023]
            if prior["batch"] != batch:
                raise ValueError("source revision needs a separate replay")
            if frozen is not None and (
                prior["plan"] != frozen["plan"]
                or prior["context_digest"] != frozen["context_digest"]
                or prior.get("selection") != frozen.get("selection")
            ):
                raise ValueError("recorded choice changed on resume")
            return prior
        if db.execute("SELECT 1 FROM pending").fetchone():
            raise ValueError("unresolved paid request: check usage before resuming")
        if any(set(batch["raw"]).intersection(r["batch"]["raw"]) for r in rounds):
            raise ValueError("reused raw exposure")
        tests = rounds[-1]["plan"]["tests"] if rounds else []
        item = {
            "batch": batch,
            "policy": policy,
            "design": digest(DESIGN),
            "previous": digest(rounds[-1]) if rounds else None,
            "results": [evaluate(t, batch["counts"][t["id"]]) for t in tests],
        }
        ctx = context(rounds + [item], policy)
        item["context_digest"] = digest(ctx)
        item["paused"] = ctx["paused"]
        item["remaining_before_plan"] = ctx["remaining"]
        if year == 2026 or not ctx["slots"]:
            plan = {"tests": [], "reason": "End of registered archive or budget."}
        elif policy in ("rank", "memory"):
            plan = rank(ctx)
        elif frozen is not None:
            if frozen["context_digest"] != digest(ctx):
                raise ValueError("recorded plan belongs to a different input")
            plan = frozen["plan"]
            if policy == "grounded":
                if "selection" not in frozen:
                    raise ValueError("missing evidence selection")
                item["selection"] = frozen["selection"]
                if bind(item["selection"], ctx) != plan:
                    raise ValueError("recorded plan does not match cited evidence")
            item["origin"] = "replayed_choice"
        else:
            if call is None:
                raise ValueError("model planner needs an explicit client")
            if policy == "grounded":
                visible = {
                    "candidates": candidates(ctx),
                    "past": ctx["history"],
                    "paused": ctx["paused"],
                    "slots": ctx["slots"],
                }
                system = GROUNDED
            else:
                visible, system = ctx, PROMPT
            messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(visible)},
            ]
            db.execute("INSERT INTO pending VALUES (?,?)", (year, digest(messages)))
            db.commit()
            reply, usage = call(messages)
            item.update(origin=MODEL, usage=usage, estimated_usd=estimate_usd(usage))
            try:
                choice = json.loads(reply)
                plan = bind(choice, ctx) if policy == "grounded" else choice
                check(plan, ctx)
                if policy == "grounded":
                    item["selection"] = choice
            except (ValueError, TypeError):
                plan = {"tests": [], "reason": "Invalid model response. No tests allocated."}
                item["invalid_response"] = True
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM pending WHERE year=?", (year,))
        check(plan, ctx)
        if frozen is not None and (
            plan != frozen["plan"] or frozen["context_digest"] != digest(ctx)
        ):
            raise ValueError("recorded plan mismatch")
        item["plan"] = plan
        db.execute("INSERT INTO rounds VALUES (?,?,?)", (year, json.dumps(item), digest(item)))
        return item


def summary(rounds):
    completed = [t for r in rounds for t in r["results"]]
    ids = {t["id"] for t in completed}
    return {
        "tests": len(completed),
        "distinct": len(ids),
        "supported": sum(t["status"] == "supported_in_batch" for t in completed),
        "cost_usd": sum(r.get("estimated_usd", 0) for r in rounds),
        "remaining": LIMIT - len(completed) - len(rounds[-1]["plan"]["tests"]),
        "audit_pairs": sum(len(r["batch"]["audit_pairs"]) for r in rounds),
        "agenda": {
            key: {
                "state": "scheduled"
                if key in [t["id"] for t in rounds[-1]["plan"]["tests"]]
                else "paused"
                if key in rounds[-1]["paused"]
                else "available",
                "history": [
                    dict(t, year=r["batch"]["year"])
                    for r in rounds
                    for t in r["results"]
                    if t["id"] == key
                ],
            }
            for key in PAIRS
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("year", type=int, choices=range(2023, 2027))
    parser.add_argument("packet", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--live", action="store_true")
    group.add_argument("--replay", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    key = os.getenv("DEEPSEEK_API_KEY")
    if args.live and not key:
        parser.error("DEEPSEEK_API_KEY required for live planning")
    choices = json.loads(args.replay.read_text()) if args.replay else {}
    if args.replay and choices.get("design") != digest(DESIGN):
        parser.error("incompatible frozen design")
    for policy in POLICIES:
        db = args.directory / f"{policy}.sqlite"
        choice = choices[policy][str(args.year)] if args.replay and args.year < 2026 else None
        client = (lambda m: complete(key, m)) if args.live else None
        advance(db, args.year, args.packet, policy, client, choice)
        with sqlite3.connect(db) as connection:
            rounds = read_rounds(connection)
        result = summary(rounds)
        write_json(args.directory / f"{policy}.json", {"rounds": rounds, "summary": result})
        print(policy, result["tests"], result["distinct"], rounds[-1]["plan"])


if __name__ == "__main__":
    main()
