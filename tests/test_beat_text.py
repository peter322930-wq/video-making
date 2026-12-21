"""Synthetic frame-accurate group reveals, including CJK when a local font is available."""

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops

SKILL = Path(__file__).resolve().parents[1] / "skills/video-studio"
sys.path.insert(0, str(SKILL / "scripts"))
import compose
import timeline


class BeatTextTests(unittest.TestCase):
    def setUp(self):
        self.style = timeline.read(SKILL / "assets/style.json")
        self.cue = dict(
            start=3,
            end=14,
            max_width=350,
            text="WiN",
            beats=[dict(at=3, text="W"), dict(at=7, text="i"), dict(at=13, text="N")],
        )
        self.project = dict(
            schema_version=1,
            fps=60,
            audio=None,
            cover_frame=0,
            shots=[dict(start=0, end=16, kind="solid")],
            cues=[self.cue],
        )

    def test_strict_timing_and_text(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            timeline.save(root / "style.json", self.style)
            timeline.save(root / "project.json", self.project)
            timeline.load_project(root)
            a, b, c = self.cue["beats"]
            for beats in (
                None,
                [],
                {},
                ["WiN"],
                [dict(a, at=4), b, c],
                [a, dict(b, at=3), c],
                [a, dict(b, at=2), c],
                [a, b, dict(c, at=14)],
                [a, dict(b, at=7.0), c],
                [a, dict(b, at=True), c],
                [a, dict(b, text=""), c],
                [a, dict(b, text=2), c],
                [a, dict(b, extra="x"), c],
                [a, b],
                [dict(a, text="W "), b, c],
            ):
                with self.subTest(beats=beats), self.assertRaises(ValueError):
                    self.cue["beats"] = beats
                    (root / "project.json").write_text(json.dumps(self.project), encoding="utf8")
                    timeline.load_project(root)

    def check_masks(self):
        for kind in timeline.LAYOUTS:
            with self.subTest(layout=kind):
                cue = dict(self.cue, layout=kind)
                if kind in ("left", "right", "center"):
                    cue["label"] = "01   /   STILL"
                normal = dict(cue)
                del normal["beats"]
                layer = compose.lettering(SKILL, self.style, cue)
                plain = compose.lettering(SKILL, self.style, normal)
                self.assertEqual(layer[:2], plain[:2])
                self.assertEqual(layer[2].size, plain[2].size)
                self.assertLessEqual(layer[2].width, cue["max_width"])
                background = Image.new("RGB", (1280, 720), self.style["ink"])

                def render(n):
                    image = background.copy()
                    compose.overlay(image, self.style, cue, layer, n)
                    return image

                first, middle, final = render(3), render(7), render(13)
                self.assertIsNone(ImageChops.difference(first, render(6)).getbbox())
                self.assertIsNone(ImageChops.difference(middle, render(12)).getbbox())
                expected = background.copy()
                compose.overlay(expected, dict(self.style, entry_frames=0), normal, plain, 13)
                self.assertIsNone(ImageChops.difference(expected, final).getbbox())
                # Each newly revealed group adds ink without changing any earlier pixels.
                axis = int(kind == "vertical")
                regions = []
                for p, q in ((background, first), (first, middle), (middle, final)):
                    diff = ImageChops.difference(p, q)
                    bbox = diff.getbbox()
                    self.assertIsNotNone(bbox)
                    regions.append(bbox)
                self.assertLessEqual(regions[1][axis + 2], regions[2][axis])

    def test_proportional_glyphs(self):
        self.check_masks()

    def test_cjk(self):
        if not compose.font_path(SKILL, self.style, "空"):
            self.skipTest("No supported local CJK font")
        self.cue["text"] = "空と風"
        for beat, text in zip(self.cue["beats"], self.cue["text"]):
            beat["text"] = text
        self.check_masks()

    def test_absolute_frames_and_partial_render(self):
        full = dict(compose.frames(SKILL, self.project, self.style, 0, 16))
        for n, im in compose.frames(SKILL, self.project, self.style, 6, 15):
            self.assertEqual(full[n].tobytes(), im.tobytes())
        self.assertEqual(full[2].tobytes(), full[14].tobytes())
        self.assertNotEqual(full[2].tobytes(), full[3].tobytes())
