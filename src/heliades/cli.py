"""Command-line entry points for the deterministic research pilot."""

import argparse
import json
from pathlib import Path

from .data import inspect_manifest
from .fixtures import generate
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

    args = parser.parse_args(argv)
    try:
        if args.command == "generate-smoke":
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
        else:
            from .gong import inspect_gong

            result = inspect_gong(args.manifest)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, KeyError, ImportError, ArithmeticError) as exc:
        parser.exit(1, f"heliades: {exc}\n")
