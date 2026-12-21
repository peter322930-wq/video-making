"""A tiled reveal must preserve coordinates, source frames and beat boundaries."""

import sys
import unittest
from pathlib import Path

from PIL import Image, ImageChops

SKILL = Path(__file__).resolve().parents[1] / "skills/video-studio"
sys.path.insert(0, str(SKILL / "scripts"))
import grid
import timeline


class GridTests(unittest.TestCase):
    def setUp(self):
        self.style = timeline.read(SKILL / "assets/style.json")
        self.old = Image.new("RGB", (1280, 720), "#101010")
        self.new = Image.linear_gradient("L").resize((1280, 720)).convert("RGB")

    def test_nine_equal_steps(self):
        # Every ten frames a cell resolves, including uneven 426/427-pixel widths.
        expected = self.old.copy()
        for step, cell in enumerate((0, 3, 6, 7, 8, 5, 2, 1, 4), 1):
            y, x = divmod(cell, 3)
            edges = [0, 426, 853, 1280]
            box = edges[x], y * 240, edges[x + 1], (y + 1) * 240
            expected.paste(self.new.crop(box), box)
            frame = grid.reveal(self.old, self.new, step * 10 - 1, 90, self.style)
            self.assertIsNone(ImageChops.difference(expected, frame).getbbox())

    def test_center_accent_only_and_no_mutation(self):
        before = self.old.tobytes(), self.new.tobytes(), dict(self.style)
        a = grid.reveal(self.old, self.new, 84, 90, self.style)
        b = grid.reveal(self.old, self.new, 84, 90, dict(self.style, accent="#69e900"))
        left, top, right, bottom = ImageChops.difference(a, b).getbbox()
        self.assertTrue(590 <= left < right <= 690 and 310 <= top < bottom <= 410)
        self.assertEqual(
            a.tobytes(), grid.reveal(self.old, self.new, 84, 90, self.style).tobytes()
        )
        a.paste("white", (0, 0, *a.size))
        self.assertEqual(before, (self.old.tobytes(), self.new.tobytes(), self.style))

    def test_short_and_uneven_durations(self):
        # No single-frame emblem or backward steps on abbreviated transitions.
        white = Image.new("RGB", self.old.size, "white")
        for d in (0, 1, 4, 9, 16, 35, 77, 90):
            with self.subTest(duration=d):
                previous = self.old
                for age in range(d) if 1 < d < 35 else (max(0, d - 1),):
                    frame = grid.reveal(self.old, white, age, d, self.style)
                    if d < 36:
                        self.assertIsNone(ImageChops.subtract(previous, frame).getbbox())
                    previous = frame
                self.assertEqual(frame.mode, "RGB")
                self.assertEqual(frame.size, (1280, 720))
                self.assertEqual(frame.tobytes(), white.tobytes())
                self.assertIsNot(frame, white)

    def test_reject_inconsistent_canvas(self):
        with self.assertRaises(ValueError):
            grid.reveal(self.old, self.new.crop((0, 0, 100, 100)), 0, 90, self.style)
