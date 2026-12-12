"""Command-line entry points for the deterministic research pilot."""

import argparse
import json
import os
from functools import partial
from pathlib import Path

from .data import inspect_manifest
from .deepseek import MAX_TURNS, complete
from .fixtures import generate
from .research import run_research
from .runner import run_baseline
from .smoke import evaluate


def main(argv=None):
    parser = argparse.ArgumentParser(prog="heliades")
    commands = parser.add_subparsers(dest="command", required=True)

    generate_cmd = commands.add_parser("generate-smoke", help="create public synthetic development data")
    generate_cmd.add_argument("--out", required=True, type=Path)
    generate_cmd.add_argument("--seed", type=int, default=7341)

    ingest = commands.add_parser("ingest", help="validate a dataset manifest and file hashes")
    ingest.add_argument("--manifest", required=True, type=Path)

    run = commands.add_parser("run-baseline", help="run the bundled region-level regression")
    run.add_argument("--manifest", required=True, type=Path)
    run.add_argument("--out", required=True, type=Path)
    run.add_argument("--timeout", type=float, default=30)

    smoke = commands.add_parser("smoke", help="generate data, evaluate four cases, and save reports")
    smoke.add_argument("--out", required=True, type=Path)
    smoke.add_argument("--timeout", type=float, default=30)

    gong = commands.add_parser("inspect-gong", help="decode and inspect public GONG science FITS")
    gong.add_argument("--manifest", required=True, type=Path)

    research = commands.add_parser("research", help="run the bounded DeepSeek exploration pilot")
    research.add_argument("--manifest", required=True, type=Path)
    research.add_argument("--out", required=True, type=Path)
    research.add_argument("--max-turns", type=int, default=6,
                          help=f"maximum paid requests, capped at {MAX_TURNS}")

    site = commands.add_parser("site-replay", help="ingest closed two-band UTC minutes")
    site.add_argument("minutes", type=Path)
    site.add_argument("--journal", type=Path, required=True)
    site.add_argument("--station", required=True)
    site.add_argument("--window", type=float, default=5)

    seed = commands.add_parser("seed-registry", help="register past dates and exposures from manifests")
    seed.add_argument("path", type=Path)
    seed.add_argument("--configs", type=Path, default=Path("configs"))

    fund = commands.add_parser("init-allowance", help="create a shared API ceiling in micro-USD")
    fund.add_argument("path", type=Path)
    fund.add_argument("--cap", required=True, type=int)
    fund.add_argument("--paid", default=0, type=int)
    fund.add_argument("--held", default=0, type=int)
    commands.add_parser("allowance").add_argument("path", type=Path)

    discovery = commands.add_parser(
        "discover", help="explore research questions and freeze one independent test"
    )
    discovery.add_argument("--config", required=True, type=Path)
    discovery.add_argument("--out", required=True, type=Path)
    discovery.add_argument("--sources", type=Path, help="pinned manifest beside local PDFs")
    discovery.add_argument("--repair", action="store_true", help="retry one failed revision")
    discovery.add_argument("--registry", type=Path, help="shared confirmation consumption database")
    discovery.add_argument("--freeze-only", action="store_true", help="stop before confirmation")
    discovery.add_argument("--allowance", type=Path, help="shared provider allowance database")
    discovery.add_argument("--prior", type=Path, help="completed source discovery report")
    mode = discovery.add_mutually_exclusive_group(required=True)
    mode.add_argument("--actions", type=Path, help="offline scripted decisions")
    mode.add_argument("--external", action="store_true", help="return one prompt at a time without API dispatch")
    mode.add_argument("--budget-micro-usd", type=int, help="cap for live or journaled model calls")

    review = commands.add_parser("review-discovery", help="trace downstream evidence dependencies")
    review.add_argument("report", type=Path)
    review.add_argument("--changed", required=True, help="changed event, e.g. explore/1/1")

    args = parser.parse_args(argv)
    try:
        if args.command == "seed-registry":
            from .history import seed

            result = seed(args.path, args.configs)
        elif args.command == "init-allowance":
            from .funding import initialize

            result = initialize(args.path, args.cap, args.paid, args.held)
        elif args.command == "allowance":
            from .funding import status

            result = status(args.path)
        elif args.command == "review-discovery":
            from .research_graph import review as trace_change

            result = trace_change(json.loads(args.report.read_text())["events"], args.changed)
        elif args.command == "discover":
            from .discovery import run as discover

            key = os.environ.get("DEEPSEEK_API_KEY")
            result = discover(
                args.config,
                args.out,
                provider=partial(complete, key) if key and not args.external and args.actions is None else None,
                budget=args.budget_micro_usd or 0,
                sources=args.sources,
                freeze_only=args.freeze_only,
                registry=args.registry,
                repair=args.repair,
                prior=args.prior,
                external=args.external,
                allowance=args.allowance,
                actions=json.loads(args.actions.read_text()) if args.actions else None,
            )
        elif args.command == "site-replay":
            from .site import ingest as ingest_minutes

            result = ingest_minutes(args.journal, args.station, json.loads(args.minutes.read_text()),
                                    args.window)
        elif args.command == "generate-smoke":
            generate(args.out, args.seed)
            result = {"dataset_root": str(args.out)}
        elif args.command == "ingest":
            result = inspect_manifest(args.manifest)
        elif args.command == "run-baseline":
            path, record = run_baseline(args.manifest, args.out, args.timeout)
            result = {"run_dir": str(path), "status": record["status"], "error": record.get("error")}
            print(json.dumps(result))
            return 0 if record["status"] == "succeeded" else 1
        elif args.command == "smoke":
            generate(args.out, seed=7341)
            summary = evaluate(args.out, args.out / "runs", args.timeout)
            result = {"results": str(args.out / "runs" / "smoke.json"), "checks": summary["checks"]}
            print(json.dumps(result))
            return 0 if all(summary["checks"].values()) else 1
        elif args.command == "research":
            key = os.environ.get("DEEPSEEK_API_KEY")
            if not key:
                raise ValueError("DEEPSEEK_API_KEY is required")
            record = run_research(args.manifest, args.out, partial(complete, key), args.max_turns)
            print(json.dumps({"status": record["status"], "out": str(args.out),
                              "estimated_peak_usd": record["estimated_peak_usd"]}))
            return 0 if record["status"] == "finished" else 1
        else:
            from .gong import inspect_gong

            result = inspect_gong(args.manifest)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, KeyError, ImportError, ArithmeticError) as exc:
        parser.exit(1, f"heliades: {exc}\n")
