"""Compare two GONG freeze records and raw frame manifests without opening images."""

import argparse
import json
from pathlib import Path

from heliades.survey import digest


def compare(left, right, first, second):
    def frames(pins):
        return {value for daily in pins.values() for value in daily.values()}

    a, b = left["protocol"], right["protocol"]
    same_packet = a["confirmation_sha256"] == b["confirmation_sha256"]
    same_test = digest([a["plan"], a["rule"]]) == digest([b["plan"], b["rule"]])
    days = set(first) & set(second)
    hashes = frames(first) & frames(second)
    if same_packet and first != second:
        raise ValueError("identical packet claims different raw manifests")
    shared = same_packet or bool(days or hashes)
    return {"same_packet": same_packet, "same_plan_and_rule": same_test,
            "shared_calendar_days": len(days),
            "shared_observed_days": sum(bool(first[d] and second[d]) for d in days),
            "shared_raw_hashes": len(hashes),
            "protocols": [digest(a), digest(b)],
            "status": ("same_test_replay" if same_test else "overlap_review") if shared
                      else "no_exact_overlap_found"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first_freeze", type=Path)
    parser.add_argument("second_freeze", type=Path)
    parser.add_argument("first_confirmation_pins", type=Path)
    parser.add_argument("second_confirmation_pins", type=Path)
    args = parser.parse_args()
    result = compare(*(json.loads(path.read_text()) for path in vars(args).values()))
    print(json.dumps(result, indent=2))
