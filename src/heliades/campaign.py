"""Time-ordered research agenda for paired measurements. Scores are not object labels."""

from collections import Counter
from statistics import mean

from .journal import Journal
from .survey import digest

CONTROL = "result=std((gauss(z,2.0)-gauss(z,8.0))[disk])"
AREA = "s=gauss(z,2.0)\nb=gauss(z,8.0)\nc=s-b\nn=std(c[disk])\nf=disk&(c<-2.0*n)&(s<-0.01)\nresult=area(f,6)/area(disk,1)"
REFERENCE = {
    "band": CONTROL,
    "area": AREA,
    "gradient": "result=mean(grad(z)[disk])",
    "bright": "result=mean(z[disk]>0.06)",
    "dark": "result=mean(z[disk]<-0.06)",
    "contrast": "result=std(z[disk])",
    "spread": "result=quantile(z[disk],0.95)-quantile(z[disk],0.05)",
    "asymmetry": "result=abs(mean(z[disk&(y>0)])-mean(z[disk&(y<0)]))",
    "bright_extent": "result=largest(disk&(z>0.06),6)/area(disk,1)",
    "dark_count": "result=count(disk&(z<-0.06),6)",
}
SLOTS = 3
YEARS = tuple(range(2022, 2026))
MONTHS = tuple(f"{y}{m:02}" for y in YEARS for m in range(1, 13))
ARMS = ("fixed", "coding", "research")
REPEATS = ("spatial", "contrast", "morphology")
DESIGN = {
    "study": "heliades-stream-1",
    "months": MONTHS,
    "arms": ARMS,
    "slots": SLOTS,
    "seeds": REFERENCE,
    "replicates": REPEATS,
    "objective": "across-site monthly ordering, descriptive only in development",
    "external": "2017-2020 LE/UD, days 5,12,19,26, at 06 UTC within 45min, dt <=60s",
    "primary": "band over area, one-sided exact month sign excluding ties, n>=12, alpha=.05",
    "agent_metrics": "per locked script: mean monthly aligned and blurred, invalid months scored 0, pairwise results descriptive",
}


def create_project(path, source, arm, repeat, policy_version, bank):
    if arm not in ARMS or repeat not in REPEATS:
        raise ValueError("unregistered arm")
    design = {
        **DESIGN,
        "source": source,
        "arm": arm,
        "repeat": repeat,
        "policy": policy_version,
        "bank": bank,
    }
    return Journal(path, design)


def topics(events):
    """Fold the audit trail. Only scheduled studies accrue evidence."""
    pool = {}
    for e in events:
        row = e["body"]
        if e["name"].startswith("propose/"):
            for key, item in row["accepted"].items():
                if key in pool:
                    raise ValueError("question id reused")
                pool[key] = {**item, "history": [], "state": "new"}
        if e["name"].startswith("observe/"):
            for key, observed in row["measurements"].items():
                study = pool[key]
                study["history"].append({"month": row["month"], **observed, "evidence": e["seal"]})
                study["state"] = state(study["history"])
    return pool


def state(history):
    if history[-1].get("error"):
        return "needs_repair"
    seen = [h for h in history if "score" in h]
    if len(seen) < 3:
        return "gather"
    last = seen[-3:]
    if all(h["ties"] == h["pairs"] for h in last):
        return "uninformative"
    if mean(h["score"] for h in last) < 0.5:
        return "recheck"
    if mean(h["score"] - h["simple"] for h in last) < -0.1:
        return "simplify"
    return "retain"


def metric(study):
    ok = [h for h in study["history"] if "score" in h]
    if not ok:
        return 0.5
    return min(mean(h[k] for h in ok) for k in ("score", "blur"))


def schedule(pool, arm, index):
    """Pre-release allocation. Fixed rotates. Other arms mix exploration and exploitation."""
    names = sorted(pool)
    if arm == "fixed":
        return [names[(SLOTS * index + i) % len(names)] for i in range(SLOTS)]

    def rank(name):
        study = pool[name]
        n = len(study["history"])
        return (-(metric(study) + 0.22 / (1 + n) ** 0.5), n, name)

    candidates = [k for k in names if pool[k]["state"] != "needs_repair"]
    if arm == "research":
        recent = set(MONTHS[max(0, index - 2) : index])
        live = [
            k
            for k in candidates
            if pool[k]["state"] not in {"uninformative", "recheck", "simplify"}
            or pool[k]["history"][-1]["month"] not in recent
        ]
        if len(live) >= SLOTS:
            candidates = live
    if len(candidates) < SLOTS:
        raise ValueError("not enough runnable questions")
    # Reserve one slot for the least exposed question, breaking ties by age.
    explore = min(candidates, key=lambda k: (len(pool[k]["history"]), k))
    return [explore] + sorted((k for k in candidates if k != explore), key=rank)[: SLOTS - 1]


def release(journal, month, read_month, measure):
    """Commit the allocation before invoking the reader, including after a crash."""
    events = journal.events()
    past = [e for e in events if e["name"].startswith("observe/")]
    index = len(past)
    if index >= len(MONTHS) or month != MONTHS[index]:
        raise ValueError("out-of-order or duplicate release")
    pool = topics(events)
    keys = schedule(pool, journal.design["arm"], index)
    plan = {"month": month, "selected": keys, "scripts": {k: digest(pool[k]["code"]) for k in keys}}
    name = "freeze/" + month
    previous = events[-2 if events[-1]["name"] == name else -1]["seal"]
    seal = journal.append(name, plan, previous)
    batch = read_month(month)
    if batch["month"] != month:
        raise ValueError("different month")
    seen = {d for e in past for d in e["body"]["ids"]}
    ids = batch["ids"]
    if set(ids) & seen or len(ids) != len(set(ids)):
        raise ValueError("reused exposure")
    results = {}
    for k in keys:
        if len(ids) < 2:
            results[k] = {"missing": True}
            continue
        try:
            results[k] = measure(batch, pool[k]["code"])
        except ValueError as exc:
            results[k] = {"error": str(exc)[:120]}
    body = {
        "month": month,
        "ids": ids,
        "source": batch["source"],
        "plan": seal,
        "measurements": results,
    }
    journal.append("observe/" + month, body, seal)
    return body


def overview(events):
    pool = topics(events)
    observations = [e["body"] for e in events if e["name"].startswith("observe/")]
    history = [h for q in pool.values() for h in q["history"]]
    return {
        "months": len(observations),
        "topics": len(pool),
        "allocations": len(history),
        "scored": sum("score" in h for h in history),
        "missing": sum("missing" in h for h in history),
        "errors": sum("error" in h for h in history),
        "states": dict(Counter(s["state"] for s in pool.values())),
        "last_seal": events[-1]["seal"],
    }


def report(journal, out):
    from .data import write_json

    events = journal.events()
    out.mkdir(parents=True, exist_ok=True)
    write_json(
        out / "record.json",
        {"summary": overview(events), "questions": topics(events), "events": events},
    )
    return overview(events)
