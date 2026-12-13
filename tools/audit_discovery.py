"""Verify a frozen solar run against recomputed results, excluding billing and event IDs."""

import argparse
import json
from pathlib import Path

from heliades.discovery_report import conclusion
from heliades.research_graph import research_graph
from heliades.survey import digest


def signatures(report):
    events = report["events"]
    graph = research_graph(events)
    # Older journals predate the graph export. Verify every graph that is present.
    if "graph" in report and report["graph"] != graph:
        raise ValueError("research graph differs from journal")
    checked = {event["name"]: event for event in events}
    if (
        not events
        or events[-1]["name"] != "finish"
        or checked["project"]["body"]["type"] != "discovery-v1"
    ):
        raise ValueError("incomplete discovery project")
    summary = checked["finish"]["body"]
    if any(report[k] != v for k, v in summary.items()):
        raise ValueError("report differs from final journal event")
    results = {
        "config": digest(checked["project"]["body"]["config"]),
        "decision": digest(summary["decision"]),
    }
    for name, event in checked.items():
        if name == "lessons":
            results[name] = digest(event["body"])
        if name == "literature":
            body = event["body"]
            results[name] = digest(
                [body["query"], [(h["id"], h["page_digest"]) for h in body["hits"]]]
            )
        if name.startswith(("explore/", "decide/", "propose/")):
            results[name] = digest(event["body"])
    if summary["decision"]["action"] == "confirm":
        protocol = checked["freeze"]["body"].copy()
        selected = checked["explore/" + protocol["candidate"]]
        if protocol.pop("development_evidence") != selected["seal"]:
            raise ValueError("invalid development evidence")
        if summary["confirmation_evidence"] != checked["confirm"]["seal"]:
            raise ValueError("invalid confirmation evidence")
        if report["outcome"] != checked["confirm"]["body"]:
            raise ValueError("invalid confirmation result")
        if report["status"] != report["outcome"]["status"]:
            raise ValueError("inconsistent verdict")
        expected = conclusion(protocol, report["outcome"], checked["confirm"]["seal"])
        if report["conclusion"] != expected:
            raise ValueError("conclusion differs from measurements")
        results["protocol"] = digest(protocol)
        results["confirmation"] = digest(report["outcome"])
    elif report["outcome"] != {
        "status": summary["status"],
        "reason": summary["decision"]["reason"],
    }:
        raise ValueError("invalid stop reason")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--expected", type=Path)
    args = parser.parse_args()
    computed = signatures(json.loads(args.report.read_text()))
    if args.expected and computed != json.loads(args.expected.read_text()):
        parser.error("replay differs from the registered study")
    print(json.dumps(computed, sort_keys=True, indent=2))
