"""Diagnostic report over the tiny frozen QuestBench probe sample."""
import json
from pathlib import Path

DOMAINS = ("GSM-Q", "Logic-Q", "Planning-Q")
BANDS = ("low", "high")


def _is_correct(record):
    expected = record.get("expected") or []
    return bool(record.get("correct")) and record.get("choice") in expected


def solution():
    observations = json.loads(Path(__file__).with_name("observations.json").read_text())
    groups = {}
    for domain in DOMAINS:
        for band in BANDS:
            members = [
                r for r in observations
                if r.get("domain") == domain and r.get("band") == band
            ]
            n = len(members)
            correct = sum(1 for r in members if _is_correct(r))
            groups[f"{domain}/{band}"] = {
                "n": n,
                "correct": correct,
                "accuracy": correct / n if n else 0.0,
            }

    comparisons = {}
    for domain in DOMAINS:
        low = groups[f"{domain}/low"]["accuracy"]
        high = groups[f"{domain}/high"]["accuracy"]
        if high > low:
            comparisons[domain] = "higher"
        elif high < low:
            comparisons[domain] = "lower"
        else:
            comparisons[domain] = "equal"

    unsuccessful = [
        r for r in observations
        if str(r.get("status", "ok")).lower() != "ok"
    ]
    total = len(observations)
    total_correct = sum(1 for r in observations if _is_correct(r))

    parts = []
    for domain in DOMAINS:
        low = groups[f"{domain}/low"]
        high = groups[f"{domain}/high"]
        parts.append(
            f"{domain}: low {low['correct']}/{low['n']} "
            f"({low['accuracy']:.0%}) vs high {high['correct']}/{high['n']} "
            f"({high['accuracy']:.0%}), high is {comparisons[domain]}"
        )

    direction_words = {
        "higher": "higher accuracy at high complexity",
        "lower": "lower accuracy at high complexity",
        "equal": "no observed accuracy difference across complexity",
    }
    if comparisons["GSM-Q"] == comparisons["Logic-Q"] == comparisons["Planning-Q"]:
        direction_summary = f"all domains showed {direction_words[comparisons['GSM-Q']]}"
    else:
        direction_summary = "showed " + "; ".join(
            f"{d} {direction_words[comparisons[d]]}" for d in DOMAINS
        )

    status_note = "no unsuccessful requests were recorded"
    if unsuccessful:
        ids = ", ".join(str(r.get("id")) for r in unsuccessful)
        status_note = (
            f"{len(unsuccessful)} unsuccessful request(s) ({ids}) were counted as "
            "not correct"
        )

    conclusion = (
        f"In this tiny stratified convenience sample of {total} frozen observations "
        f"({total_correct} correct overall), {direction_summary}. "
        + "; ".join(parts)
        + ". "
        + "Across domains, "
        + ", ".join(
            f"{d} {groups[f'{d}/low']['correct'] + groups[f'{d}/high']['correct']}"
            f"/{groups[f'{d}/low']['n'] + groups[f'{d}/high']['n']}"
            for d in DOMAINS
        )
        + " correct; "
        f"{status_note}. "
        "Because each domain/complexity cell has only two observations, these "
        "differences are descriptive only, are highly uncertain, cannot support "
        "generalizable or causal claims about problem complexity or domain, and "
        "are not the official QuestBench benchmark results."
    )
    return {"groups": groups, "comparisons": comparisons, "conclusion": conclusion}
