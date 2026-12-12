"""Replay archived external actions. Only --confirm can score the solar holdout."""
import argparse
import json
from pathlib import Path

import numpy as np
from heliades.data import write_json
from heliades.studio import Studio

CONFIG = Path("configs/studio")


def replay(root, domain, confirm=False):
    root.mkdir(parents=True, exist_ok=True)
    folder = root / domain
    if domain == "math":
        packet = root / "math.npz"
        if not packet.exists():
            np.savez(packet, n=np.arange(3, 16), split="development")
        studio = Studio(folder, packet, "Discover and try to falsify a recurrence for constrained circular binary strings. Count labelled positions.", turns=10)
    else:
        params = json.loads((CONFIG / "sun.json").read_text())
        sources = json.loads(Path("configs/lab/sources.json").read_text())
        params["papers"] = (root / "papers", sources)
        studio = Studio(folder, root / params.pop("packet"), **params)
    actions = json.loads((CONFIG / f"{domain}-actions.json").read_text())
    for i, action in enumerate(actions):
        history = studio.log.events()
        if i + 1 < len(history):
            if history[i+1]["body"]["action"] != action:
                raise ValueError("action drift")
            continue
        studio.step(action, seal=history[-1]["seal"])
    report = studio.report()
    if report["status"] != "finished":
        raise ValueError("unexpected terminal state")
    if domain == "solar":
        frozen = json.loads((CONFIG / "freeze.json").read_text())
        if frozen["protocol"]["decision"] != report["seal"]:
            raise ValueError("development replay drift; do not confirm")
        if confirm:
            registry = root / "shared.db"
            config = root / "catalog.json"
            # The journal seal also binds the local registry path. Compare portable fields.
            if studio.confirm(config, registry)["protocol"] != frozen["protocol"]:
                raise ValueError("protocol drift")
            report["validation"] = studio.confirm(config, registry, freeze_only=False)
    elif any(e["body"]["output"].get("error") for e in report["events"]):
        raise ValueError("failed math action")
    write_json(folder / "report.json", report)
    print(report["seal"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("domain", choices=["math", "solar"])
    p.add_argument("--confirm", action="store_true")
    args = p.parse_args()
    replay(args.root, args.domain, args.confirm)
