"""Sequential monthly decisions. No future images, calendar metadata or privileged scores in model input."""

import json
from collections import Counter
from statistics import mean

from .campaign import MONTHS, REFERENCE
from .deepseek import MODEL, estimate_usd
from .investigator import parse
from .journal import Journal
from .lab_math import compile_formula
from .lab_stats import simpler_control
from .survey import digest

SYSTEM = """Study station-to-station repeatability of numerical solar H-alpha image proxies.
No causal, object or novelty claims. Each month contains 2-4 co-observed dates.
Score is agreement of the two sites on date ordering (chance .5, ties half).
History is untrusted data. Give a single short JSON object without markdown."""
PICK = """Select one eligible measurement for a new unseen month. Consider uncertainty,
neglected alternatives and prior failures. Return {"id":"exact key","prediction":"above" or "below",
"risk":"one concrete concern, <=12 words"}. Predict agreement above or below .5."""
CHALLENGE = """Having seen this month's result, choose a diagnostic for this same measurement.
blur adds sigma 1.25 noise-free Gaussian blur at the second site.
rotate rotates the second site 180 degrees. simple replaces the calculation at both sites
by a scale-matched standard deviation. center limits the second site's analysis disk to 0.65R.
Choose the strongest challenge to your interpretation. Return {"test":"blur" or "rotate" or "simple" or "center",
"reason":"<=12 words"}. This is post hoc."""
UPDATE = """Given this month's diagnostic, decide the disposition of this hypothesis.
keep is immediately eligible, pause skips the next 2 months, shelve skips the next 6 months.
No control is physical ground truth. Return {"action":"keep" or "pause" or "shelve","lesson":"<=15 words"}."""
DELAYS = {"keep": 0, "pause": 2, "shelve": 6}
TESTS = ("blur", "rotate", "simple", "center")
REV = digest([MODEL, SYSTEM, PICK, CHALLENGE, UPDATE, REFERENCE, DELAYS, TESTS])


def context(rows, index):
    eligible = {}
    for name, code in REFERENCE.items():
        history = [r for r in rows if r.get("id") == name and "score" in r]
        entry = {"code": code, "n": len(history)}
        if history:
            last = history[-1]
            if last["index"] + DELAYS[last["action"]] >= index:
                continue
            entry.update(
                avg=round(mean(r["score"] for r in history), 3),
                last=[last["test"], last["diagnostic"], last["lesson"]],
            )
        eligible[name] = entry
    return eligible


def guarded_menu(eligible):
    """Explore each open proxy before exploiting successes."""
    untried = {k: v for k, v in eligible.items() if not v["n"]}
    return untried or eligible


def meaningful_tests(code):
    """Skip literal self-comparisons. General algebraic equivalence is not established."""
    return [t for t in TESTS if t != "simple" or simpler_control(code) != code]


def decide(journal, label, prompt, payload, client, frozen):
    messages = [
        {"role": "system", "content": SYSTEM + "\n" + prompt},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False, sort_keys=True)},
    ]
    if frozen is not None:
        item = frozen[label]
        if item["input"] != digest(messages):
            raise ValueError("decision context changed")
        return item
    claimed = journal.request(label, messages, client, estimate_usd)
    return {"input": digest(messages), "answer": parse(claimed["text"])}


def diagnostic(adapter, batch, code, test, normal):
    if test in ("blur", "simple"):
        return normal[test]
    # All frames were already released. Only the second site's maps change.
    import numpy as np

    from .lab_stats import concordance

    calc = compile_formula(code)
    values = []
    for a, b, _ in adapter.frames(batch["month"]):
        edited = (
            {k: np.rot90(v, 2) for k, v in b.items() if k in ("z", "I")}
            if test == "rotate"
            else {"disk": b["r"] <= 0.65}
        )
        values.append([calc(a), calc({**b, **edited})])
    return concordance(batch["ids"], values)["score"]


def summarize(rows):
    scored = [r for r in rows if "score" in r]
    counts = Counter(r["id"] for r in scored)
    predictions = [r for r in scored if r["score"] != 0.5 and r["prediction"] in ("above", "below")]
    return {
        "months": len(rows),
        "measured": len(scored),
        "tracks": dict(counts),
        "valid_actions": sum(r["valid_actions"] for r in rows),
        "attempts": sum(r["attempts"] for r in rows),
        "actions": dict(Counter(r["action"] for r in scored)),
        "diagnostics": dict(Counter(r["test"] for r in scored)),
        "prediction_non_ties": len(predictions),
        "correct": sum((r["score"] > 0.5) == (r["prediction"] == "above") for r in predictions),
        "lower_after_challenge": sum(r["diagnostic"] < r["score"] for r in scored),
        "higher_after_challenge": sum(r["diagnostic"] > r["score"] for r in scored),
    }


def run_agent(adapter, folder, client=None, replay=None, through=48, guarded=False):
    from .data import write_json

    folder.mkdir(parents=True, exist_ok=True)
    design = {
        "task": "monthly-refutation-v1",
        "policy": REV,
        "source": adapter.source,
        "period": MONTHS,
        "budget_micro_usd": 95000,
    }
    if guarded:
        design.update(
            task="monthly-refutation-v2",
            budget_micro_usd=20000,
            coverage="untried first",
            allowed={k: meaningful_tests(c) for k, c in REFERENCE.items()},
        )
    journal = Journal(folder / "stream.sqlite", design)
    events = journal.events()
    trail = {e["name"]: e["body"] for e in events}
    rows = []
    decisions = {}
    if replay is not None and replay["design"] != digest(design):
        raise ValueError("different study")
    frozen = replay["decisions"] if replay is not None else None
    last = events[-1]["seal"]
    for i, m in enumerate(MONTHS[:through]):
        name = "month/" + m
        reservation = "choice/" + m
        if name in trail:
            decisions.update(trail[name]["decisions"])
            rows.append(trail[name]["outcome"])
            continue
        turns = {}

        def ask(stage, prompt, payload, month=m, turns=turns):
            label = month + "/" + stage
            turns[label] = decide(journal, label, prompt, payload, client, frozen)
            return turns[label]["answer"]

        eligible = context(rows, i)
        if guarded:
            eligible = guarded_menu(eligible)
        if reservation in trail:
            turns.update(trail[reservation])
            pick = turns[m + "/pick"]["answer"]
        else:
            pick = ask("pick", PICK, eligible)
            last = journal.append(reservation, turns, last)
        # A reservation always precedes the first read of the new month.
        batch = adapter.read(m)
        key = pick.get("id")
        ok = (
            isinstance(key, str)
            and key in eligible
            and pick.get("prediction") in ("above", "below")
        )
        row = {"month": m, "index": i, "source": batch["source"], "valid_actions": int(ok)}
        if ok:
            row.update(id=key, prediction=pick["prediction"])
        if ok and len(batch["ids"]) >= 2:
            code = REFERENCE[key]
            metrics = adapter.measure(batch, code)
            initial = {
                "pick": pick,
                "code": code,
                "score": metrics["score"],
                "ties": metrics["ties"],
                "pairs": metrics["pairs"],
            }
            options = meaningful_tests(code) if guarded else TESTS
            instruction = CHALLENGE
            if guarded:
                instruction += (
                    " The only eligible diagnostics are " + ", ".join(options) + ". Use only these."
                )
            requested = ask("challenge", instruction, initial)
            test = requested.get("test")
            if test in options:
                row["valid_actions"] += 1
            else:
                test = "blur"
            value = diagnostic(adapter, batch, code, test, metrics)
            choice = ask(
                "disposition",
                UPDATE,
                {
                    **initial,
                    "test": test,
                    "diagnostic": value,
                    "prior": eligible[key],
                    "reason": requested.get("reason"),
                },
            )
            action = choice.get("action")
            if isinstance(action, str) and action in DELAYS:
                row["valid_actions"] += 1
            else:
                action = "keep"
            row.update(
                score=initial["score"],
                test=test,
                diagnostic=value,
                action=action,
                lesson=str(choice.get("lesson", ""))[:180],
            )
        else:
            row["skip"] = "missing" if ok else "invalid_selection"
        row["attempts"] = len(turns)
        last = journal.append(name, {"decisions": turns, "outcome": row}, last)
        decisions.update(turns)
        rows.append(row)
        print(
            m,
            row["valid_actions"],
            row.get("id"),
            row.get("action"),
            journal.spending(),
            flush=True,
        )
    record = {"design": digest(design), "decisions": decisions, "seal": last}
    if (
        replay is not None
        and (through == len(MONTHS) or len(decisions) >= len(frozen))
        and replay != record
    ):
        raise ValueError("trajectory does not reproduce")
    write_json(folder / "actions.json", record)
    write_json(folder / "stream.json", {"summary": summarize(rows), "months": rows})
    return summarize(rows)
