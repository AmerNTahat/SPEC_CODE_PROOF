"""Exercise a self-contained episode, local media boundaries and chapter timing."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
import wave

from PIL import Image

from .encoding import highlights
from .production import render
from .validation import asset, probe


class TutorialTests(unittest.TestCase):
    def test_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            with self.assertRaises(ValueError):
                asset(root, "../outside.wav")
            with self.assertRaises(ValueError):
                list(highlights([[2, 1, 2, 3, 4, 5]]))

    def test_short_tutorial(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            with wave.open(str(project/"voice.wav"), "wb") as f:
                f.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
                f.writeframes(bytes(48000))
            for name in ("before", "after"):
                Image.new("RGB", (1600, 900), "white" if name == "before" else "gray").save(
                    project/f"{name}.png")
            rows = [
                dict(scene="intro", chapter="Start", pause=1),
                dict(scene="example", chapter="Evidence", speaker="Sage", text="Review this.",
                     audio="voice.wav", frame="before.png", sequence=[[.5, "after.png"]]),
            ]
            (project/"episode.json").write_text(json.dumps(rows))
            (project/"cards.json").write_text(json.dumps({"cards": {"intro": ["Test", "Review", []]}}))
            (project/"clips.json").write_text("{}")
            out = project/"output"
            movie = render(project, out)
            approval = (out / "README.md").read_text()
            self.assertIn("Human-guided · Final human review is ongoing", approval)
            self.assertIn(sha256(movie.read_bytes()).hexdigest(), approval)
            self.assertEqual(len(probe(movie)["chapters"]), 2)
            self.assertIn("00:00:01,000 --> 00:00:02,600", (out/"transcript/english.srt").read_text())
            with self.assertRaises(FileExistsError):
                render(project, out)
