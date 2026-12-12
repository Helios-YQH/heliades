"""Contract checks for discovery before and after opening the confirmation packet."""

import hashlib
import json
import sqlite3
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from heliades.data import sha256, write_json
from heliades.discovery import run
from heliades.solar_discovery import SolarStudies, _concordance
from heliades.survey import digest


def slots(first, days, offset=4):
    rows = []
    for i in range(days):
        current = first + timedelta(days=i)
        observations = {}
        for band, second in (("ha", 10), ("wl", 10 + offset)):
            observations[band] = {
                "utc": f"{current}T08:00:{second:02}+00:00",
                "sha256": hashlib.sha256(f"{current}/{band}".encode()).hexdigest(),
                "gradient": 0.2,
                "exposure_s": 0.01,
            }
        rows.append(
            {"minute": f"{current}T08:00:00+00:00", "observations": observations}
        )
    return rows


PROPOSAL = {
    "study": "timing",
    "question": "Are most paired minutes within five seconds?",
    "alternative": "Same-minute grouping includes much larger offsets.",
    "parameters": {"seconds": 5, "fraction": 0.75},
}
CONFIRM = {
    "action": "confirm",
    "candidate": "1/1",
    "reason": "Check timing on new days.",
}
ACTIONS = {"propose/1": {"proposals": [PROPOSAL]}, "decide/1": CONFIRM}


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.config = self.root / "config.json"
        self.out = self.root / "runs"
        self.dev = self.root / "dev.json"
        self.held = self.root / "held.json"
        write_json(self.dev, slots(date(2024, 6, 1), 3))
        write_json(self.held, slots(date(2024, 7, 1), 13))
        self.configure()

    def configure(self):
        write_json(
            self.config,
            {
                "goal": "Find a measurable weakness in the survey.",
                "inputs": {
                    "kso": {
                        "development": {
                            "path": self.dev.name,
                            "sha256": sha256(self.dev),
                        },
                        "confirmation": {
                            "path": self.held.name,
                            "sha256": sha256(self.held),
                        },
                    },
                },
            },
        )

    def report(self):
        return json.loads((self.out / "discovery.json").read_text())

    def names(self):
        with sqlite3.connect(self.out / "discovery.sqlite") as db:
            return [
                row[0] for row in db.execute("SELECT name FROM events ORDER BY seq")
            ]

    def test_freeze_precedes_confirmation_and_resume(self):
        missing = self.held.with_suffix(".missing")
        self.held.rename(missing)
        with self.assertRaisesRegex(ValueError, "No such file"):
            run(self.config, self.out, actions=ACTIONS)
        self.assertEqual(self.names()[-1], "freeze")
        missing.rename(self.held)
        self.assertEqual(
            run(self.config, self.out, actions=ACTIONS)["status"], "criterion_met"
        )
        report = self.report()
        self.assertEqual(report["outcome"]["wins"], 13)
        self.assertEqual(report["outcome"]["p_one_sided"], 2**-13)
        self.assertEqual(report["spending"]["calls"], 0)
        self.assertEqual(report["confirmation_evidence"], report["events"][-2]["seal"])

        first = (self.out / "discovery.json").read_bytes()
        self.held.unlink()
        self.dev.unlink()
        self.assertEqual(
            run(self.config, self.out, actions=ACTIONS)["status"], "criterion_met"
        )
        self.assertEqual(first, (self.out / "discovery.json").read_bytes())

    def test_abstention_does_not_open_confirmation(self):
        self.held.unlink()
        actions = {
            **ACTIONS,
            "decide/1": {"action": "abstain", "reason": "Insufficient support."},
        }
        self.assertEqual(
            run(self.config, self.out, actions=actions)["status"], "abstained"
        )
        self.assertNotIn("freeze", self.names())

    def test_overlap_blocks_confirmation(self):
        write_json(self.held, slots(date(2024, 6, 2), 13, offset=8))
        self.configure()
        with self.assertRaisesRegex(ValueError, "overlaps development"):
            run(self.config, self.out, actions=ACTIONS)
        self.assertEqual(self.names()[-1], "freeze")

    def test_revision_does_not_reopen_finished_measurements(self):
        actions = {
            **ACTIONS,
            "decide/1": {"action": "revise", "reason": "Check stricter timing."},
            "propose/2": {
                "proposals": [
                    {**PROPOSAL, "parameters": {"seconds": 2, "fraction": 0.75}}
                ]
            },
            "decide/2": {**CONFIRM, "candidate": "2/1"},
        }
        real = SolarStudies.evaluate
        with patch.object(
            SolarStudies, "evaluate", autospec=True, side_effect=real
        ) as evaluate:
            self.assertEqual(
                run(self.config, self.out, actions=actions)["status"],
                "criterion_not_met",
            )
            self.assertEqual(evaluate.call_count, 2)
            run(self.config, self.out, actions=actions)
            self.assertEqual(evaluate.call_count, 2)

    def test_invalid_proposal_is_previous_feedback_after_revision(self):
        script = iter(
            [
                {
                    "proposals": [
                        {**PROPOSAL, "parameters": {"seconds": 40, "fraction": 0.75}}
                    ]
                },
                {"action": "revise", "reason": "Repair the timestamp tolerance."},
                ACTIONS["propose/1"],
                {**CONFIRM, "candidate": "2/1"},
            ]
        )
        requests = []

        def provider(messages):
            requests.append(json.loads(messages[-1]["content"]))
            return json.dumps(next(script)), {
                "prompt_tokens": 100,
                "completion_tokens": 50,
            }

        self.assertEqual(
            run(self.config, self.out, budget=24000, provider=provider)["status"],
            "criterion_met",
        )
        self.assertEqual(
            requests[2]["rejected"][0][0]["reason"], "invalid timing hypothesis bounds"
        )

    def test_live_calls_do_not_receive_confirmation_and_stop_at_budget(self):
        messages = []

        def provider(request):
            messages.extend(request)
            return json.dumps(ACTIONS["propose/1"]), {
                "prompt_tokens": 100,
                "completion_tokens": 50,
            }

        result = run(self.config, self.out, budget=6000, provider=provider)
        self.assertEqual(result["status"], "budget_exhausted")
        self.assertEqual(self.report()["spending"]["calls"], 1)
        self.assertNotIn("freeze", self.names())
        context = json.dumps(messages)
        self.assertNotIn(sha256(self.held), context)
        self.assertNotIn(self.held.name, context)
        no_more_calls = Mock(side_effect=AssertionError("must reuse receipts"))
        self.assertEqual(
            result, run(self.config, self.out, budget=6000, provider=no_more_calls)
        )

    def test_exhausted_report_recovers_offline_after_export_failure(self):
        provider = Mock(
            return_value=(
                json.dumps(ACTIONS["propose/1"]),
                {"prompt_tokens": 100, "completion_tokens": 50},
            )
        )
        with (
            patch("heliades.discovery._write_report", side_effect=OSError("disk full")),
            self.assertRaisesRegex(OSError, "disk full"),
        ):
            run(self.config, self.out, budget=6000, provider=provider)
        self.assertEqual(self.names()[-1], "finish")
        self.dev.unlink()
        self.held.unlink()
        result = run(self.config, self.out, budget=6000)
        self.assertEqual(result["status"], "budget_exhausted")
        self.assertEqual(self.report()["spending"]["calls"], 1)
        self.assertEqual(provider.call_count, 1)

    def test_confirmation_timeout_keeps_frozen_selection_and_receipts(self):
        from subprocess import TimeoutExpired

        ledger = self.root / "registry.sqlite"
        usage = {"prompt_tokens": 100, "completion_tokens": 50}
        provider = Mock(
            side_effect=[(json.dumps(step), usage) for step in ACTIONS.values()]
        )
        opts = {"budget": 12000, "registry": ledger}
        run(self.config, self.out, provider=provider, freeze_only=True, **opts)
        frozen = (self.out / "frozen.json").read_bytes()
        with (
            patch(
                "heliades.validation.subprocess.run",
                side_effect=TimeoutExpired("worker", 240),
            ),
            self.assertRaisesRegex(ValueError, "resume the frozen study"),
        ):
            run(self.config, self.out, **opts)
        self.assertEqual(self.names()[-1], "freeze")
        self.assertTrue(ledger.exists())
        self.assertEqual(run(self.config, self.out, **opts)["status"], "criterion_met")
        self.assertEqual((self.out / "frozen.json").read_bytes(), frozen)
        self.assertEqual(self.report()["spending"]["calls"], 2)
        self.assertEqual(self.names().count("confirm"), 1)

    def test_freeze_only_and_shared_registry(self):
        ledger = self.root / "registry.sqlite"
        frozen = run(
            self.config, self.out, actions=ACTIONS, freeze_only=True, registry=ledger
        )
        self.assertEqual(frozen["status"], "frozen")
        with sqlite3.connect(ledger) as db:
            # Development exposure is recorded even on an abstention or freeze-only run.
            self.assertEqual(db.execute("SELECT DISTINCT owner FROM units").fetchall(),
                             [("development",)])
            self.assertFalse(db.execute(
                "SELECT name FROM sqlite_master WHERE name='consumed'"
            ).fetchall())
        self.assertEqual(self.names()[-1], "freeze")
        result = run(self.config, self.out, actions=ACTIONS, registry=ledger)
        self.assertEqual(result["status"], "criterion_met")
        self.assertEqual(self.names().count("freeze"), 1)
        revised = {**PROPOSAL, "parameters": {"seconds": 3, "fraction": 0.75}}
        actions = {**ACTIONS, "propose/1": {"proposals": [revised]}}
        with self.assertRaisesRegex(ValueError, "another protocol"):
            run(self.config, self.root / "revised", actions=actions, registry=ledger)
        self.assertEqual(
            result,
            run(self.config, self.root / "retry", actions=ACTIONS, registry=ledger),
        )

    def test_literature_rejects_unretrieved_citations(self):
        sources = self.root / "sources.json"
        write_json(sources, {"0000.00000v1": {"pages": 1, "sha256": "a" * 64}})
        actions = {
            "search": {"query": "solar timing", "reason": "Investigate offsets."},
            "propose/1": {"proposals": [{**PROPOSAL, "reference": "unknown"}]},
            "decide/1": {"action": "revise", "reason": "No retrieved reference."},
            "propose/2": {"proposals": [{**PROPOSAL, "reference": "0000.00000v1#p1"}]},
            "decide/2": {**CONFIRM, "candidate": "2/1"},
        }
        with patch(
            "heliades.discovery.pages",
            return_value=[("0000.00000v1", 1, "solar timing")],
        ):
            result = run(self.config, self.out, actions=actions, sources=sources)
        self.assertEqual(result["status"], "criterion_met")
        self.assertNotIn("explore/1/1", self.names())
        events = {e["name"]: e["body"] for e in self.report()["events"]}
        self.assertEqual(
            events["literature"]["hits"][0]["page_digest"], digest("solar timing")
        )
        self.assertEqual(events["freeze"]["plan"]["reference"], "0000.00000v1#p1")

    def test_equivalent_numeric_baseline_and_distinct_comparisons(self):
        adapter = Mock(dates=["20240101", "20240102"])
        adapter.read.return_value = {"ids": adapter.dates}
        control = {"score": 1.0, "blur": 0.5, "values": [[1, 2, 3], [2, 3, 4]]}
        adapter.evaluate.return_value = control
        with self.assertRaisesRegex(ValueError, "same numeric"):
            _concordance(adapter, "rewritten", "repeatability")
        proposal = {"score": 0.75, "blur": 0.25, "values": [[4, 5, 6], [3, 2, 5]]}
        adapter.evaluate.side_effect = [proposal, control, proposal, control]
        self.assertEqual(
            _concordance(adapter, "custom", "repeatability")["202401"]["effect"], 0.25
        )
        self.assertEqual(
            _concordance(adapter, "custom", "cross_site")["202401"]["effect"], -0.25
        )

    def test_recomputed_conclusion_and_tamper(self):
        from tools.audit_discovery import signatures

        run(self.config, self.out, actions=ACTIONS)
        report = self.report()
        self.assertIn("confirmation", signatures(report))
        report["conclusion"]["counterexamples"].append("unobserved")
        with self.assertRaisesRegex(ValueError, "conclusion differs"):
            signatures(report)
        report = self.report()
        report["events"][1]["body"] = {}
        with self.assertRaisesRegex(ValueError, "changed event"):
            signatures(report)

    def test_audit_rebuilds_dependencies_and_counterexamples(self):
        from tools.audit_discovery import signatures

        run(self.config, self.out, actions=ACTIONS)
        report = self.report()
        expected = signatures(report)
        for key, field, replacement in (
            ("freeze", "depends_on", ["project"]),
            ("confirm", "counterexamples", ["invented"]),
            ("finish", "seal", "changed"),
        ):
            changed = self.report()
            changed["graph"][key][field] = replacement
            with self.assertRaisesRegex(ValueError, "graph differs"):
                signatures(changed)
        del report["graph"]
        self.assertEqual(signatures(report), expected)

    def test_failed_revision_creates_one_repair_branch(self):
        from heliades.research_graph import review

        actions = {
            **ACTIONS,
            "decide/1": {
                "action": "revise",
                "reason": "Check a narrower timing window.",
            },
            "propose/2": ACTIONS["propose/1"],
            "propose/3": {
                "proposals": [
                    {**PROPOSAL, "parameters": {"seconds": 2, "fraction": 0.75}}
                ]
            },
            "decide/2": {**CONFIRM, "candidate": "3/1"},
        }
        result = run(self.config, self.out, actions=actions, repair=True)
        self.assertEqual(result["status"], "criterion_not_met")
        report = self.report()
        self.assertNotIn("explore/2/1", report["graph"])
        self.assertIn("propose/2", report["graph"]["propose/3"]["depends_on"])
        self.assertEqual(len(report["graph"]["confirm"]["counterexamples"]), 13)
        self.assertEqual(
            review(report["events"], "explore/3/1")["recheck"],
            ["decide/2", "freeze", "confirm", "finish"],
        )
        self.assertEqual(
            review(report["events"], "explore/1/1")["conclusion"], "review_required"
        )
        with self.assertRaisesRegex(ValueError, "unknown evidence"):
            review(report["events"], "explore/2/1")

    def test_explicit_abstention_does_not_trigger_repair(self):
        actions = {
            **ACTIONS,
            "decide/1": {
                "action": "revise",
                "reason": "Check a narrower timing window.",
            },
            "propose/2": {"proposals": []},
        }
        result = run(self.config, self.out, actions=actions, repair=True)
        self.assertEqual(result["status"], "abstained")
        self.assertNotIn("propose/3", self.names())

    def test_development_worker_has_no_confirmation_or_provider_context(self):
        from subprocess import TimeoutExpired

        from heliades.validation import explore_image

        inputs = {
            "gong": {
                "development": {"path": self.dev.name, "sha256": sha256(self.dev)},
                "confirmation": {"path": "secret.npz"},
            }
        }
        with patch(
            "heliades.validation.subprocess.run",
            side_effect=TimeoutExpired("worker", 240),
        ) as child:
            outcome = explore_image(self.config, inputs, {"study": "cross_site"})
        self.assertEqual(outcome["status"], "measurement_failed")
        self.assertNotIn("secret.npz", child.call_args.kwargs["input"])
        self.assertNotIn(str(self.config.parent), child.call_args.kwargs["input"])
        self.assertFalse(Path(child.call_args.kwargs["cwd"]).exists())
        self.assertTrue(self.dev.is_file())
        self.assertNotIn("DEEPSEEK_API_KEY", child.call_args.kwargs["env"])
        self.assertIn("-I", child.call_args.args[0])
