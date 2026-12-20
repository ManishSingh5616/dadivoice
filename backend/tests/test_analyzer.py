# -*- coding: utf-8 -*-
import os, sys, unittest
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src"))
sys.path.insert(0, HERE)
from analyzer import analyze  # noqa: E402
from sample_data import make_transcribe  # noqa: E402


class AnalyzerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = analyze(make_transcribe())
        cls.types = [f["type"] for f in cls.r["flags"]]

    def test_steps_and_chatter(self):
        texts = [s["text"] for s in self.r["steps"]]
        self.assertEqual(len(texts), 10)                     # 11 lines, 1 chatter line dropped
        self.assertFalse(any("ध्यान" in t for t in texts))

    def test_expected_flag_types(self):
        for t in ("visual_endpoint", "vague_quantity", "unit_ambiguous", "low_confidence"):
            self.assertIn(t, self.types)

    def test_gesture_merged_into_vague_amount(self):
        step2 = [f for f in self.r["flags"] if f["stepN"] == 2]
        self.assertEqual(len(step2), 1)
        self.assertEqual(step2[0]["type"], "vague_quantity")
        self.assertIn("hand", step2[0]["question"])

    def test_vague_time_dropped_when_endpoint_present(self):
        self.assertNotIn("vague_time", self.types)

    def test_duration_and_concrete_quantity_not_flagged(self):
        self.assertEqual(self.r["steps"][3]["durationMin"], 10)
        milk = [f for f in self.r["flags"] if f["stepN"] == 5]
        self.assertIn("दूध", self.r["steps"][4]["text"])
        self.assertEqual(milk, [])                           # "aadha litre" is a real measurement

    def test_frame_times_inside_video(self):
        for f in self.r["flags"]:
            if f["needsFrame"]:
                self.assertGreater(f["frameAt"], 0)
        ep = [f for f in self.r["flags"] if f["type"] == "visual_endpoint"]
        self.assertTrue(all(f["frameAt"] > f["endSec"] for f in ep))

    def test_ids_unique_and_linked(self):
        ids = [f["id"] for f in self.r["flags"]]
        self.assertEqual(len(ids), len(set(ids)))
        linked = [i for s in self.r["steps"] for i in s["flagIds"]]
        self.assertEqual(sorted(ids), sorted(linked))

    def test_phrases_are_exact_substrings(self):
        for f in self.r["flags"]:
            self.assertIn(f["phrase"], self.r["steps"][f["stepN"] - 1]["text"])

    def test_safety_notes(self):
        self.assertTrue(any("splatter" in n for n in self.r["safety"]))
        self.assertTrue(any("Milk" in n for n in self.r["safety"]))

    def test_hinglish_roman_script(self):
        lines = ["pehle gajar ko grate kar lo", "ab kadhai mein ghee dalo thoda sa ghee aise",
                 "phir gajar daalo aur bhuno jab tak rang badal na jaye", "ek chammach doodh daalo"]
        r = analyze(make_transcribe(lines, low_conf=(), language="en-IN"))
        types = [f["type"] for f in r["flags"]]
        self.assertIn("vague_quantity", types)
        self.assertIn("visual_endpoint", types)
        self.assertIn("unit_ambiguous", types)


if __name__ == "__main__":
    unittest.main()
