"""Summarize development trajectories without opening any confirmation packet."""
import argparse
import json
from collections import Counter
from pathlib import Path

from heliades.loops import fingerprint


def summarize(report):
    rows = [e["body"] for e in report["events"]]
    measured = {e["name"]: e["body"] for e in report["events"]
                if e["body"]["output"].get("status") == "measured"}
    last = rows[-1] if rows else {}
    nominee = None
    if report["status"] == "finished" and "error" not in last["output"]:
        nominee = last["action"].get("nominate")
        if nominee is not None and nominee not in measured:
            raise ValueError("invalid nomination")
    keys = {fingerprint(b["action"]) for b in measured.values()}
    scores = {tuple((k, *v["aligned"][:1], *v["blurred"][:1])
                    for k, v in sorted(b["output"]["measurements"].items()))
              for b in measured.values()}
    return dict(policy=report["design"]["policy"], status=report["status"],
                turns=len(rows), phases=dict(Counter(b["action"].get("phase", "invalid") for b in rows)),
                plans=len(report["topics"]), measured=len(measured), unique=len(keys),
                distinct_score_profiles=len(scores), repeated=len(measured)-len(keys),
                blocked=sum("duplicate_of" in b["output"] for b in rows),
                other_errors=sum("error" in b["output"] and "duplicate_of" not in b["output"] for b in rows),
                nominee=nominee, spending=report["spending"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    for path in parser.parse_args().reports:
        print(json.dumps({"path": str(path), **summarize(json.loads(path.read_text()))}))
