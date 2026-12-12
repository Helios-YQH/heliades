import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from heliades.data import write_json
from heliades.portfolio import (
    POLICIES,
    advance,
    bind,
    check,
    context,
    evaluate,
    packet,
    read_rounds,
    summary,
)
from tools.portfolio_report import write_report


def records(year):
    slots = []
    for m in range(1, 12 if year == 2026 else 13):
        for d in (2, 17):
            day = f"{year}-{m:02d}-{d:02d}"
            x = d / 100
            y = x if m < 9 else 0.2 - x
            slots.append(
                {
                    "date": day,
                    "utc": day + "T02:00:00",
                    "status": "ok",
                    "site": "LE",
                    "sha256": f"{year * 10000 + m * 100 + d:064x}",
                    "url": "https://example.org/" + day,
                    "bright_fraction": x,
                    "dark_fraction": y,
                    "sharpness": x if m % 2 else 0.2 - x,
                    "sky_brightness": x if m % 3 else 0.2 - x,
                    "north_south": 0.0,
                    "core_bright": x,
                    "core_dark": y,
                    "ring_bright": x,
                    "ring_dark": 0.2 - y if m == 1 else y,
                }
            )
    return slots


class StudyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "model.sqlite"
        for year in range(2023, 2027):
            write_json(self.file(year), records(year))

    def file(self, year):
        return self.root / f"{year}.json"

    def test_significance_requires_enough_non_ties(self):
        t = {"id": "core", "direction": "negative"}
        self.assertEqual(evaluate(t, [0, 5, 2])["status"], "insufficient")
        self.assertIsNone(evaluate(t, [0, 0, 8])["p"])
        self.assertEqual(evaluate(t, [0, 8, 0])["p"], 1 / 256)
        self.assertEqual(evaluate(t, [0, 8, 0])["status"], "supported_in_batch")

    def test_evidence_recomputed_not_model_supplied(self):
        r = advance(self.db, 2023, self.file(2023), "memory")
        ctx = context([r], "memory")
        pick = {"id": "core", "basis": "pooled"}
        result = bind({"selections": [pick]}, ctx)
        self.assertIn("same=8, opposite=4", result["reason"])
        self.assertEqual(result["tests"][0]["direction"], "positive")
        pick["basis"] = "challenge"
        self.assertEqual(bind({"selections": [pick]}, ctx)["tests"][0]["direction"], "negative")
        pick["direction"] = "positive"
        with self.assertRaises(ValueError):
            bind({"selections": [pick]}, ctx)
        for n in (2, 3):
            with self.assertRaises(ValueError):
                check({"reason": "x", "tests": result["tests"] * n}, ctx)

    def test_pending_call_prevents_second_charge(self):
        def fail(_):
            raise TimeoutError("unknown billing")

        with self.assertRaises(TimeoutError):
            advance(self.db, 2023, self.file(2023), "model", fail)
        with self.assertRaisesRegex(ValueError, "unresolved"):
            advance(self.db, 2023, self.file(2023), "model", lambda _: self.fail())

    def test_no_future_data_and_replay_is_idempotent(self):
        calls = []

        def plan(messages):
            ctx = json.loads(messages[1]["content"])
            self.assertEqual(ctx["years"], [2023])
            self.assertNotIn("raw", ctx)
            calls.append(ctx)
            return '{"reason":"abstain","tests":[]}', {"prompt_tokens": 1, "completion_tokens": 1}

        first = advance(self.db, 2023, self.file(2023), "model", plan)
        self.assertEqual(first, advance(self.db, 2023, self.file(2023), "model", plan))
        self.assertEqual(len(calls), 1)
        rows = records(2023)
        rows[0]["sharpness"] = 1.0
        write_json(self.file(2023), rows)
        with self.assertRaisesRegex(ValueError, "revision"):
            advance(self.db, 2023, self.file(2023), "model", plan)
        with self.assertRaisesRegex(ValueError, "out-of-order"):
            advance(self.db, 2025, self.file(2025), "model", plan)

    def test_pauses_are_per_policy_and_expire(self):
        rounds = [advance(self.db, y, self.file(y), "memory") for y in range(2023, 2026)]
        cooled = context(rounds[:2], "memory")["paused"]
        self.assertTrue(cooled)
        self.assertFalse(context(rounds[:2], "rank")["paused"])
        self.assertFalse(set(cooled) & {t["id"] for t in rounds[1]["plan"]["tests"]})
        self.assertTrue(set(cooled) <= set(context(rounds, "memory")["eligible"]))
        self.assertEqual(summary(rounds)["remaining"], 0)

    def test_cross_batch_duplicates_tampering_and_policy_drift(self):
        advance(self.db, 2023, self.file(2023), "rank")
        with self.assertRaisesRegex(ValueError, "policy"):
            advance(self.db, 2024, self.file(2024), "model")
        rows = records(2024)
        rows[1]["sha256"] = records(2023)[0]["sha256"]
        write_json(self.file(2024), rows)
        with self.assertRaisesRegex(ValueError, "reused"):
            advance(self.db, 2024, self.file(2024), "rank")
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE rounds SET seal='bad'")
        with self.assertRaisesRegex(ValueError, "ledger"):
            advance(self.db, 2024, self.file(2024), "rank")

    def test_forged_replay_and_invalid_numeric_features(self):
        initial = advance(
            self.db,
            2023,
            self.file(2023),
            "grounded",
            lambda _: ('{"selections":[]}', {"prompt_tokens": 10, "completion_tokens": 4}),
        )
        forged = {**initial, "plan": {"tests": [], "reason": "changed"}}
        with self.assertRaisesRegex(ValueError, "evidence"):
            advance(self.root / "alternate", 2023, self.file(2023), "grounded", frozen=forged)
        bad = records(2026)
        bad[0]["ring_dark"] = float("nan")
        with self.assertRaises(ValueError):
            packet(bad, 2026)

    def test_complete_report_and_review_pair(self):
        for policy in POLICIES:

            def abstain(_, policy=policy):
                return (
                    '{"selections":[]}' if policy == "grounded" else '{"tests":[],"reason":"stop"}',
                    {"prompt_tokens": 10, "completion_tokens": 4},
                )

            for y in range(2023, 2027):
                advance(self.root / f"{policy}.sqlite", y, self.file(y), policy, abstain)
        write_report(self.root, self.root)
        self.assertEqual(len((self.root / "review.tsv").read_text().splitlines()), 9)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(len(read_rounds(db)), 4)
        edited = records(2024)
        edited[0]["core_dark"] = 0.2
        write_json(self.file(2024), edited)
        with self.assertRaisesRegex(ValueError, "mismatched"):
            write_report(self.root, self.root)

    @unittest.skipUnless(importlib.util.find_spec("astropy"), "survey extra")
    def test_reference_change_keeps_target_pixels_fixed(self):
        import numpy as np

        from tools.portfolio_frames import comparison

        d = np.array([0.0, 0.1, 0.3, 0.45, 0.50])
        values = np.array([80.0, 100.0, 120.0, 120.0, 120.0])
        r = comparison(values, d)
        self.assertAlmostEqual(r["core_bright"], 1 / 3)
        self.assertEqual(r["ring_bright"], 0.0)
        self.assertAlmostEqual(r["ring_dark"], 2 / 3)
