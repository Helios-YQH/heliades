import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from heliades.studio import Studio, arxiv
from heliades.workspace import execute
from tools.studio_kso import compare

OPEN = dict(op="open", id="a", question="does x vary?", alternative="noise", reason="test")
FINISH = dict(op="finish", reason="insufficient")


class StudioTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.packet = self.root / "dev.npz"
        np.savez(self.packet, x=np.arange(3), split="development")

    def start(self, **kwargs):
        return Studio(self.root / "out", self.packet, "study", **kwargs)

    def do(self, studio, a, **kwargs):
        return studio.step(a, seal=studio.report()["seal"], **kwargs)

    def test_resume(self):
        s = self.start()
        initial = s.report()["seal"]
        self.do(s, OPEN)
        s = self.start()
        with self.assertRaises(ValueError):
            s.step(FINISH, seal=initial)
        self.do(s, FINISH)
        self.assertEqual(self.start().report()["status"], "finished")
        with self.assertRaises(ValueError):
            self.do(s, OPEN)
        with self.assertRaises(ValueError):
            s.confirm(self.packet, self.root/"registry")

    def test_portable_freeze_and_recovery(self):
        from tools.replay_studio import CONFIG
        from heliades.journal import Journal
        frozen = json.loads((CONFIG / "freeze.json").read_text())
        seals = []
        for d in ("one", "two"):
            log = Journal(self.root / d / "confirmation.sqlite",
                          dict(protocol=frozen["protocol"], registry=str(self.root / d / "shared.db")))
            event = log.events()[0]
            self.assertEqual(event["body"]["protocol"], frozen["protocol"])
            seals.append(event["seal"])
        self.assertNotEqual(*seals)

    def test_dependencies_and_memory(self):
        s = self.start()
        self.do(s, OPEN)
        self.do(s, dict(op="close", id="a", reason="failed", lesson="bad threshold"))
        self.do(s, dict(OPEN, id="b", parent="a"))
        self.assertIn("bad threshold", s.prompt(s.log.events())[1]["content"])
        self.assertIn("error", self.do(s, dict(op="run", id="a", reason="closed")))
        self.assertIn("history", self.do(s, dict(op="recall", id="b", turn="turn/2", reason="check")))
        self.assertIn("error", self.do(s, dict(FINISH, nominate="turn/1")))

    def test_bad_action_and_limit(self):
        s = self.start(turns=2)
        self.assertIn("error", self.do(s, {}))
        self.assertIn("error", self.do(s, dict(OPEN, id="../dev")))
        self.assertEqual(s.report()["status"], "turn_limit")

    def test_holdout_and_drift(self):
        self.start()
        np.savez(self.packet, x=np.arange(4))
        with self.assertRaises(ValueError):
            self.start()
        np.savez(self.packet, split="confirmation")
        with self.assertRaises(ValueError):
            self.start()

    def test_live_budget(self):
        s = self.start(live=True, budget=6000)
        self.do(s, None, provider=lambda m: (json.dumps(OPEN), {"prompt_tokens": 10, "completion_tokens": 5}))
        self.assertEqual(s.report()["status"], "budget_limit")
        self.assertEqual(s.report()["spending"]["calls"], 1)

    def test_pool(self):
        from heliades.funding import initialize
        path = self.root / "pool"
        initialize(path, 6000)
        s = self.start(live=True, budget=12000, allowance=path)
        self.do(s, None, provider=lambda m: (json.dumps(OPEN), {"prompt_tokens": 20, "completion_tokens": 10}))
        other = Studio(self.root / "second", self.packet, "two", live=True, budget=12000, allowance=path)
        self.assertEqual(other.report()["status"], "shared_budget_limit")

    def test_pending_bill(self):
        s = self.start(live=True, budget=6000)
        def interrupted(messages):
            raise TimeoutError
        with self.assertRaises(TimeoutError):
            self.do(s, None, provider=interrupted)
        with self.assertRaisesRegex(ValueError, "unresolved bill"):
            self.do(self.start(live=True, budget=6000), None, provider=interrupted)

    def test_live_feedback(self):
        replies = iter([OPEN, dict(op="close", id="a", reason="confounded", lesson="change data"), FINISH])
        def provider(messages):
            if '"remaining": 1' in messages[1]["content"]:
                self.assertIn("change data", messages[1]["content"])
            return json.dumps(next(replies)), {"prompt_tokens": 60, "completion_tokens": 30}
        s = self.start(turns=3, live=True, budget=18000)
        while s.report()["status"] == "active":
            self.do(s, None, provider=provider)
        self.assertEqual(s.report()["spending"]["calls"], 3)

    def test_arxiv(self):
        with patch("heliades.studio.urlopen") as req:
            req.return_value.__enter__.return_value.read.return_value = (
                b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Sun</title></entry></feed>')
            self.assertEqual(arxiv("solar")[0]["title"], "Sun")
        s = self.start()
        self.do(s, OPEN)
        self.assertIn("error", self.do(s, dict(op="search", id="a", query="test",
                                               reason="read", source="arxiv")))

    @unittest.skipUnless(sys.platform == "linux", "Linux seccomp worker")
    def test_parallel(self):
        s = self.start()
        self.do(s, OPEN)
        self.do(s, dict(OPEN, id="b", parent="a"))
        action = dict(op="batch", reason="two arms", jobs=[
            dict(id="a", files={"a.py":"x=data['x']", "main.py":"result=int(x.sum())"}),
            dict(id="b", files={"main.py":"result=1/0"})])
        out = self.do(s, action)["branches"]
        self.assertEqual(out["a"], {"result": 3})
        self.assertIn("error", out["b"])
        self.assertEqual(s.report()["topics"]["b"]["turns"], 1)

    @unittest.skipUnless(sys.platform == "linux", "Linux seccomp worker")
    def test_workspace(self):
        for code in ("open('/etc/hostname')", "import socket; socket.socket()",
                     "import os; os.fork()", "result=float('nan')", "result='a'*40000"):
            self.assertIn("error", execute(self.packet, {"main.py":code}))
        self.assertEqual(execute(self.packet, {"main.py":"while True: pass"}, .2), {"error":"timeout"})
        with self.assertRaises(ValueError):
            execute(self.packet, {"../bad.py":"pass","main.py":"pass"})

    def test_intersection(self):
        errors = {i: dict(both=0, ha=1, wl=1, lagged=1, persistence=1) for i in range(12)}
        self.assertTrue(compare(errors)["supported"])
        errors[1]["wl"] = 0
        self.assertFalse(compare(errors)["supported"])


if __name__ == "__main__":
    unittest.main()
