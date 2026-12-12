"""Derive a scoped conclusion and follow-up from measured groups alone."""

from statistics import mean


def conclusion(protocol, result, evidence):
    status = result["status"]
    rows = result.get("measurements", {})
    negatives = [group for group, row in rows.items() if row["effect"] < -1e-12]
    summary = {
        "criterion": protocol["rule"]["comparison"],
        "evidence": evidence,
        "status": status,
        "scope": protocol["rule"]["scope"],
        "counterexamples": negatives,
        "limits": [protocol["rule"]["assumption"]],
    }
    if protocol["plan"]["study"] == "timing":
        summary["limits"].append(
            "Timestamps alone cannot verify hardware synchronization."
        )
    else:
        summary["limits"].append(
            "Image ordering cannot identify solar objects or rule out shared observing conditions."
        )
    if len(rows) > 1:
        effects = [row["effect"] for row in rows.values()]
        leave_one_out = [
            mean(effects[:i] + effects[i + 1 :]) for i in range(len(effects))
        ]
        summary["leave_one_group_out_mean_range"] = [
            min(leave_one_out),
            max(leave_one_out),
        ]
    summary["next_action"] = {
        "measurement_failed": "Inspect the failed formula on development inputs before a new study.",
        "insufficient_data": "Seek more independent groups under a fresh protocol.",
        "criterion_met": "Review confounding and replicate on new observations.",
        "criterion_not_met": "Review counterexamples before formulating a new hypothesis.",
    }[status]
    return summary
