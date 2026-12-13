import importlib.util
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from heliades.agenda import Agenda
from heliades.loops import bind_single, fingerprint
from heliades.studio import Studio

PLAN = dict(question="Sunspot contrast?", alternative="seeing")
TEST = dict(formula="mean(z[disk])")
VOTE = dict(pick=2, reason="measured")
SCORE = dict(status="measured", measurements={"m": {"aligned": [0.6, 0.5], "blurred": [0.6, 0.5]}}, sensitivity={
    key: {"candidate": 0.6, "baseline": 0.5} for key in ("aligned", "blurred")})


class AgendaTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.packet = self.root / "dev.npz"
        np.savez(self.packet, images=np.arange(3), split="development")
        self.worker = patch("heliades.studio.explore_image", return_value=SCORE).start()
        self.addCleanup(patch.stopall)

    def start(self, name="out", **kwargs):
        return Agenda(self.root/name, self.packet, "test", domain="gong", **kwargs)

    def step(self, s, a):
        return s.step(a, seal=s.report()["seal"])

    def test_auto_id_requires_unique_active(self):
        topics = {"a": {"state": "active"}, "b": {"state": "closed"}}
        self.assertEqual(bind_single({"op": "measure"}, topics)["id"], "a")
        self.assertNotIn("id", bind_single({"op": "close"}, topics))
        self.assertEqual(bind_single({"op": "run", "id": "b"}, topics)["id"], "b")
        topics["b"]["state"] = "active"
        self.assertNotIn("id", bind_single({"op": "run"}, topics))

    def test_program_retry(self):
        s = Studio(self.root/"work", self.packet, "test", loop_guard=True)
        self.step(s, dict(PLAN, id="a", op="open", reason="new"))
        action = dict(op="run", reason="test", files={"main.py": "result=1"})
        with patch("heliades.studio.execute", side_effect=[{"error": "timeout"}, {"result": 1}]) as run:
            self.assertIn("error", self.step(s, action))
            self.assertEqual(self.step(s, action)["result"], 1)
            copy = dict(action, files={"main.py": "result = 1 # again"})
            self.assertEqual(self.step(s, copy)["duplicate_of"], "turn/3")
            self.assertEqual(run.call_count, 2)
            self.assertNotIn("id", action)

    def test_formula_guard(self):
        s = self.start()
        self.step(s, PLAN)
        self.step(s, dict(formula="a=z\nresult=mean(a[disk])"))
        duplicate = dict(formula="b = z\nresult = mean(b[disk])")
        self.assertEqual(self.step(s, duplicate)["duplicate_of"], "turn/2")
        self.step(s, TEST)
        self.assertEqual(self.worker.call_count, 2)
        self.assertEqual(self.worker.call_args.args[-1]["parameters"]["formula"], "result=mean(z[disk])")
        self.assertNotEqual(*[fingerprint(dict(op="measure", formula="result="+x))
                              for x in ("mean(z[disk])", "mean(I[disk])")])

    def test_dynamic_recovery(self):
        for dynamic in [False, True]:
            s = self.start(str(dynamic), dynamic=dynamic)
            for a in [PLAN, TEST, TEST, TEST]:
                self.step(s, a)
            self.assertEqual(s.phase(s.log.events()), "review" if dynamic else "measure")
            if dynamic:
                self.step(s, VOTE)
                self.assertEqual(s.phase(s.log.events()), "plan")
                self.assertEqual(s.report()["lessons"][0]["lesson"], VOTE["reason"])

    def test_plateau_and_abstention(self):
        s = self.start(guard=False)
        self.step(s, PLAN)
        for _ in range(5):
            self.assertEqual(self.step(s, TEST), SCORE)
        self.assertEqual(s.phase(s.log.events()), "review")
        self.assertEqual(self.worker.call_count, 5)
        s = self.start("invalid", turns=3)
        self.step(s, PLAN)
        self.step(s, {})
        self.assertIn("error", self.step(s, VOTE))
        self.assertEqual(s.report()["status"], "turn_limit")

    def test_malformed_plans(self):
        s = self.start(role="coding")
        for _ in range(3):
            self.step(s, {})
        self.assertEqual(s.phase(s.log.events()), "select")
        self.step(s, dict(pick=0, reason="no data"))
        self.assertEqual(s.report()["status"], "finished")
        with self.assertRaises(ValueError):
            self.start(role="research")

    def run_live(self, engine):
        s = self.start(engine, live=True, turns=3, budget=30000)
        replies = iter([PLAN, TEST, VOTE])

        def provider(messages):
            json.loads(messages[1]["content"])
            return json.dumps(next(replies)), dict(prompt_tokens=100, completion_tokens=10)

        s.step(seal=s.report()["seal"], provider=provider)
        s = self.start(engine, live=True, turns=3, budget=30000)
        report = s.drive(provider, engine=engine)
        self.assertEqual(report["spending"]["calls"], 3)
        self.assertEqual(report["events"][-1]["body"]["action"]["nominate"], "turn/2")
        self.assertEqual(s.drive(provider, engine=engine), report)
        return report

    def test_native(self):
        self.run_live("native")

    @unittest.skipUnless(importlib.util.find_spec("langgraph"), "install graph extra")
    def test_engine_equivalence(self):
        self.assertEqual(self.run_live("native"), self.run_live("langgraph"))

    def test_metrics_do_not_treat_missing_vote_as_nomination(self):
        from tools.agenda_metrics import summarize
        s = self.start(guard=False, turns=5)
        for a in [PLAN, TEST, TEST, dict(formula="std(z[disk])"), dict(pick=0, reason="weak")]:
            self.step(s, a)
        row = summarize(s.report())
        self.assertIsNone(row["nominee"])
        self.assertEqual((row["measured"], row["unique"], row["distinct_score_profiles"]), (3, 2, 1))

    def test_example_option_is_part_of_journal(self):
        s = self.start(example=False)
        self.step(s, PLAN)
        prompt = s.prompt(s.log.events())[0]["content"]
        self.assertNotIn("result=mean(z[disk])", prompt)
        self.assertIn("result=<your scalar expression>", prompt)
        with self.assertRaises(ValueError):
            self.start(example=True)
        with self.assertRaises(ValueError):
            self.start("invalid", example="off")
