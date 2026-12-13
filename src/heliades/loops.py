"""Local action equivalence. Never evaluate model text to identify repetitions."""
import ast
from .survey import digest


def bind_single(action, topics):
    """Only non-destructive reads and measurements can inherit the sole active id."""
    if "id" not in action and action.get("op") in ("run", "measure", "search", "recall"):
        active = [k for k, v in topics.items() if v["state"] == "active"]
        if len(active) == 1:
            return {**action, "id": active[0]}
    return action


def syntax(source, *, formula=False):
    try:
        tree = ast.parse(source)
        if formula:
            # Rename private temporaries only, keeping the scientific inputs intact.
            aliases = {}
            for stmt in tree.body:
                if not isinstance(stmt, ast.Assign) or not isinstance(stmt.targets[0], ast.Name):
                    return source
                for node in ast.walk(stmt.value):
                    if isinstance(node, ast.Name) and node.id in aliases:
                        node.id = aliases[node.id]
                target = stmt.targets[0]
                if target.id != "result":
                    target.id = aliases.setdefault(target.id, f"@{len(aliases)}")
        return ast.dump(tree, include_attributes=False)
    except (SyntaxError, TypeError, ValueError, RecursionError):
        return source


def fingerprint(action):
    op = action.get("op")
    if op == "measure" and isinstance(action.get("formula"), str):
        return digest([op, action.get("study"), syntax(action["formula"], formula=True)])
    if op == "run" and isinstance(action.get("files"), dict):
        return digest([op, {k: syntax(v) for k, v in action["files"].items()}])
    return None


def previous_success(action, events):
    key = fingerprint(action)
    if key:
        for event in events[1:]:
            body = event["body"]
            if "error" not in body["output"] and key == fingerprint(body["action"]):
                return event["name"]
    return None
