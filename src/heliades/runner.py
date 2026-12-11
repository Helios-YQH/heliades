"""Execute the bundled baseline and record the exact inputs and outputs."""

import json
import math
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

from .data import load_manifest, resolve_asset, sha256, write_json

CODE_FILES = ("__init__.py", "baseline.py", "data.py")


def run_baseline(manifest_path, out, timeout):
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a finite positive number")
    manifest = load_manifest(manifest_path)
    if len(manifest["assets"]) != 1 or manifest["assets"][0]["kind"] != "synthetic_features":
        raise ValueError("baseline needs a single synthetic feature table")
    asset = manifest["assets"][0]
    source = resolve_asset(manifest_path, asset["path"])
    out.mkdir(parents=True, exist_ok=True)
    run_id = uuid4().hex
    final = out / run_id
    with tempfile.TemporaryDirectory(prefix=".attempt-", dir=out) as temp:
        attempt = Path(temp)
        record = _execute(attempt, manifest_path, manifest, source, run_id, timeout)
        write_json(attempt / "run.json", record)
        _report(attempt, record)
        attempt.rename(final)
    return final, record


def _execute(attempt, manifest_path, manifest, source, run_id, timeout):
    input_dir = attempt / "input"
    input_dir.mkdir()
    shutil.copyfile(manifest_path, input_dir / "manifest.json")
    table = input_dir / manifest["assets"][0]["path"]
    table.parent.mkdir(parents=True, exist_ok=True)
    if table.exists():
        raise ValueError("feature path conflicts with the manifest snapshot")
    shutil.copyfile(source, table)
    snapshot = load_manifest(input_dir / "manifest.json")
    if snapshot != manifest:
        raise ValueError("manifest changed during snapshot")
    code = attempt / "code" / "heliades"
    code.mkdir(parents=True)
    for filename in CODE_FILES:
        shutil.copyfile(Path(__file__).parent / filename, code / filename)
    command = [
        "-I", "-B", "-c",
        "import runpy, sys; sys.path.insert(0, 'code'); "
        "runpy.run_module('heliades.baseline', run_name='__main__')",
        table.relative_to(attempt).as_posix(), ".",
    ]
    record = {
        "schema_version": 1, "run_id": run_id, "dataset_id": manifest["dataset_id"],
        "split": manifest["assets"][0]["split"],
        "manifest_sha256": sha256(input_dir / "manifest.json"),
        "data_sha256": sha256(table),
        "code_sha256": {name: sha256(code / name) for name in CODE_FILES},
        "python": platform.python_version(), "python_args": command,
        "timeout_seconds": timeout, "status": "failed", "claims": [],
    }
    with (attempt / "stdout.txt").open("wb") as stdout, (attempt / "stderr.txt").open("wb") as stderr:
        try:
            process = subprocess.run([sys.executable, *command], cwd=attempt,
                                     stdout=stdout, stderr=stderr, timeout=timeout, check=False)
            record["exit_code"] = process.returncode
        except subprocess.TimeoutExpired:
            record["error"] = "timeout"
        except OSError as exc:
            record["error"] = f"launch failed: {exc}"
    if record.get("exit_code") == 0:
        try:
            metrics = json.loads((attempt / "metrics.json").read_text(encoding="utf-8"))
            slope = metrics["quality_adjusted_slope"]
            if not math.isfinite(slope) or not (attempt / "scatter.svg").is_file():
                raise ValueError("missing or non-finite analysis output")
            record["status"] = "succeeded"
            record["claims"].append({
                "statement": f"The quality-adjusted slope is {slope:.6g} in this synthetic batch.",
                "status": "descriptive", "run_id": run_id, "evidence": "metrics.json",
            })
        except (OSError, ValueError, TypeError, KeyError) as exc:
            record["error"] = f"invalid output: {exc}"
    elif "error" not in record:
        record["error"] = "baseline exited with an error"
    record["artifacts"] = {
        name: sha256(attempt / name)
        for name in ("stdout.txt", "stderr.txt", "metrics.json", "scatter.svg")
        if (attempt / name).is_file()
    }
    return record


def _report(attempt, record):
    lines = [
        "# Heliades deterministic baseline",
        "", f"Dataset `{record['dataset_id']}` · {record['split']}",
        "", f"Run `{record['run_id']}` · {record['status']}",
        "", "[Run record](run.json) · [Input manifest](input/manifest.json) · [Analysis code](code/heliades/baseline.py)",
    ]
    if record["status"] == "succeeded":
        lines.extend([
            "", record["claims"][0]["statement"],
            "", "Frames are averaged within each region. Estimates describe this synthetic batch.",
            "", "[Metrics](metrics.json) · [Scatter plot](scatter.svg)",
        ])
    else:
        lines.extend(["", record["error"], "", "[Failure log](stderr.txt)"])
    (attempt / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
