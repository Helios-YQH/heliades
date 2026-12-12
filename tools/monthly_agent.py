"""Run the adaptive follow-up or verify decisions without provider access."""

import argparse
import json
import os
from pathlib import Path

from heliades.deepseek import complete
from heliades.measurements import MonthlyImages
from heliades.stream_agent import run_agent

from .lab_checks import fingerprint
from .lab_evaluate import CFG, packet


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("out", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--live", action="store_true")
    g.add_argument("--replay", type=Path)
    p.add_argument("--through", type=int, choices=range(1, 49), default=48, metavar="MONTH_COUNT")
    p.add_argument("--guarded", action="store_true")
    args = p.parse_args()
    data = packet(args.packet, "external")
    src = fingerprint(data)
    if src != json.loads((CFG / "lab/checks.json").read_text())["packets"]["external"]:
        raise ValueError("development only")
    adapter = MonthlyImages(data, src)
    key = os.environ.get("DEEPSEEK_API_KEY")
    if args.live and not key:
        p.error("set DEEPSEEK_API_KEY")
    replay = json.loads(args.replay.read_text()) if args.replay else None
    print(
        run_agent(
            adapter,
            args.out,
            (lambda m: complete(key, m)) if args.live else None,
            replay,
            args.through,
            args.guarded,
        )
    )


if __name__ == "__main__":
    main()
