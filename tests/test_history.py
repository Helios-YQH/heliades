"""Historical registries must survive a fresh checkout without scoring a single frame."""

import json
import sqlite3
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from heliades.history import BOUND, seed
from heliades.validation import evaluate, register_units, reserve
from tools.compare_freezes import compare

ROOT = Path(__file__).resolve().parents[1] / "configs"


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "history.sqlite"
        self.frozen = json.loads((ROOT / "discovery/transfer-freeze.json").read_text())

    def test_fresh_registry_blocks_plan_drift_before_data_access(self):
        plan = self.frozen["protocol"]
        plan["plan"]["parameters"]["formula"] = "result=std(z[disk])"
        with patch("heliades.validation.SolarStudies.independent") as read:
            with self.assertRaisesRegex(ValueError, "another protocol"):
                evaluate(None, {}, plan)
            read.assert_not_called()
        with self.assertRaisesRegex(ValueError, "another protocol"):
            reserve(self.path, plan)
        self.assertFalse(self.path.exists())

    def test_hydration_skips_missing_images_and_blocks_repackaging(self):
        first = seed(self.path, ROOT)
        self.assertEqual(first, seed(self.path, ROOT))
        self.assertEqual(first["sealed_frames"], 218)
        self.assertEqual(first["counts"]["kso/frame"], 388)
        reserve(self.path, self.frozen["protocol"])
        day = {"days": {date(2016, 6, 28)}, "exposures": set()}
        with self.assertRaisesRegex(ValueError, "registered day"):
            register_units(self.path, "gong", day, "different")
        reserved = {"days": {date(2019, 2, 3)}, "exposures": set()}
        with self.assertRaisesRegex(ValueError, "not released"):
            register_units(self.path, "gong", reserved)
        with self.assertRaisesRegex(ValueError, "not released"):
            register_units(self.path, "gong", reserved, "different")

    def test_conflicting_registry_rolls_back(self):
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE consumed(packet TEXT PRIMARY KEY, plan TEXT)")
            db.execute("INSERT INTO consumed VALUES (?,?)", (list(BOUND)[-1], "other"))
        with self.assertRaisesRegex(ValueError, "conflicting historical"):
            seed(self.path, ROOT)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM consumed").fetchone()[0], 1)

    def test_audit_uses_frame_identity_even_after_relabelling(self):
        other = json.loads(json.dumps(self.frozen))
        other["protocol"]["confirmation_sha256"] = "1" * 64
        other["protocol"]["plan"]["question"] = "another question"
        a = {"20160628": {"a": "abc"}}
        b = {"20160629": {"b": "abc"}}
        self.assertEqual(compare(self.frozen, other, a, b)["status"], "overlap_review")
        with self.assertRaisesRegex(ValueError, "different raw"):
            compare(self.frozen, self.frozen, a, b)

    def test_exact_archival_replay_never_replaces_canonical_reservation(self):
        from heliades.history import check_binding
        replay = json.loads((ROOT / "studio/freeze.json").read_text())["protocol"]
        self.assertEqual(check_binding(replay), "archival_replay")
        seed(self.path, ROOT)
        reserve(self.path, replay)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(dict(db.execute("SELECT * FROM consumed")), BOUND)
            self.assertEqual(db.execute("SELECT count(*) FROM replays").fetchone()[0], 1)
        replay["decision"] = "other"
        with self.assertRaisesRegex(ValueError, "another protocol"):
            reserve(self.path, replay)
