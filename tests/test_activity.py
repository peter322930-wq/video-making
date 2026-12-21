"""Local motion, repeat timing and optical false positives on generated media."""

import json
import subprocess as sp
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops

SKILL = Path(__file__).resolve().parents[1] / "skills/video-studio"
sys.path.insert(0, str(SKILL / "scripts"))
from activity import CellMotion
from study import peaks
from syncmap import analyze


class MotionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_still_pan_fade_and_flash(self):
        motion = CellMotion(5)
        image = Image.new("RGB", (90, 54))
        for n in range(100):
            if 10 <= n < 30:
                image = Image.new("RGB", (90, 54), (10 * n - 100,) * 3)
            if n == 40:
                image = Image.new("RGB", (90, 54), "white")
            if n >= 41:
                image = Image.linear_gradient("L").resize((90, 54)).convert("RGB")
                image = ImageChops.offset(image, 0, n - 41)
            motion.add(image)
        self.assertEqual(motion.review(0, 20, [], peaks, self.root), [])
        self.assertFalse((self.root / "accents.jpg").exists())

    def test_skip_boundary_neighbours_and_long_window_images(self):
        motion = CellMotion(17)
        for n in range(60):
            image = Image.new("RGB", (90, 54))
            if n >= 13:
                image.paste("red", (30, 0, 60, 18))
            if n >= 30:
                image.paste("white", (30, 18, 60, 36))
            motion.add(image)
        events = motion.review(8, 30, [0.3333], peaks, self.root)
        self.assertEqual(len(events), 1)
        self.assertEqual((events[0]["time_s"], events[0]["row"], events[0]["column"]), (9, 2, 2))
        self.assertNotIn("pair", events[0])
        self.assertFalse((self.root / "accents.jpg").exists())

    def test_cli_two_passes_same_boundaries_and_absolute_frames(self):
        source = self.root / "local.mkv"
        raw = []
        for n in range(90):
            pic = Image.new("RGB", (180, 90), "#152532")
            for j in range(6):
                if n >= 25 + 10 * j:
                    x, y = j % 3 * 60, j // 3 * 30
                    pic.paste("orange", (x, y, x + 60, y + 30))
            raw.append(pic.tobytes())
        sp.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "rawvideo",
                "-pixel_format",
                "rgb24",
                "-s",
                "180x90",
                "-r",
                "20",
                "-i",
                "-",
                "-vcodec",
                "ffv1",
                source,
            ],
            input=b"".join(raw),
            check=True,
        )
        for name, extra in [("normal", []), ("detail", ["--rhythm", "--project-fps", "60"])]:
            sp.run(
                [
                    sys.executable,
                    SKILL / "scripts/study.py",
                    source,
                    "--start",
                    "1",
                    "--fps",
                    "20",
                    "--out",
                    self.root / name,
                    *extra,
                ],
                check=True,
                capture_output=True,
            )
        out = self.root / "detail"
        self.assertEqual(
            (self.root / "normal/study.json").read_bytes(), (out / "study.json").read_bytes()
        )
        self.assertFalse((self.root / "normal/rhythm.json").exists())
        result = json.loads((out / "rhythm.json").read_text())
        self.assertEqual(result["boundaries"], [])
        self.assertEqual([e["frame"] for e in result["accents"]], [75, 105, 135, 165, 195, 225])
        self.assertEqual(result["accent_runs"][0]["mean_interval_s"], 0.5)
        self.assertEqual(result["accent_runs"][0]["count"], 6)
        self.assertTrue(all(e["match"] == "none" for e in result["accents"]))
        with Image.open(out / "accents.jpg") as sheet:
            sheet.verify()

    def test_repetitions_do_not_cross_cuts(self):
        data = {
            "video": {"sample_fps": 30, "cuts_s": [1.25]},
            "window": {"start_s": 0, "duration_s": 3},
        }
        accents = [{"time_s": n / 2} for n in range(6)]
        result = analyze(data, self.root / "no.tsv", 30, accents)
        self.assertEqual(result["accent_runs"], [])
        self.assertEqual(result["summary"]["boundary_count"], 1)
        self.assertEqual(result["summary"]["accent_count"], 6)

    def test_half_frame_rounding(self):
        data = {
            "video": {"sample_fps": 60, "cuts_s": [0.0833]},
            "window": {"start_s": 0, "duration_s": 1},
        }
        path = self.root / "hits.tsv"
        self.assertEqual(analyze(data, path, 30)["boundaries"][0]["frame"], 3)
        self.assertEqual(analyze(data, path, 30, [{"time_s": 0.0833}])["accents"][0]["frame"], 3)
        data["audio"] = {"tempo_candidates": []}
        path.write_text("seconds\tstrength\n0.5800\t1\n")
        self.assertEqual(analyze(data, path, 25)["boundaries"][0]["onset_frame"], 15)
