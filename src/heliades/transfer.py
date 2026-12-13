"""Development-only lessons and one-turn handoff for an external model client."""

import json
from pathlib import Path

from .research_graph import research_graph
from .solar_discovery import STUDIES, SolarStudies
from .survey import digest


def lessons(report, inputs):
    """Use only measurements on the same development bytes under the same rules."""
    events = report["events"]
    graph = research_graph(events)
    if not events or events[0]["name"] != "project" or events[-1]["name"] != "finish":
        raise ValueError("incomplete lesson source")
    design = events[0]["body"]
    if design["type"] != "discovery-v1" or design["policy"] != SolarStudies.version:
        raise ValueError("stale lesson policy")
    by_name = {event["name"]: event["body"] for event in events}
    cards = {}
    for name, node in graph.items():
        if not name.startswith("explore/"):
            continue
        key = name.split("/", 1)[1]
        plan = by_name[node["depends_on"][0]]["accepted"][key]
        study = plan["study"]
        instrument = STUDIES[study][0]
        source = design["config"]["inputs"][instrument]["development"]["sha256"]
        if instrument not in inputs or inputs[instrument]["development"]["sha256"] != source:
            continue
        result = by_name[name]
        if result.get("source_sha256", source) != source:
            raise ValueError("lesson measurement source changed")
        # Do not import explanations, raw errors, references, decisions or held-out results.
        cards[key] = {
            "study": study,
            "parameters": plan["parameters"],
            "status": result["status"],
            "mean_effect": result.get("mean_effect"),
            "signs": [result.get(k) for k in ("wins", "losses", "ties")],
            "negative_groups": node["counterexamples"][:3],
            "evidence": node["seal"],
        }
    if not cards:
        raise ValueError("no matching development evidence")
    return {"version": 1, "source": graph["project"]["seal"], "cards": cards}


class AwaitingReply(Exception):
    """No model dispatch. Return the current prompt to a supervised caller."""


def exchange(journal, out, name, messages):
    request = digest([journal.design, name, messages])
    path = Path(out) / (request + ".json")
    with journal.transaction() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS turns
            (name TEXT PRIMARY KEY, request TEXT, action TEXT, seal TEXT)""")
        row = db.execute("SELECT request,action,seal FROM turns WHERE name=?", (name,)).fetchone()
        if row:
            if row[0] != request or row[2] != digest([name, request, row[1]]):
                raise ValueError("external turn changed")
            return json.loads(row[1])
        if not path.exists():
            raise AwaitingReply({"status": "awaiting_reply", "step": name,
                                 "reply_file": str(path), "messages": messages})
        if path.stat().st_size > 8192:
            raise ValueError("oversized external action")
        body = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(body, dict):
            raise ValueError("expected a JSON action")
        raw = json.dumps(body, allow_nan=False, sort_keys=True)
        db.execute("INSERT INTO turns VALUES (?,?,?,?)",
                   (name, request, raw, digest([name, request, raw])))
        return body
