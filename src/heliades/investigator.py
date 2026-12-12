"""Model proposes studies before each annual block. The evaluator owns observations."""

import json
from statistics import mean

from .campaign import REFERENCE, topics
from .deepseek import MODEL, estimate_usd
from .lab_agent import API, MISSION
from .lab_math import compile_formula, fields, scope
from .lab_papers import search
from .lab_stats import simpler_control
from .survey import digest

COMMON = (
    MISSION
    + "\n"
    + API.split("Output JSON")[0]
    + """
The aim is a repeatable numerical proxy under original and Gaussian-blurred observations.
Invent three distinct short measurements in this JSON format:
{"ideas":[{"question":"...","code":"...","risk":"...","page":1}]}.
Use <=4 lines per script. Only integer page indices into the excerpts.
Use different operations from the existing portfolio. No claims about identified objects.
The first annual batch has no history. Later years bring measurements on previous proposals.
History reports n months, mean original and blurred concordance. Prioritize interpretable repeatability.
"""
)
RESEARCH = """Use control scores and failed tests to formulate competing explanations.
Each history row also contains simple matched control score and status. State one falsifier
in risk. Avoid duplicating the calculation of a competitive control."""
CODING = """Choose promising approaches and improve previous scripts. Include weaknesses
in risk. You may compute simpler alternatives or reuse your own ideas in improved form."""
SEARCH = (
    MISSION
    + """
Propose an English 4-7 word full-text search query on H-alpha image calibration,
quality, structure or morphology for a new study. Output {"query":"..."}."""
)
SELECT = (
    MISSION
    + """
Choose ONE final measurement by its id for transfer to two different stations. Prefer
robust agreement across dates under both original and blurred conditions. Select a
simpler version when more defensible. Never invent a score. Output JSON
{"id":"...", "variant":"original" or "simple","risk":"one limitation"}. You may
abstain by selecting id "none". The simple version reports disk standard deviation
after applying the same largest and smallest Gaussian scales as a bandpass, one
scale as a low pass, or no filtering if none is used."""
)
VERSION = digest([MODEL, COMMON, RESEARCH, CODING, SEARCH, SELECT])


def parse(text):
    try:
        data = json.loads(text)
        json.dumps(data, allow_nan=False)
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError, RecursionError):
        return {}


def memory(pool, arm):
    rows = []
    for key, s in sorted(pool.items()):
        hs = [h for h in s["history"] if "score" in h]
        row = {"id": key, "code": s["code"][:155], "n": len(hs)}
        if hs:
            keys = (
                ("score", "blur", "simple", "simple_blur")
                if arm == "research"
                else ("score", "blur")
            )
            row.update({k: round(mean(h[k] for h in hs), 4) for k in keys})
        if arm == "research":
            row["state"] = s["state"]
        rows.append(row)
    return rows


def normalize(ideas, hits, pool, year):
    import numpy as np

    accepted = {}
    errors = []
    codes = {s["code"] for s in pool.values()}
    if not isinstance(ideas, list):
        return {}, ["missing proposals"]
    # A fixed probe contains no survey pixels.
    probe = fields(np.random.default_rng(150).normal(1, 0.06, (300, 300)))
    for i, item in enumerate(ideas[:3]):
        try:
            if not isinstance(item, dict):
                raise TypeError("expected object")
            for key in ("question", "code", "risk"):
                if not isinstance(item.get(key), str) or not 0 < len(item[key].strip()) <= 400:
                    raise ValueError("invalid " + key)
            page = item.get("page")
            if type(page) is not int or not 1 <= page <= len(hits):
                raise ValueError("unknown reference")
            hit = hits[page - 1]
            code = item["code"].strip()
            if code in codes:
                raise ValueError("duplicate")
            compile_formula(code)(probe)
            codes.add(code)
            accepted[f"q{year}_{i}"] = {
                "question": item["question"],
                "risk": item["risk"],
                "code": code,
                "page": hit["id"],
                "page_digest": hit["page_digest"],
                "origin": MODEL,
                "scope": scope(item["question"]),
            }
        except (TypeError, ValueError) as e:
            errors.append(str(e)[:120])
    return accepted, errors


def seeds():
    return {
        k: {"question": f"Is the {k} proxy repeatable?", "code": v, "origin": "fixed"}
        for k, v in REFERENCE.items()
    }


def ask(billing, client, arm, repeat, stage, system, context):
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ]
    receipt = billing.request(f"{arm}/{repeat}/{stage}", messages, client, estimate_usd)
    return parse(receipt["text"])


def propose(project, year, papers, billing, client):
    events = project.events()
    arm, repeat = project.design["arm"], project.design["repeat"]
    pool = topics(events)
    if not pool:
        project.append("propose/base", {"accepted": seeds(), "errors": []}, events[-1]["seal"])
        events = project.events()
        pool = topics(events)
    name = f"propose/{year}"
    if any(e["name"] == name for e in events) or arm == "fixed":
        return
    prior = memory(pool, arm)
    spec = ask(
        billing,
        client,
        arm,
        repeat,
        f"{year}/query",
        SEARCH,
        {"starting_angle": repeat, "year": year, "prior": prior},
    )
    query = spec.get("query")
    hits = []
    if isinstance(query, str) and len(query) <= 160:
        try:
            hits = search(papers, query)
        except ValueError:
            pass
    if not hits:
        query = "solar calibration seeing contrast"
        hits = search(papers, query)
    context = {
        "angle": repeat,
        "year": year,
        "history": prior,
        "papers": [{"page": i, "text": h["excerpt"][:420]} for i, h in enumerate(hits, 1)],
    }
    answer = ask(
        billing,
        client,
        arm,
        repeat,
        f"{year}/ideas",
        COMMON + (RESEARCH if arm == "research" else CODING),
        context,
    )
    accepted, errors = normalize(answer.get("ideas"), hits, pool, year)
    project.append(
        name,
        {
            "accepted": accepted,
            "errors": errors,
            "query": query,
            "context": digest(context),
            "retrieved": [h["id"] for h in hits],
        },
        events[-1]["seal"],
    )


def nominate(project, billing, client):
    events = project.events()
    if events[-1]["name"] == "lock":
        return events[-1]["body"]
    arm, repeat = project.design["arm"], project.design["repeat"]
    pool = topics(events)
    eligible = {
        k: s
        for k, s in pool.items()
        if sum("score" in h for h in s["history"]) >= 3
        and s["state"] not in ("needs_repair", "uninformative")
    }
    if arm == "fixed":
        choice = {"id": "band", "variant": "original", "risk": "Contrast depends on calibration."}
    else:
        choice = ask(
            billing, client, arm, repeat, "nominate", SELECT, {"options": memory(eligible, arm)}
        )
    key = choice.get("id")
    if (
        not isinstance(key, str)
        or key not in eligible
        or choice.get("variant") not in ("simple", "original")
    ):
        result = {"id": None, "reason": "abstained" if key == "none" else "invalid_selection"}
    else:
        s = eligible[key]
        code = s["code"] if choice["variant"] == "original" else simpler_control(s["code"])
        result = {
            "id": key,
            "variant": choice["variant"],
            "code": code,
            "risk": str(choice.get("risk", ""))[:300],
            "origin": s["origin"],
            "evidence": [h["evidence"] for h in s["history"]],
        }
    project.append("lock", result, events[-1]["seal"])
    return result
