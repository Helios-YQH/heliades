"""Second pass with compact actions, explicit failed-study memory and a separate critique."""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .data import sha256, write_json
from .deepseek import MODEL, complete
from .lab_agent import API, ARMS, DECIDE, LIMIT, RESERVE, REVIEW, request, textfield
from .lab_math import scope
from .lab_papers import pages, search
from .lab_stats import challenge, compact, experiment
from .survey import digest

NEW = """A previous set of studies converged on filament chirality without measuring it.
Choose a different H-alpha solar morphology question. You may use dark or bright
features, scale or spatial distribution. Choose a simple interpretable scalar
that might survive instrumental changes. Distinguish solar signal from seeing.
Use JSON {"question":"one sentence","query":"4 English search terms"}."""
SHORT = (
    API.split("Output JSON")[0]
    + """Use at most 5 assignments and 160 tokens.
Do NOT assign to I,z,r,x,y,disk. Do NOT use np. Do not index a 1D array.
Return ONLY {"page":1,"code":"...","risk":"one limitation"}. Page is the
1-based index in the supplied excerpts. Use a proxy you can actually compute.
Do not force a chirality measurement or claim labels."""
)


def memory_record(r):
    return {
        "name": r["name"],
        "status": r["status"],
        "question": str(r["log"][0].get("action", {}).get("question", ""))[:180],
        "lessons": [v.get("error", v.get("metrics")) for v in r["trials"].values()],
    }


def retry(name, parents, source, out, corpus, run, history, call):
    path = out / (name + ".json")
    signature = digest([name, parents, source, history, [(d, p, digest(t)) for d, p, t in corpus]])
    if path.exists():
        state = json.loads(path.read_text())
        if state["signature"] != signature or state["status"] in ("active", "pending"):
            raise ValueError("change or unresolved request")
        return state
    state = {
        "name": name,
        "signature": signature,
        "source": source,
        "memory": history,
        "parents": parents,
        "log": [],
        "status": "active",
        "estimated_usd": 0.0,
        "trials": {},
        "model": MODEL,
    }

    def ask(stage, prompt, ctx):
        return request(state, path, stage, prompt, ctx, call)

    def stop(status):
        state["status"] = status
        write_json(path, state)
        return state

    idea = ask("search", NEW, {"past": history, "study": name})
    if state["status"] == "provider_error":
        return state
    try:
        hits = search(corpus, textfield(idea, "query", 180))
        if not hits:
            raise ValueError("no articles")
        question = textfield(idea, "question")
    except ValueError:
        return stop("bad_query")
    state["sources"] = [{k: h[k] for k in ("id", "page_digest")} for h in hits]
    context = {
        "question": question,
        "scope": scope(question),
        "papers": [{"page": i, "excerpt": h["excerpt"]} for i, h in enumerate(hits, 1)],
    }
    for stage in ("original", "revised"):
        if stage == "revised":
            review = ask(
                "review",
                REVIEW,
                {"first": state["trials"]["original"], "question": question, "papers": hits},
            )
            if state["status"] == "provider_error":
                return state
            context.update(first=state["trials"]["original"], review=review)
        prompt = (
            SHORT
            if stage == "original"
            else SHORT + " Address the review. Make a distinct, short repair or alternative."
        )
        action = ask(stage, prompt, context)
        if state["status"] == "provider_error":
            return state
        trial = {}
        state["trials"][stage] = trial
        try:
            index = action.get("page")
            if type(index) != int or not 1 <= index <= len(hits):
                raise ValueError("choose a listed page index")
            code = textfield(action, "code", 1600)
            trial["program"] = {
                "reference": hits[index - 1]["id"],
                "code": code,
                "risk": textfield(action, "risk"),
                "question": question,
            }
            if stage == "revised" and code == state["trials"]["original"].get("program", {}).get(
                "code"
            ):
                raise ValueError("unchanged program")
            trial["scope"] = scope(question)
            trial["metrics"] = compact(run(code))
            if trial["metrics"]["constant"]:
                raise ValueError("constant")
            trial["simpler"] = challenge(code, trial["metrics"], run)
        except ValueError as exc:
            trial["error"] = str(exc)[:180]
    valid = {k: t for k, t in state["trials"].items() if "error" not in t}
    if not valid:
        return stop("no_valid_program")
    decision = ask("freeze", DECIDE, {"valid": valid, "review": review})
    if state["status"] == "provider_error":
        return state
    if decision.get("id") == "none":
        return stop("abstained")
    try:
        chosen = textfield(decision, "id")
        if chosen not in valid:
            raise ValueError("bad choice")
        textfield(decision, "limitation")
        textfield(decision, "next")
    except ValueError:
        return stop("invalid_decision")
    state.update(chosen=chosen, decision=decision)
    return stop("frozen")


def schedule(dev, papers, previous, out, call):
    raws = [previous / (name + ".json") for name in ARMS]
    states = [json.loads(path.read_text()) for path in raws]
    if any(s["status"] in ("pending", "active", "provider_error") for s in states):
        raise ValueError("audit unresolved first pass")
    if sum(s["estimated_usd"] for s in states) + 5 * len(ARMS) * RESERVE > LIMIT:
        raise ValueError("budget exhausted")
    with np.load(dev) as data:
        source = str(data["source"])
        if (
            str(data["split"]) != "dev"
            or any(r["source"] != source for r in states)
            or any(d[:4] not in ("2021", "2022", "2023") for d in data["dates"])
        ):
            raise ValueError("unrelated packet")
        run = experiment(data["images"], data["dates"])
    out.mkdir(exist_ok=True, parents=True)
    parents = [sha256(path) for path in raws]
    memory = [memory_record(s) for s in states]
    completed = []
    for batch in (ARMS[:2], ARMS[2:]):
        snapshot = memory.copy()

        def execute(n, prior=snapshot):
            return retry(n, parents, source, out, papers, run, prior, call)

        with ThreadPoolExecutor(max_workers=2) as pool:
            records = list(pool.map(execute, batch))
        memory.extend(memory_record(s) for s in records)
        completed.extend(records)
    write_json(out / "memory.json", memory)
    return [(s["name"], s["status"], s["estimated_usd"]) for s in completed]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("dev", "papers", "previous", "out"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        parser.error("requires DEEPSEEK_API_KEY")
    papers = list(pages(args.papers, json.loads(Path("configs/lab/sources.json").read_text())))
    print(schedule(args.dev, papers, args.previous, args.out, lambda m: complete(key, m)))
