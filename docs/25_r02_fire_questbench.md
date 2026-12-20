# R02 · FIRE-Bench / QuestBench CPU smoke (2026-12-21, UTC+8)

## Scope and attribution

One native OpenCode run and one official AI Scientist v3 investigation invocation, both with the same DeepSeek Flash endpoint. No GPU, no training, no repeated trials, no paper-writing stage. This is **not** a reproduction of official FIRE-Bench claim precision/recall/F1. FIRE-Bench's public QuestBench experiment uses multiple historical model endpoints and a separate judge; equivalent credentials were not available. This pilot adapts its research question and public data to one available endpoint, freezes the model-probe results, and replaces the claim judge with a deterministic evidence-consistency check. The two arms analyze identical observations rather than autonomously design or collect new experiments. It is a wiring and trajectory pilot, not a benchmark-level comparison of scientific discovery.

Upstream FIRE-Bench commit: `a7017c95f680ea233b76445c53fd5e56b48cc159`.
AI Scientist v3 commit: `b6a5bb2f4128e011c8b87faf2f4fc7520139a66f`.
Headless 0.7.0 / OpenCode 1.18.29. The native arm is vanilla OpenCode with the task prompt, not an official FIRE evaluation harness. Dataset: QuestBench, Copyright 2025 Google LLC, CC-BY 4.0; modified by sampling, adapting prompts and recording new DeepSeek responses. See `tools/r02_fire/QUESTBENCH_LICENSE`.

## Protocol

- Four rows per domain across the sorted difficulty distribution (first, 15th percentile index, 82nd percentile index, last); 2 low and 2 high per domain. Deterministic convenience sample, not randomized.
- Real probes: one DeepSeek request per row, temperature 0, JSON mode, at most 120 output tokens. All 12 returned. Probe choices matched exact reference answer sets: GSM-Q 4/4; Logic-Q 2/4; Planning-Q 1/4.
- Frozen `observations.json` supplied to both coding arms. No additional probe collection, external data, or research search. Each solves the same task by writing a Python report generator deriving counts, accuracies, comparisons and a qualified conclusion. There are six exact aggregate checks, three directions, one nonempty conclusion check. The last check does not verify scientific validity. The initial program is intentionally unimplemented.
- Same model and relay limits per arm: 30 requests, cumulative 4,000,000 request bytes, 48,000 reserved output tokens; outer timeout 420s. Native Headless timeout 280s. v3 official investigation one idea cycle, one generation attempt, one candidate evaluation (idea and run 230s respectively, evaluator 60s). This does not guarantee matched actual tokens or phase allocation.
- Docker was unavailable; Linux bubblewrap filesystem/PID isolation, separate HOME, localhost bounded API relay; no real API secret within agent workspace. CPU standard-library evaluator.
- One launch per arm; no retry. An interruption or timeout is preserved, not converted into a completed score.
- Experiment cost uses recorded provider token usage, estimated from DeepSeek off-peak RMB prices (cache hit 0.02, cache miss 1, output 4 per million tokens). Actual billed amount may differ; no billing dashboard verification. CPU wall time only, no allocated cloud compute fee.

## Reproduction layout

Review scripts under `tools/r02_fire/`. The trace archive under `experiments/r02_fire_questbench/` includes the complete captured CLI/pipeline output, usage ledgers, probe requests/responses, original sampled rows, native generated code, v3 run outputs, and OpenCode message/part exports. No dependency caches, credential DB tables or full HOME included. The shared observations are checked in. 
For an offline evaluator check, copy the task directory and use the submitted native candidate in place of program_0/src/program.py. See capture.py and evaluate.py for interface. To repeat the paid trial, set up the two pinned upstream repositories at fire-work/upstream and v3-work/upstream, the v3 uv environment at v3-work/upstream/.venv, and pinned Node executables under v3-work/npm/node_modules/.bin. From a fresh workspace root stage files:

```bash
p=tools/r02_fire
mkdir -p fire-work/native fire-work/log fire-work/{native-home,v3-home}
cp -r "$p/task" fire-work/task
cp -r "$p/task/program_0" fire-work/native/
cp "$p/task/task.md" fire-work/native/
cp "$p/native_prompt.md" fire-work/native/prompt.md
# Optional sampler check (no API):
python3 "$p/prepare_samples.py" fire-work/upstream /tmp/questbench-samples.json
# Paid: set R02_KEY_FILE to a secret file outside the sandbox mounts. 
# CODEX_PROXY_CERT points to the host CA bundle, or set to system CA bundle.
# Do not execute these unless a new run is authorized.
bash "$p/launch.sh" native
bash "$p/launch.sh" v3
```

The shared probes need not be repeated; frozen input is the exact R02 snapshot. To regenerate observations independently, use probe.py with the bounded relay and adapt the returned probe records into the task's condensed schema (id, domain, difficulty, band, expected, choice, correct, status). This will be a new run, not the exact original snapshot.

## Interpretation / next work

Single small pilot cannot establish superiority, statistical significance, or publishable effect; 10/10 can saturate because the task is essentially aggregation on known evidence. Do not use this as a scientific discovery score. Native and v3 prompts differ by design (harness overhead is part of the comparison). Examine actual tool actions before classifying repeated steps, distinguish harness errors from model reasoning problems, and distinguish confirmed failure from hypotheses. Next: manually annotate these traces, then design an open-ended CPU experiment where the system chooses probes and must defend its claim against counter-evidence, with an independent evaluator and matched budgets. No additional paid experiments in R02.

## Actual outcomes

| Stage | Status | Wall time | Successful API calls | Cache hits | Cache misses | Output tokens | Est. RMB |
|---|---|---:|---:|---:|---:|---:|---:|
| Shared probes | 12/12 responses | see per-row times | 12 | 0 | 4,713 | 81 | 0.005037 |
| Native OpenCode | exit 0, 10/10 checks | 57s | 8 | 63,104 | 9,328 | 1,853 | 0.01800208 |
| v3 investigation | exit 2, idea wrapper exit 124 | 233s | 24 | 505,600 | 25,999 | 8,957 | 0.071939 |
| Total |  |  | 44 | 568,704 | 40,040 | 10,891 | 0.09497808 |

Native: correctly computed all six aggregates and three directions; its conclusion accurately describes 7/12 overall and sample limitations. The six group results (low/high) were GSM-Q 2/2 and 2/2, Logic-Q 1/2 and 1/2, Planning-Q 0/2 and 1/2. Only planning had higher observed accuracy in the high band; there is no basis for a general complexity trend.

v3: official wrapper recorded `idea_generation_failed` (idea.sh timeout at 230 s) and `campaign_failed` (idea_generation_attempts_exhausted). A generated idea bundle and target rubrics are present, focusing on exactly the same aggregation algorithm; the agent edited the source-pattern rubrics repeatedly. No candidate was evaluated, so its candidate score is **N/A**, not evidence of inferior scientific accuracy. The seed score is not a v3 result. The native CLI and official v3 cost summaries are not comparable where usage is unreported; use independent relay ledger. The v3 run is approximately 4x the native API cost and wall time under these settings. This does not establish that v3 is always slower or worse: phase timeout and simple task are confounders. Analyze final tool action/termination behavior before attributing cause to harness or model.

The secret was kept outside agent mounts, checked against archive content and removed after the run. Do not add API keys to git.
