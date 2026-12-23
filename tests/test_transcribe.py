import contextlib
import io
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from transcribe import RATE, annotate, parse, windows


class DraftTest(unittest.TestCase):
    turns = [{"start_ms": 0, "end_ms": 4000, "speaker": "A"},
             {"start_ms": 1800, "end_ms": 2250, "speaker": "B"},
             {"start_ms": 3900, "end_ms": 88000, "speaker": "C"}]

    def test_coverage(self):
        for turns in ([], self.turns):
            samples = np.zeros(92*RATE + 313)
            parts = list(windows(samples, turns))
            self.assertEqual(parts[0][0], 0)
            self.assertEqual(parts[-1][1], len(samples))
            self.assertTrue(all(0 < b-a <= RATE*26 for a, b in parts))
            self.assertTrue(all(a[1] == b[0] for a, b in zip(parts, parts[1:])))

    def test_overlap(self):
        row = annotate(0, 3000, self.turns, "你好", True)
        self.assertIsNone(row["speaker"])
        self.assertIn("multiple_voices", row["flag"])
        self.assertEqual(annotate(0, 1800, self.turns, "你好", True)["speaker"], "A")

    def test_flags(self):
        self.assertIn("empty", annotate(0, 500, [], "", False)["flag"])
        self.assertIn("unknown", annotate(0, 500, [], "嗯", True)["flag"])
        self.assertIn("repetition", annotate(0, 3000, [], "嗯。" * 9, False)["flag"])

    def test_defaults(self):
        base = [__file__, "-o", str(Path(__file__) / "unused")]
        self.assertEqual(parse(base).hotword, [])
        self.assertIsNone(parse(base).speakers)
        self.assertIsNone(parse(base).diarize)
        self.assertEqual(parse(base + ["--clip", "50", "500", "--hotword", "示例"]).hotword, ["示例"])
        with contextlib.redirect_stderr(io.StringIO()):
            for extra in (["--hotword", "示例"], ["--speakers", "2"], ["--clip","2","1"],
                          ["-o", __file__]):
                with self.assertRaises(SystemExit):
                    parse(base + extra)

    def test_primary_hint_is_not_an_attribution(self):
        row = annotate(0, 3000, self.turns, "示例", True)
        self.assertEqual(row["primary_hint"], "A")
        self.assertIsNone(row["speaker"])
        self.assertIsNone(annotate(1800, 2100, self.turns, "示例", True)["primary_hint"])
