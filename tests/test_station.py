import copy
import json
import tempfile
import unittest
from pathlib import Path

from heliades.cli import main
from heliades.site import ingest


def slot(index=0, offset=4):
    prefix = f"2024-06-01T08:{index:02d}"

    def item(char, s):
        return {
            "utc": prefix + f":{s:02d}+00:00",
            "sha256": char * 64,
            "gradient": 0.04,
            "exposure_s": 0.0001,
        }

    return {
        "minute": prefix + ":00+00:00",
        "observations": {"ha": item("a", 10), "wl": item("b", 10 + offset)},
    }


class StationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "station.sqlite"

    def test_ingest_boundaries(self):
        first = slot(offset=-5)
        second = slot(1, 6)
        second["observations"]["ha"]["sha256"] = "c" * 64
        second["observations"]["wl"]["sha256"] = "d" * 64
        missing = slot(2)
        missing["observations"] = {"ha": None, "wl": None}
        ingest(self.path, "mock", [first])
        result = ingest(self.path, "mock", [first, second, missing])
        self.assertEqual(result["status"], {"close_pair": 1, "offset_pair": 1, "missing": 1})
        self.assertEqual(result["frames"], 4)
        twin = ingest(
            self.path.with_name("other.sqlite"), "mock", [first, second, missing], window=5
        )
        self.assertEqual(result["last_seal"], twin["last_seal"])
        self.assertEqual(ingest(self.path, "mock", [first, second, missing]), result)
        with self.assertRaises(ValueError):
            ingest(self.path, "mock", [slot(offset=-4)])
        with self.assertRaises(ValueError):
            ingest(self.path, "mock", [slot(3)])

    def test_bad_slots(self):
        for change in (
            {"utc": "2024-06-01T08:00:11"},
            {"gradient": float("nan")},
            {"sha256": "bad"},
            {"utc": "2024-06-01T08:01:10+00:00"},
            {"exposure_s": -1},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                item = slot()
                item["observations"]["ha"].update(change)
                ingest(self.path, "mock", [item])
        with self.assertRaises(ValueError):
            ingest(self.path, "mock", [{"minute": slot()["minute"], "observations": {}}])

    def test_unpaired(self):
        entry = slot()
        entry["observations"]["ha"] = None
        before = copy.deepcopy(entry)
        self.assertEqual(len(ingest(self.path, "mock", [entry])["review"]), 1)
        self.assertEqual(entry, before)
        with self.assertRaises(ValueError):
            ingest(self.path, "other", [entry])

    def test_public_cli(self):
        import contextlib
        import io

        path = self.path.with_suffix(".json")
        path.write_text(json.dumps([slot()]))
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(
                main(["site-replay", str(path), "--journal", str(self.path), "--station", "demo"]),
                0,
            )
        self.assertEqual(json.loads(stdout.getvalue())["frames"], 2)
