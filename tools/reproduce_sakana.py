"""R01: bounded offline component reproduction against pinned Sakana sources.

Run only trusted, fixed fixture code. No provider credentials or model calls.
"""

import argparse
import ast
import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys
from types import ModuleType, SimpleNamespace
from typing import List, Optional

PINS = {
    "v1": "22eb79b747d6df6cef821d495b5e99996c9771ee",
    "v2": "e248f3b4cc49bf583d675087da232282754b1bdc",
}
# A fixed, intentionally tiny CPU task. Neither the coefficients nor the
# responses are learned by a model in this smoke test.
EXPERIMENT = """import json
from pathlib import Path
import argparse
p = argparse.ArgumentParser()
p.add_argument('--out_dir', required=True)
out = Path(p.parse_args().out_dir)
out.mkdir(exist_ok=True)
x = [-2, -1, 0, 1, 2]
mse = sum((({prediction}) - (2*t+1))**2 for t in x)/len(x)
(out / 'final_info.json').write_text(json.dumps({{"fixture": {{"means": {{"mse": mse}}}}}}))
"""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def verify(root, version):
    require(git(root, "rev-parse", "HEAD") == PINS[version], f"{version} wrong HEAD")
    require(
        not git(root, "status", "--porcelain", "--untracked-files=no"),
        f"{version} tracked checkout is dirty",
    )


def load_file(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def v1_smoke(root, work):
    driver = load_file(
        "sakana_v1_experiments", root / "ai_scientist/perform_experiments.py"
    )
    work.mkdir()
    # The actual upstream loop calls the supplied coder, runs Python,
    # snapshots code, parses final_info.json and asks for a revision.
    prompts = []

    class ScriptedCoder:
        def run(self, prompt):
            prompts.append(prompt)
            step = len(prompts)
            if step == 1:
                (work / "experiment.py").write_text(
                    "raise ValueError('fixture failure')\n"
                )
                (work / "failed_attempt.py").write_bytes(
                    (work / "experiment.py").read_bytes()
                )
            elif step == 2:
                require("fixture failure" in prompt, "missing failure feedback")
                (work / "experiment.py").write_text(EXPERIMENT.format(prediction="1"))
            elif step == 3:
                require("'mse': 8.0" in prompt, "first result not fed back")
                (work / "experiment.py").write_text(
                    EXPERIMENT.format(prediction="2*t+1")
                )
            elif step == 4:
                require("'mse': 0.0" in prompt, "second result not fed back")
                return "ALL_COMPLETED"
            elif step == 5:
                (work / "plot.py").write_text(
                    "import json\nfrom pathlib import Path\n"
                    "values = [json.loads(Path(f'run_{i}/final_info.json').read_text())['fixture']['means']['mse'] for i in (1, 2)]\n"
                    'bars = \'\'.join(f\'<rect x="{30*i}" y="0" width="20" height="{10*v}"/>\' for i,v in enumerate(values))\n'
                    "Path('fixture.svg').write_text('<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"60\" height=\"80\">' + bars + '</svg>')\n"
                )
            elif step == 6:
                (work / "notes.txt").write_text(
                    "Scripted fixture: run_1 MSE 8; run_2 MSE 0. See fixture.svg.\n"
                )
            else:
                raise RuntimeError("unexpected coder call")
            return "scripted edit"

    passed = driver.perform_experiments(
        {
            "Title": "Linear fixture",
            "Experiment": "Compare constant and linear predictors.",
        },
        str(work),
        ScriptedCoder(),
        {"fixture": {"mse": 9.0}},
    )
    scores = [
        json.loads((work / f"run_{i}/final_info.json").read_text())["fixture"]["means"][
            "mse"
        ]
        for i in (1, 2)
    ]
    require(passed and len(prompts) == 6 and scores == [8.0, 0.0], "v1 loop mismatch")
    require(
        all(
            (work / f).is_file()
            for f in (
                "failed_attempt.py",
                "run_1.py",
                "run_2.py",
                "fixture.svg",
                "notes.txt",
            )
        ),
        "missing artifact",
    )
    (work / "prompts.json").write_text(json.dumps(prompts, indent=2))
    return {
        "status": "component_pass",
        "coder_calls": len(prompts),
        "failed_attempts": 1,
        "successful_runs": 2,
        "mse": scores,
        "artifacts": [
            "failed_attempt.py",
            "run_1.py",
            "run_2.py",
            "fixture.svg",
            "notes.txt",
            "prompts.json",
        ],
    }


def v2_smoke(root, work):
    work.mkdir()
    sys.path.insert(0, str(root))
    # Replace ONLY the provider interface. Actual journal, metric and
    # interpreter modules are imported from the pinned checkout.
    backend = ModuleType("ai_scientist.treesearch.backend")
    selections = []
    provider_calls = []
    backend.FunctionSpec = SimpleNamespace

    def query(**kwargs):
        provider_calls.append(kwargs["system_message"])
        require(bool(selections), "unexpected model call")
        return {"selected_id": selections.pop(0), "reasoning": "scripted selection"}

    backend.query = query
    sys.modules[backend.__name__] = backend
    journal_mod = importlib.import_module("ai_scientist.treesearch.journal")
    metric_mod = importlib.import_module("ai_scientist.treesearch.utils.metric")
    interpreter_mod = importlib.import_module("ai_scientist.treesearch.interpreter")
    Node, Journal = journal_mod.Node, journal_mod.Journal
    # Execute the two exact upstream method definitions without importing
    # the GPU/LLM/plotting dependencies of the full ParallelAgent.
    path = root / "ai_scientist/treesearch/parallel_agent.py"
    parsed = ast.parse(path.read_text())
    cls = next(
        n
        for n in parsed.body
        if isinstance(n, ast.ClassDef) and n.name == "ParallelAgent"
    )
    names = {"_get_leaves", "_select_parallel_nodes"}
    methods = [
        n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names
    ]
    require({n.name for n in methods} == names, "scheduler API changed")
    namespace = {"Node": Node, "List": List, "Optional": Optional, "random": random}
    exec(
        compile(ast.Module(body=methods, type_ignores=[]), str(path), "exec"), namespace
    )
    scheduler = type("SchedulerFixture", (), {n: namespace[n] for n in names})()
    scheduler.journal = Journal()
    search = SimpleNamespace(num_drafts=2, debug_prob=0.0, max_debug_depth=2)
    scheduler.cfg = SimpleNamespace(
        agent=SimpleNamespace(search=search, get=lambda *_: None)
    )
    scheduler.num_workers = 2
    scheduler.stage_name = "1_initial"
    random.seed(0)
    require(
        scheduler._select_parallel_nodes() == [None, None], "initial drafts mismatch"
    )
    execution = interpreter_mod.Interpreter(work, timeout=5)
    scores = {}

    def run_node(node_id, prediction, parent=None):
        code = (
            "print(sum((" + prediction + " - (2*t+1))**2 for t in [-2,-1,0,1,2])/5)"
            if prediction
            else "raise ValueError('fixture failure')"
        )
        result = execution.run(code)
        node = Node(id=node_id, parent=parent, code=code)
        node.absorb_exec_result(result)
        node.is_buggy = result.exc_type is not None
        node.is_buggy_plots = False  # no VLM/plot assessment in this fixture
        if prediction:
            require(not node.is_buggy, "candidate failed")
            value = float("".join(result.term_out).splitlines()[0])
        else:
            require(
                node.is_buggy and result.exc_type == "ValueError",
                "expected failure missing",
            )
            value = None
        node.metric = metric_mod.MetricValue(value, maximize=False, name="mse")
        scheduler.journal.append(node)
        scores[node_id] = value
        (work / f"{node_id}.py").write_text(code)
        return node

    try:
        a = run_node("draft-a", "(1)")
        b = run_node("draft-b", None)
        # Force one debug suggestion on the failed leaf. The selector is
        # real upstream logic, but the synthetic configuration is ours.
        search.debug_prob = 1.0
        scheduler.num_workers = 1
        require(scheduler._select_parallel_nodes() == [b], "debug selection mismatch")
        repaired = run_node("repair-b", "(t+1)", parent=b)
        require(repaired.stage_name == "debug", "parent tracking failed")
        search.debug_prob = 0.0
        scheduler.num_workers = 2
        selections.extend([repaired.id, repaired.id])
        chosen = scheduler._select_parallel_nodes()
        require(chosen == [repaired, a], "scheduler did not diversify roots")
        improved = run_node("improve-b", "(2*t+1)", parent=repaired)
        require(improved.stage_name == "improve", "improvement edge missing")
        require(
            scheduler.journal.get_best_node(use_val_metric_only=True) == improved,
            "metric selection failed",
        )
        require(
            scores
            == {"draft-a": 8.0, "draft-b": None, "repair-b": 2.0, "improve-b": 0.0}
            and not selections,
            "result mismatch",
        )
        nodes = [
            {
                "id": n.id,
                "parent": n.parent.id if n.parent else None,
                "stage": n.stage_name,
                "is_buggy": n.is_buggy,
                "mse": n.metric.value,
                "output": n._term_out,
            }
            for n in scheduler.journal.nodes
        ]
        (work / "tree.json").write_text(json.dumps(nodes, indent=2))
        (work / "selection_prompts.json").write_text(
            json.dumps(provider_calls, indent=2)
        )
        return {
            "status": "component_pass",
            "drafts": 2,
            "failed_nodes": 1,
            "debug_nodes": 1,
            "improvement_nodes": 1,
            "mse": scores,
            "selected_roots": [n.id for n in chosen],
            "metric_winner": improved.id,
            "scripted_provider_calls": len(provider_calls),
        }
    finally:
        execution.cleanup_session()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v1", type=Path, required=True)
    parser.add_argument("--v2", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    v1, v2, out = (p.resolve() for p in (args.v1, args.v2, args.out))
    verify(v1, "v1")
    verify(v2, "v2")
    out.mkdir(parents=True, exist_ok=False)
    # v1 invokes "python" rather than sys.executable.
    os.environ["PATH"] = (
        str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]
    )
    versions = {
        p: importlib.metadata.version(p)
        for p in ("numpy", "dataclasses-json", "rich", "humanize", "shutup", "black")
    }
    files = {
        "v1": ["ai_scientist/perform_experiments.py"],
        "v2": [
            "ai_scientist/treesearch/" + p
            for p in (
                "journal.py",
                "parallel_agent.py",
                "interpreter.py",
                "utils/metric.py",
            )
        ],
    }
    manifest = {
        k: {p: hashlib.sha256((r / p).read_bytes()).hexdigest() for p in files[k]}
        for k, r in (("v1", v1), ("v2", v2))
    }
    report = {
        "mode": "offline components; scripted decisions; no live model",
        "upstream": PINS,
        "python": sys.version,
        "packages": versions,
        "source_sha256": manifest,
        "live_model_calls": 0,
    }
    try:
        report["v1"] = v1_smoke(v1, out / "v1")
        report["v2"] = v2_smoke(v2, out / "v2")
    except Exception as exc:
        report["failure"] = str(exc)
        raise
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
