"""Model-directed exploration with local, auditable analysis tools."""

import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

from .baseline import _residuals, _slope
from .data import COLUMNS, load_features, load_manifest, resolve_asset, sha256, write_json
from .deepseek import MAX_TURNS, MODEL, estimate_usd

VARIABLES = COLUMNS[2:]

SYSTEM = """You are the research Agent for an exploratory solar-survey pilot.
The input is a synthetic region table, with several frames per region. Select
a measurable question about associations across regions. Decide yourself
which variables and controls to use, and revise the question or test an
alternative explanation when the results warrant it. You may stop without
a candidate. Do not claim causality, independent validation, or real solar
physics from this data. Do not invent observations, metrics or evidence IDs.

The morphology and activity proxies represent different regional measurements.
The quality proxy summarizes observation conditions. Higher quality values
mean a larger proxy value; no physical units or intervention are implied.

Output exactly one JSON object per turn. Available actions:
{"action":"measure","predictor":"<column>","outcome":"<column>",
 "control":null or "<distinct column>"}
This estimates a slope and correlation over region means, optionally
residualizing both variables against the selected control. Choose distinct
predictor and outcome. You may compare multiple measurements.
{"action":"finish","question":"<selected question>","interpretation":"<short result>",
 "evidence":["measurement-01"],"limitation":"<main limitation>"}
Finish after inspecting the evidence. Cite only successful measurements.
Describe a bounded candidate or an inconclusive outcome. Use Chinese for the
question, interpretation, and limitation. Keep text concise.
"""


def _region_means(rows):
    groups = defaultdict(list)
    for group_id, _, *values in rows:
        groups[group_id].append(values)
    if len(groups) < 4:
        raise ValueError("research requires at least four independent groups")
    return dict(zip(VARIABLES, zip(*[
        tuple(map(statistics.mean, zip(*groups[group]))) for group in sorted(groups)
    ])))


def _measure(command, columns, n_frames):
    predictor, outcome, control = (command.get(k) for k in ("predictor", "outcome", "control"))
    selected = [predictor, outcome] if control is None else [predictor, outcome, control]
    if any(not isinstance(var, str) or var not in columns for var in selected):
        raise ValueError("use the supplied measurement columns")
    if len(set(selected)) != len(selected):
        raise ValueError("predictor, outcome, and control must be distinct")
    x, y = columns[predictor], columns[outcome]
    if control is not None:
        x, y = _residuals(columns[control], x), _residuals(columns[control], y)
        if (statistics.pvariance(x) <= 1e-12 * statistics.pvariance(columns[predictor])
                or statistics.pvariance(y) <= 1e-12 * statistics.pvariance(columns[outcome])):
            raise ValueError("variables are constant or collinear after adjustment")
    slope, correlation = _slope(x, y), statistics.correlation(x, y)
    if not math.isfinite(slope) or not math.isfinite(correlation):
        raise ValueError("measurement returned non-finite values")
    return {
        "predictor": predictor, "outcome": outcome, "control": control,
        "n_groups": len(x), "n_frames": n_frames,
        "slope": slope, "correlation": correlation,
    }


def _finish(command, measurements):
    result = {}
    for key in ("question", "interpretation", "limitation"):
        value = command.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > 500:
            raise ValueError(f"finish requires concise {key}")
        result[key] = value.strip()
    evidence = command.get("evidence")
    if not isinstance(evidence, list) or not evidence or any(
        not isinstance(ref, str) or ref not in measurements for ref in evidence
    ):
        raise ValueError("finish requires successful measurement IDs")
    result["evidence"] = list(dict.fromkeys(evidence))
    return result


def run_research(manifest_path, out, complete, max_turns):
    if not 1 <= max_turns <= MAX_TURNS:
        raise ValueError(f"max turns must be between 1 and {MAX_TURNS}")
    manifest = load_manifest(manifest_path)
    assets = manifest["assets"]
    if len(assets) != 1 or assets[0]["kind"] != "synthetic_features" or assets[0]["split"] != "exploration":
        raise ValueError("research pilot requires one synthetic exploration table")
    source = resolve_asset(manifest_path, assets[0]["path"])
    rows = load_features(source)
    columns = _region_means(rows)
    context = {
        "data": {var: {"min": round(min(values), 3), "max": round(max(values), 3),
                       "mean": round(statistics.mean(values), 3)}
                 for var, values in columns.items()},
        "groups": len(next(iter(columns.values()))), "frames": len(rows),
        "measurement_unit": "one simulated region", "remaining_turns": max_turns,
    }
    out.mkdir(parents=True, exist_ok=False)
    record = {
        "status": "running", "model": MODEL, "max_turns": max_turns,
        "dataset_id": manifest["dataset_id"], "manifest_sha256": sha256(manifest_path),
        "data_sha256": assets[0]["sha256"], "turns": [], "measurements": {},
        "estimated_peak_usd": 0.0, "initial_context": context,
    }
    write_json(out / "research.json", record)
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps(context)}]
    try:
        _loop(out, record, messages, columns, len(rows), complete)
    except ValueError as exc:
        record.update(status="failed", error=str(exc))
    write_json(out / "research.json", record)
    _report(out, record)
    return record


def _loop(out, record, messages, columns, n_frames, complete):
    for turn in range(1, record["max_turns"] + 1):
        reply, usage = complete(messages)
        record["estimated_peak_usd"] += estimate_usd(usage)
        entry = {"turn": turn, "usage": usage}
        record["turns"].append(entry)
        try:
            command = json.loads(reply or "")
            if not isinstance(command, dict):
                raise ValueError("expected a JSON object")
            entry["action"] = command
            if command.get("action") == "measure":
                measurement = _measure(command, columns, n_frames)
                ref = f"measurement-{turn:02d}"
                record["measurements"][ref] = measurement
                result = {"id": ref, **measurement}
            elif command.get("action") == "finish":
                record["candidate"] = _finish(command, record["measurements"])
                record["status"] = "finished"
                return
            else:
                raise ValueError("unknown action")
        except ValueError as exc:
            result = {"error": str(exc)}
        entry["result"] = result
        write_json(out / "research.json", record)
        messages.extend([
            {"role": "assistant", "content": reply or "{}"},
            {"role": "user", "content": json.dumps({
                "tool_result": result, "remaining_turns": record["max_turns"] - turn,
            })},
        ])
    record["status"] = "turn_limit"


def _report(out, record):
    lines = [
        "# 探索性研究", "", f"数据 `{record['dataset_id']}`，状态 `{record['status']}`。",
        "", "[研究轨迹及用量](research.json)",
    ]
    if "candidate" in record:
        result = record["candidate"]
        lines.extend(["", "## 研究问题", "", result["question"],
                      "", "## 解释", "", result["interpretation"],
                      "", "## 证据", ""])
        for ref in result["evidence"]:
            m = record["measurements"][ref]
            lines.append(
                f"- `{ref}`：{m['predictor']} 对 {m['outcome']} 的斜率 {m['slope']:.4f}，"
                f"相关系数 {m['correlation']:.4f}，控制项 {m['control'] or '无'}，"
                f"{m['n_groups']} 个模拟区域。"
            )
        lines.extend(["", "## 局限", "", result["limitation"]])
    elif "error" in record:
        lines.extend(["", record["error"]])
    lines.extend(["", "分析范围为合成数据探索。"])
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
