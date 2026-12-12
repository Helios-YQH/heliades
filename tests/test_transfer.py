"""Cross-project recovery, prior evidence and holdout ownership."""

import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import Mock

from heliades.data import write_json
from heliades.discovery import run
from heliades.funding import initialize, status
from heliades.journal import BudgetExhausted, Journal
from heliades.research_graph import review
from test_discovery import ACTIONS, CONFIRM, PROPOSAL, slots
import test_discovery as fixtures


class TransferTest(unittest.TestCase):
    setUp = fixtures.DiscoveryTest.setUp
    configure = fixtures.DiscoveryTest.configure
    report = fixtures.DiscoveryTest.report

    def test_same_project_cannot_dispatch_twice(self):
        lease = sqlite3.connect(self.root / "coordinator.sqlite")
        try:
            lease.execute("BEGIN IMMEDIATE")
            with self.assertRaisesRegex(ValueError, "already running"):
                run(self.config, self.root, actions=ACTIONS)
            self.assertFalse((self.root / "discovery.sqlite").exists())
        finally:
            lease.close()
        self.assertEqual(run(self.config, self.root, actions=ACTIONS)["status"], "criterion_met")

    def test_external_turns_restore_without_api_and_exclude_holdout(self):
        old = self.root / "old"
        run(self.config, old, actions=ACTIONS)
        prior = old / "discovery.json"
        opts = dict(external=True, prior=prior)
        turn = run(self.config, self.out, **opts)
        self.assertEqual(turn["step"], "propose/1")
        self.assertEqual(turn, run(self.config, self.out, **opts))
        prompt = turn["messages"][-1]["content"]
        self.assertNotIn("2024-07", prompt)
        self.assertNotIn("held.json", prompt)
        self.assertNotIn(CONFIRM["reason"], prompt)
        self.assertEqual(json.loads(prompt)["lessons"]["1/1"]["signs"], [3, 0, 0])
        action = {**PROPOSAL, "lesson": "1/1", "adaptation": "Use a tighter tolerance.",
                  "parameters": {"seconds": 2, "fraction": 0.75}}
        write_json(Path(turn["reply_file"]), {"proposals": [action]})
        decide = run(self.config, self.out, **opts)
        self.assertEqual(decide["step"], "decide/1")
        Path(turn["reply_file"]).unlink()
        write_json(Path(decide["reply_file"]), CONFIRM)
        self.assertEqual(run(self.config, self.out, **opts)["status"], "criterion_not_met")
        report = self.report()
        self.assertEqual(report["spending"]["calls"], 0)
        self.assertEqual(report["graph"]["propose/1"]["citations"], {"1/1": "1/1"})
        self.assertIn("confirm", review(report["events"], "lessons")["recheck"])
        self.assertEqual(report["events"][0]["body"]["mode"], "external")
        write_json(self.dev, slots(date(2024, 4, 5), 3))
        self.configure()
        with self.assertRaisesRegex(ValueError, "no matching"):
            run(self.config, self.root / "other", **opts)

    def test_repackaged_dates_or_relabelled_exposures_blocked(self):
        opts = dict(actions=ACTIONS, registry=self.root / "shared.sqlite")
        run(self.config, self.out, **opts)
        held = json.loads(self.held.read_text())
        write_json(self.held, held[1:])
        self.configure()
        with self.assertRaisesRegex(ValueError, "registered day"):
            run(self.config, self.root / "subset", **opts)
        other = slots(date(2024, 9, 1), 13)
        other[3]["observations"]["wl"]["sha256"] = held[1]["observations"]["ha"]["sha256"]
        write_json(self.held, other)
        self.configure()
        with self.assertRaisesRegex(ValueError, "registered frame"):
            run(self.config, self.root / "renamed", **opts)
        with sqlite3.connect(opts["registry"]) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM units WHERE unit LIKE '2024-09%'").fetchone()[0], 0)

    def test_external_reply_survives_failed_action_append(self):
        from unittest.mock import patch

        turn = run(self.config, self.out, external=True)
        reply = Path(turn["reply_file"])
        write_json(reply, {"proposals": []})
        with patch.object(Journal, "append", side_effect=OSError), self.assertRaises(OSError):
            run(self.config, self.out, external=True)
        reply.unlink()
        self.assertEqual(run(self.config, self.out, external=True)["status"], "abstained")


class PoolTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "pool.sqlite"
        self.pool = initialize(self.path, 10000, 1000, 2000)
        self.design = {"funding": {"path": str(self.path), "id": self.pool["id"]},
                       "budget_micro_usd": 12000}

    def test_concurrent_reservation_and_unknown_bill(self):
        start = Barrier(2)
        provider = Mock(side_effect=TimeoutError)
        def attempt(i):
            j = Journal(self.root / str(i), self.design)
            start.wait(timeout=10)
            try:
                j.request("first", [], provider, lambda u: 0)
            except (BudgetExhausted, TimeoutError) as exc:
                return type(exc)
        with ThreadPoolExecutor(2) as workers:
            self.assertCountEqual(workers.map(attempt, range(2)), [BudgetExhausted, TimeoutError])
        self.assertEqual(provider.call_count, 1)
        self.assertEqual(status(self.path)["held"], 8000)
        self.assertEqual(status(self.path)["available"], 1000)

    def test_settlement_releases_reserve_once_and_replacement_fails(self):
        j = Journal(self.root / "one", self.design)
        provider = Mock(return_value=("{}", {"tokens": 1}))
        for _ in range(2):
            j.request("x", [], provider, lambda u: 0.001)
        self.assertEqual(status(self.path)["available"], 6000)
        self.assertEqual(status(self.path)["paid"], 2000)
        with self.assertRaises(FileExistsError):
            initialize(self.path, 999999)
        self.path.rename(self.root / "original")
        initialize(self.path, 10000)
        with self.assertRaisesRegex(ValueError, "replaced"):
            j.request("more", [], provider, lambda u: 0.001)
        self.assertEqual(provider.call_count, 1)
