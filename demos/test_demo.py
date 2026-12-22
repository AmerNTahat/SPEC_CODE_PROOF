"""Regression checks for script validation and caption timing without Firefox."""
import json
from pathlib import Path
import tempfile
import unittest

from . import load, stamp


class DemoTests(unittest.TestCase):
    def episode_dir(self):
        return (self.dashboard.parents[1] / "workbench/inspecta_scp/reporting/video"
                / "examples/episode_01")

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
        cues = json.loads((self.episode_dir() / "episode.json").read_text())
        self.assertEqual({c["speaker"] for c in cues if c["speaker"]}, {"Sage", "Vera"})
        chapters = [c["chapter"] for c in cues]
        self.assertEqual(len(set(chapters)), 9)
        self.assertEqual(sum(a != b for a, b in zip(chapters, chapters[1:])), 8)
        manifest = (self.episode_dir() / "SHA256SUMS").read_text().splitlines()
        assets = {name: digest for digest, name in (line.split() for line in manifest)}
        clips = json.loads((self.episode_dir() / "clips.json").read_text())
        self.assertEqual(len(clips), 7)
        for clip in clips.values():
            self.assertEqual(assets[clip["file"]], clip["sha256"])
        for cue in cues:
            for key in ("audio", "frame"):
                if key in cue:
                    self.assertIn(cue[key], assets)
            for fraction, image in cue.get("sequence", []):
                self.assertTrue(0 < fraction < 1)
                self.assertIn(image, assets)

    def test_tour_rejects_unknown_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps(dict(self.data, engine="unsupported")))
            with self.assertRaises(ValueError):
                load(path, self.dashboard)

    def test_editor_asset_binding(self):
        from .inserts import enrich
        from hashlib import sha256
        image = self.dashboard.parent / "video/scp-episode-1.png"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets").mkdir()
            raw = image.read_bytes()
            (root / "assets/test.png").write_bytes(raw)
            ref = {"name": "test.png", "sha256": sha256(raw).hexdigest()}
            data = {"editor_capture": ref, "captures": {"preview": ref}}
            for cue in [{"view": "editor"}, {"view": "capture", "panes": [{"asset": "preview"}] * 2}]:
                script = root / "example.json"
                result = enrich(data, cue, self.dashboard, script)
                for pane in result.get("panes", [result]):
                    self.assertTrue(pane["image"].startswith("iVBOR"))
                ref["sha256"] = "0" * 64
                with self.assertRaises(ValueError):
                    enrich(data, cue, self.dashboard, script)
                ref["sha256"] = sha256(raw).hexdigest()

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
            data = load(self.script, out)
            for cue in data["cues"]:
                self.assertEqual(enrich(data, cue, out, self.script), cue)

    def test_published_tour(self):
        video = self.dashboard.parent / "video"
        cues = json.loads((self.episode_dir() / "episode.json").read_text())
        speech = [c for c in cues if c["speaker"]]
        captions = (video / "captions/scp-episode-1.en.srt").read_text()
        blocks = captions.strip().split("\n\n")
        self.assertEqual(len(blocks), len(speech))
        for block, cue in zip(blocks, speech):
            self.assertEqual(block.splitlines()[2], cue["speaker"] + ": " + cue["text"].rstrip())
        chapters = (video / "scp-episode-1.chapters.txt").read_text().splitlines()
        expected = dict.fromkeys(c["chapter"].split(maxsplit=1)[1] for c in cues)
        self.assertEqual([line.split(maxsplit=1)[1] for line in chapters], list(expected))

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
