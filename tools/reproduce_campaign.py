"""No-key rebuild from raw archives. Only fixed choices are replayed. No paid calls."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from heliades.data import write_json
from heliades.measurements import MonthlyImages
from heliades.stream_agent import run_agent
from heliades.survey import digest

from . import (
    campaign,
    campaign_ablation,
    campaign_candidates,
    campaign_confirm,
    campaign_transfer,
)
from .lab_checks import fingerprint
from .lab_evaluate import CFG, packet
from .lab_frames import prepare
from .site_replay import run as site_run
from .stream_diagnostics import audit


def load(path):
    return json.loads(path.read_text())


def archive(cache, sub, flag, pins):
    folder = cache / sub
    subprocess.run(
        [sys.executable, "-m", "tools.cv_archive", str(folder), flag, "--pins", str(CFG / pins)],
        check=True,
    )
    return folder


def build(cache, out, part):
    frozen = CFG / "campaign"
    out.mkdir(exist_ok=True, parents=True)
    if part == "development":
        folder = archive(cache, "bc", "--transfer", "lab/transfer.json")
        path = out / "external.npz"
        prepare(folder, "external", path)
        campaign.run(packet(path, "external"), out / "replay", replay=frozen)
        if campaign_candidates.freeze(out / "replay", frozen) != load(frozen / "originals.json"):
            raise ValueError("secondary scripts did not reproduce")
        campaign_ablation.ablate(path, frozen, out / "ablation")
    elif part == "adaptive":
        data = packet(out / "external.npz", "external")
        adapter = MonthlyImages(data, fingerprint(data))
        run_agent(adapter, out / "adaptive", replay=load(frozen / "actions.json"))
        write_json(
            out / "diagnostics.json", audit(out / "external.npz", out / "adaptive/stream.json")
        )
    elif part == "coverage":
        data = packet(out / "external.npz", "external")
        adapter = MonthlyImages(data, fingerprint(data))
        run_agent(
            adapter,
            out / "coverage",
            replay=load(frozen / "guarded.json"),
            through=12,
            guarded=True,
        )
        write_json(
            out / "coverage-check.json", audit(out / "external.npz", out / "coverage/stream.json")
        )
    elif part == "transfer":
        folder = archive(cache, "lu", "--holdout", "campaign/holdout.json")
        path = out / "holdout.npz"
        prepare(folder, "holdout", path)
        write_json(out / "result.json", campaign_transfer.evaluate(frozen, path))
        write_json(out / "originals.json", campaign_candidates.evaluate(path, frozen))
    elif part == "confirmation":
        pins = "campaign/confirm-archive.json"
        folder = archive(cache, "confirm", "--confirm", pins)
        kept, excluded = campaign_confirm.quality(folder, load(CFG / pins))
        if kept != load(frozen / "confirm.json"):
            raise ValueError("different quality decisions")
        print("excluded", excluded)
        path = out / "confirm.npz"
        prepare(folder, "confirm", path)
        write_json(out / "confirmed.json", campaign_confirm.confirm(path))
    elif part == "site":
        site_run(cache / "site")
        write_json(out / "site.json", load(cache / "site/summary.json"))
    else:
        raise ValueError("unknown stage")


def signatures(out):
    results = [
        "replay/lock",
        "ablation/ablation",
        "result",
        "originals",
        "adaptive/stream",
        "diagnostics",
        "coverage/stream",
        "coverage-check",
        "confirmed",
        "site",
    ]
    return {name: digest(load(out / (name + ".json"))) for name in results}


def verify(out):
    actual = signatures(out)
    expected = load(CFG / "campaign/checks.json")
    if actual != expected:
        raise ValueError(
            "mismatched results: " + str([k for k in actual if actual[k] != expected.get(k)])
        )
    print("Reproduced", len(actual), "checks.")


PARTS = ["development", "adaptive", "coverage", "transfer", "confirmation", "site"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--cache", type=Path, default=Path("data/replay-cache"))
    p.add_argument("--part", choices=[*PARTS, "verify", "all"], default="all")
    args = p.parse_args()
    for stage in PARTS if args.part == "all" else [args.part]:
        if stage != "verify":
            build(args.cache, args.out, stage)
    if args.part in ("all", "verify"):
        verify(args.out)
