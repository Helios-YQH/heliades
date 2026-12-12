"""Select on 2023 before scoring 2024-25. All trial scripts operate one image at a time."""

import argparse
import json
import statistics
from pathlib import Path

from heliades.cv import compare, packet, score
from heliades.cv_agent import ARMS, BASELINES, concise, load_pins
from heliades.data import write_json
from heliades.survey import digest

REFERENCES = (*BASELINES, "radial", "radial_symmetric")
METHOD = "gong-match-macro-v1"


def freeze_experiment(runs):
    proposals = {}
    origin = set()
    for arm in ARMS:
        record = json.loads((runs / arm / "trajectory.json").read_text())
        origin.add(record["source"])
        if record["name"] != arm or record["status"] in ("pending", "active"):
            raise ValueError("study unfinished or wrong arm")
        if record["status"] != "frozen":
            continue
        winner = record["winner"]
        attempts = {entry["id"]: entry for entry in record["turns"]}
        trial = attempts[winner["id"]]
        if (
            trial["action"]["script"] != winner["script"]
            or "balanced" not in trial["feedback"]
            or record["turns"][-1]["action"].get("id") != winner["id"]
        ):
            raise ValueError("missing trial evidence")
        proposals[arm] = {k: winner[k] for k in ("id", "hypothesis", "script", "limitation")}
    if len(origin) != 1 or not proposals:
        raise ValueError("no common set of model-frozen scripts")
    return {"source": origin.pop(), "scripts": proposals}


def inputs(folder, split):
    return packet(folder, load_pins(folder, split), split)


def overview(data):
    groups = data["groups"]
    return {
        "pairs": len(data["dates"]),
        "eligible_pairs": sum(map(len, groups)),
        "months": [data["dates"][g[0]][:6] for g in groups],
        "sizes": list(map(len, groups)),
        "chance": statistics.mean(1 / len(g) for g in groups),
        "median_offset_s": statistics.median(data["offsets"]),
        "source": data["source"],
    }


def bench(data, scripts):
    scores = {ref: score(data, reference=ref) for ref in REFERENCES}
    for arm, trial in scripts.items():
        if arm not in ARMS:
            raise ValueError("unknown experiment")
        scores[arm] = score(data, trial["script"])
    return {"inputs": overview(data), "scores": scores}


def pick(scores, names):
    return min(names, key=lambda key: (-scores[key]["balanced"], key))


def lock(proposals, validation):
    scores = validation["scores"]
    return {
        "method": METHOD,
        "proposals": digest(proposals),
        "validation": digest(validation),
        "agent": pick(scores, proposals["scripts"]),
        "baseline": pick(scores, REFERENCES),
    }


def evaluate(folder, proposals, selection, seal):
    if lock(proposals, selection) != seal:
        raise ValueError("selection or scripts changed")
    data = inputs(folder, "test")
    result = bench(data, proposals["scripts"])
    scores = result["scores"]
    result["primary"] = compare(scores[seal["agent"]], scores[seal["baseline"]])
    result["seal"] = seal
    return result


def prepare(folder, proposals, out):
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "scripts.json", proposals)
    validation = bench(inputs(folder, "select"), proposals["scripts"])
    write_json(out / "selection.json", validation)
    seal = lock(proposals, validation)
    write_json(out / "seal.json", seal)
    return seal


def replay(folder, registered, out):
    proposals = json.loads((registered / "scripts.json").read_text())
    expected = json.loads((registered / "seal.json").read_text())
    pins = json.loads((registered / "pins.json").read_text())
    for split in ("dev", "select", "test"):
        current = load_pins(folder, split)
        if any(pins.get(k) != v for k, v in current.items()):
            raise ValueError("archive metadata does not match frozen pins")
    dev = inputs(folder, "dev")
    if proposals["source"] != dev["source"]:
        raise ValueError("development input changed")
    seal = prepare(folder, proposals, out)
    if seal != expected:
        raise ValueError("validation ranking or input changed")
    write_json(out / "development.json", bench(dev, proposals["scripts"]))
    return publish(folder, out)


def publish(folder, out):
    path = out / "test.json"
    if path.exists():
        raise ValueError("use a fresh replay directory")
    scripts, validation, seal = [
        json.loads((out / (name + ".json")).read_text())
        for name in ("scripts", "selection", "seal")
    ]
    result = evaluate(folder, scripts, validation, seal)
    write_json(path, result)
    return {
        "inputs": result["inputs"],
        "primary": result["primary"],
        "scores": {k: concise(v) for k, v in result["scores"].items()},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("freeze", "test", "replay"))
    p.add_argument("folder", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--runs", type=Path)
    p.add_argument("--config", type=Path, default=Path("configs/cv"))
    a = p.parse_args()
    if a.phase == "freeze":
        if not a.runs:
            p.error("provide completed --runs")
        print(prepare(a.folder, freeze_experiment(a.runs), a.out))
    elif a.phase == "test":
        print(publish(a.folder, a.out))
    else:
        print(replay(a.folder, a.config, a.out))
