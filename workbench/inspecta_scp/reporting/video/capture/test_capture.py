"""Check capture selection and output protection without a desktop."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from .dashboard import Dashboard, opener
from .editor import record
from .grammar import install


class CaptureTests(unittest.TestCase):
    def test_compare(self):
        command = Mock(side_effect=[None, "detail", "uri"])
        with patch.object(opener, "command",
                          return_value=["editor", "--diff", "before", "after"]) as resolve:
            pair = Dashboard(command, __file__).comparison("Rule")
            resolve.assert_called_once()
            self.assertEqual(pair, (Path("before"), Path("after")))

    def test_new_output(self):
        with self.assertRaises(FileExistsError):
            record("editor", [__file__]*2, __file__, 1)
        with self.assertRaises(ValueError):
            record("editor", [__file__]*2, "unused.mp4", 2, [(3, 1)])

    def test_private_grammar(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = {}
            extensions = install(Path(tmp), settings)
            self.assertTrue(list(extensions.glob("*/sysml.tmLanguage.json")))
            self.assertEqual(settings["files.associations"]["*.rs"], "rust")
