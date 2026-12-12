"""Reconstruct the inputs to each decision separately from journal chronology."""

from .survey import digest


def research_graph(events):
    nodes = {}
    measurements = []
    previous = None
    last_decision = None
    latest_proposal = None
    for index, event in enumerate(events):
        name = event["name"]
        body = event["body"]
        if name in nodes or digest([index, previous, name, body]) != event["seal"]:
            raise ValueError("changed event chain")
        previous = event["seal"]
        stage = name.split("/")[0]
        node = {"seal": previous}
        if name == "project":
            parents = []
        elif name == "lessons":
            if digest(body) != events[0]["body"].get("lessons_sha256"):
                raise ValueError("lesson fingerprint changed")
            parents = ["project"]
            node["sources"] = {k: v["evidence"] for k, v in body["cards"].items()}
        elif name == "literature":
            parents = ["project"]
            node["pages"] = [hit["id"] for hit in body["hits"]]
        elif stage == "propose":
            parents = ["literature" if "literature" in nodes else "project"]
            if "lessons" in nodes:
                parents.append("lessons")
                node["citations"] = {k: v["lesson"] for k, v in body["accepted"].items()
                                     if "lesson" in v}
            if last_decision:
                parents.append(last_decision)
            if latest_proposal and name == "propose/3":
                parents.extend([latest_proposal, *measurements])
            latest_proposal = name
            node["rejections"] = body["rejected"]
        elif stage == "explore":
            parents = ["propose/" + name.split("/")[1]]
            measurements.append(name)
        elif stage == "decide":
            parents = [latest_proposal, *measurements]
            node["action"] = body["action"]
            last_decision = name
        elif name == "freeze":
            selected = "explore/" + body["candidate"]
            if nodes[selected]["seal"] != body["development_evidence"]:
                raise ValueError("invalid development reference")
            parents = [last_decision, selected]
        elif name == "confirm":
            parents = ["freeze"]
        elif name == "finish":
            if "confirm" in nodes:
                parents = ["confirm"]
            else:
                # A no-proposal stop or an exhausted budget has no final model decision.
                parents = [events[index - 1]["name"]]
            node["status"] = body["status"]
        else:
            raise ValueError("unknown discovery stage")
        if any(parent not in nodes for parent in parents):
            raise ValueError("missing or forward research dependency")
        node["depends_on"] = parents
        if stage in ("explore", "confirm"):
            node["status"] = body["status"]
            node["counterexamples"] = [
                group
                for group, row in body.get("measurements", {}).items()
                if row["effect"] < -1e-12
            ]
        nodes[name] = node
    return nodes


def review(events, changed):
    """Conservative downstream review. No confirmation set is reopened."""
    graph = research_graph(events)
    if changed not in graph:
        raise ValueError("unknown evidence node")
    affected = {changed}
    for name, node in graph.items():
        if affected.intersection(node["depends_on"]):
            affected.add(name)
    return {
        "changed": changed,
        "evidence": graph[changed]["seal"],
        "recheck": [name for name in graph if name in affected and name != changed],
        "conclusion": "review_required" if "finish" in affected else "unaffected",
    }
