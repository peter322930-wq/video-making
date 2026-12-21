"""Exercise the optional explainer templates and 720p output-space highlights."""

import json
import subprocess
import sys
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

SKILL = Path(__file__).resolve().parents[1] / "skills/video-studio"
sys.path.insert(0, str(SKILL / "scripts"))
import compose
import studio
import timeline


class IntroTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def test_templates(self):
        for mode in ("industry", "company", "website"):
            root = self.root / mode
            subprocess.run(
                [sys.executable, SKILL / "scripts/studio.py", "init", root, "--intro", mode],
                check=True,
                capture_output=True,
            )
            p, s = timeline.load_project(root)
            self.assertEqual((p["fps"], p["shots"][-1]["end"]), (60, 720))
            self.assertEqual(len(p["cues"]), 4)
            with wave.open(str(root / p["audio"])) as track:
                self.assertEqual(track.getnframes(), track.getframerate() * 12)
            self.assertEqual(
                sum(len(x.get("highlights", [])) for x in p["shots"]),
                3 if mode == "website" else 0,
            )
            if compose.font_path(root, s, "文"):
                for cue in p["cues"]:
                    _, y, _ = compose.lettering(root, s, cue)
                    if mode == "website":
                        self.assertGreaterEqual(y, 570)
            p["cues"] = []  # Also exercise the plates on CI without CJK fonts.
            for n in [60, 225, 420, 625]:
                self.assertEqual(next(compose.frames(root, p, s, n, n + 1))[1].size, (1280, 720))

    def test_highlight_timing_and_no_leakage(self):
        studio.init(self.root, True)
        p, s = timeline.load_project(self.root)
        p["shots"][0].update(
            end=10,
            highlights=[
                dict(start=1, end=4, box=[8, 9, 80, 50]),
                dict(start=5, end=10, box=[90, 50, 80, 50]),
            ],
        )
        p["shots"].append(dict(start=10, end=35, kind="solid", color="paper", transition="wipe"))
        s["entry_frames"] = 0
        frames = dict(compose.frames(self.root, p, s, 0, 11))
        self.assertNotEqual(frames[0].getpixel((8, 9)), frames[1].getpixel((8, 9)))
        self.assertEqual(frames[0].getpixel((35, 27)), frames[1].getpixel((35, 27)))
        self.assertEqual(frames[0].tobytes(), frames[4].tobytes())
        self.assertNotEqual(frames[4].getpixel((90, 50)), frames[5].getpixel((90, 50)))
        for i in (6, 10):
            part = next(compose.frames(self.root, p, s, i, i + 1))[1]
            self.assertEqual(part.tobytes(), frames[i].tobytes())

    def test_invalid_boxes_and_timing(self):
        studio.init(self.root, True)
        p, _ = timeline.load_project(self.root)
        mark = dict(start=1, end=60, box=[76, 294, 462, 96])
        for marks in (
            None,
            {},
            [1],
            [mark, mark],
            [dict(mark, end=121)],
            [dict(mark, start=60)],
            [dict(mark, box=[0, 0, 0, 6])],
            [dict(mark, box=[1, 0, 1280, 720])],
            [dict(mark, box=[0, 0, 10, True])],
            [dict(mark, box=[0, 0, 3])],
        ):
            p["shots"][0]["highlights"] = marks
            (self.root / "project.json").write_text(json.dumps(p), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "highlight"):
                timeline.load_project(self.root)
