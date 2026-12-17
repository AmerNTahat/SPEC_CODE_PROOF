"""Regression checks for script validation and caption timing without Firefox."""
import json
from pathlib import Path
import tempfile
import unittest

from . import load, stamp


class DemoTests(unittest.TestCase):
    def setUp(self):
        directory = Path(__file__).resolve().parent
        self.dashboard = directory.parent / "docs/dashboard"
        self.script = directory / "scripts/sng.json"
        self.data = load(self.script, self.dashboard)

    def test_example(self):
        self.assertEqual(len(self.data["cues"]), 6)
        for cue in self.data["cues"]:
            self.assertIn(cue["expect"], (self.dashboard / cue["page"]).read_text())

    def test_invalid_cues(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.json"
            for key, bad in [("page", "../FILE_GUIDE.md"), ("view", "execute"),
                             ("text", "x" * 181), ("speaker", "unknown")]:
                with self.subTest(key=key):
                    data = json.loads(self.script.read_text())
                    data["cues"][0][key] = bad
                    path.write_text(json.dumps(data))
                    with self.assertRaises((FileNotFoundError, ValueError)):
                        load(path, self.dashboard)

    def test_caption_hour_rollover(self):
        self.assertEqual(stamp(3600123), "01:00:00,123")

    def test_tour_structure(self):
        tour = json.loads(self.script.with_name("dashboard-tour.json").read_text())
        self.assertEqual(tour["engine"], "kokoro")
        self.assertEqual(len(set(tour["voices"].values())), 2)
        self.assertEqual(len({c["chapter"] for c in tour["cues"]}), 5)
        for cue in tour["cues"]:
            self.assertIn(cue["speaker"], tour["voices"])
            self.assertLessEqual(len(cue["text"]), 180)

    def test_tour_rejects_unknown_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps(dict(self.data, engine="unsupported")))
            with self.assertRaises(ValueError):
                load(path, self.dashboard)

    def test_editor_asset_binding(self):
        from .inserts import enrich
        script = self.script.with_name("dashboard-tour-v2.json")
        data = json.loads(script.read_text())
        cue = next(c for c in data["cues"] if c["view"] == "editor")
        self.assertTrue(enrich(data, cue, self.dashboard, script)["image"].startswith("iVBOR"))
        data["editor_capture"]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            enrich(data, cue, self.dashboard, script)

    def test_budget_spend_and_completion(self):
        from .inserts import enrich
        from hashlib import sha256
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "accounting").mkdir()
            path = root / "accounting/SNG.csv"
            path.write_text("K,Model,0/1,,,,14,\nK+,Model,1/1,,,,12,12\n"
                            "K,gpt-6-astra,,,,14,3.00,—\nK+,gpt-6-astra,,,,12,2.00,2.00\n")
            data = {"accounting_sha256": sha256(path.read_bytes()).hexdigest()}
            rows = enrich(data, {"view": "budget"}, root, self.script)["costs"]
            self.assertEqual(rows[0][-2:], ["$3.00", "∞  ·  outside budget"])
            self.assertEqual(rows[1][-2:], ["$2.00", "$2.00"])

    def test_offline_tour_inputs(self):
        from .inserts import enrich
        from .prepare import prepare
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "dashboard"
            prepare(out)
            with self.assertRaises(FileExistsError):
                prepare(out)
            html = (out / "SNG-learning.html").read_text()
            self.assertNotIn("scp-evidence://", html)
            self.assertNotIn("/home/", html)
            self.assertEqual(html.count('class="preview"'), 2)
            for name in ["dashboard-tour.json", "dashboard-tour-v2.json"]:
                script = self.script.with_name(name)
                data = load(script, out)
                for cue in data["cues"]:
                    enrich(data, cue, out, script)

    def test_published_tour(self):
        from .inserts import enrich
        script = self.script.with_name("dashboard-tour-v2.json")
        data = load(script, self.dashboard)
        self.assertEqual(data["max_seconds"], 480)
        captions = (self.dashboard.parent / "video/dashboard-tour.en.srt").read_text()
        blocks = captions.strip().split("\n\n")
        self.assertEqual(len(blocks), len(data["cues"]))
        for block, cue in zip(blocks, data["cues"]):
            self.assertEqual(block.splitlines()[2], cue["speaker"] + ": " + cue["text"])
        cue = next(c for c in data["cues"] if len(c.get("panes", [])) == 2)
        self.assertTrue(all(p["image"].startswith("iVBOR") for p in
                            enrich(data, cue, self.dashboard, script)["panes"]))
        data["captures"][cue["panes"][0]["asset"]]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            enrich(data, cue, self.dashboard, script)

    def test_tour_limit_includes_pause(self):
        import wave
        from . import assemble
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            with wave.open(str(out / "001.wav"), "wb") as audio:
                audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                audio.writeframes(bytes(16000))
            data = dict(self.data, cues=self.data["cues"][:1], max_seconds=1)
            with self.assertRaisesRegex(ValueError, "Shorten the script"):
                assemble(data, self.dashboard, out, ["Example"])
            self.assertFalse((out / "demo.mp4").exists())
