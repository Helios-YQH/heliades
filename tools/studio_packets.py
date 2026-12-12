"""Stage the already disclosed solar pilot using the shared transfer manifest."""
import json
import sys
from pathlib import Path

from .transfer_study import CFG, DAYS, DEV, packet


def build(root):
    for name, days, manifest in (("dev", DEV, "pins.json"),
                                 ("confirmation", DAYS, "transfer-pins.json")):
        split = "development" if name == "dev" else name
        spec = packet(root, split, days, json.loads((CFG / manifest).read_text()))
        if split == "development":
            (root / spec["path"]).rename(root / "dev.npz")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
