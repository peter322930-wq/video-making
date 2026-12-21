"""Exercise URL boundaries, shot timing and offline reuse without a live site or voice."""

import sys
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

SKILL = Path(__file__).resolve().parents[1] / "skills/video-studio"
sys.path.insert(0, str(SKILL / "scripts"))
import compose
import site_capture as capture
import timeline
import website


class TestReadOnly(unittest.TestCase):
    def test_public_names_and_local_opt_in(self):
        with patch(
            "site_capture.socket.getaddrinfo", return_value=[(0, 0, 0, "", ("127.0.0.1", 80))]
        ):
            self.assertFalse(capture.allowed("https://private.invalid/"))
        local = capture.origin("http://127.0.0.1:4567/")
        self.assertTrue(capture.allowed("http://127.0.0.1:4567/info", local))
        self.assertFalse(capture.allowed("http://127.0.0.1:8080/", local))
        with patch("site_capture.public_host", return_value=True):
            for link in (
                "file:///local",
                "javascript:void(0)",
                "https://user@demo.invalid/",
                "https://demo.invalid/login",
                "https://demo.invalid/?token=test",
                "https://demo.invalid/one%40email.invalid",
                "https://demo.invalid:4567/",
            ):
                self.assertFalse(capture.allowed(link))
            self.assertTrue(capture.allowed("https://demo.invalid/help"))
        self.assertEqual(
            capture.clean_url("https://demo.invalid/item/12345678?q=one#id"),
            "https://demo.invalid/item/…",
        )

    def test_redirects_and_selection(self):
        root = "https://demo.invalid/"
        alias = "https://www.demo.invalid/"
        self.assertTrue(capture.redirect_ok("http://demo.invalid/", alias, None))
        self.assertFalse(capture.redirect_ok(root, "http://demo.invalid/", None))
        self.assertFalse(capture.redirect_ok(root, alias, capture.origin(root)))
        self.assertFalse(capture.redirect_ok(root, "https://other.invalid/", None))

        def link(dest, label):
            return dict(href=dest, label=label, main=True, nav=False, detail=False)

        items = [
            link(alias, "介紹"),
            link(root + "old", "查看內容"),
            link(root + "checkout", "了解"),
            link(root + "en", "English"),
            link(root + "pay", "付款"),
            link(root + "ok?a=1", "指南"),
        ]
        with patch("site_capture.public_host", return_value=True):
            self.assertIsNone(capture.choose(items, root, {root + "old"}, None))
            good = link(root + "guide", "探索路線")
            self.assertEqual(capture.choose(items + [good], root, {root + "old"}, None), good)

    def test_never_follow_unsafe_redirect_or_submit(self):
        url = "https://demo.invalid/"
        guard = capture.Reader(url, None)
        guard.error = RuntimeError
        guard.permit = True
        guard.frame = object()
        route = Mock()
        route.request = SimpleNamespace(
            resource_type="document", method="POST", frame=guard.frame, url=url
        )
        guard.route(route)
        route.fetch.assert_not_called()
        route.request.method = "GET"
        route.fetch.return_value.status = 302
        route.fetch.return_value.headers = {"location": "https://other.invalid/next"}
        with patch("site_capture.public_host", return_value=True):
            guard.route(route)
        route.fetch.assert_called_once_with(url=url, max_redirects=0, timeout=11000)
        route.fulfill.assert_not_called()
        self.assertEqual(route.abort.call_count, 2)
        route.fetch.return_value.dispose.assert_called_once()


class Tone:
    def speak(self, text, path):
        x = np.sin(np.arange(48000 * (3 if text == "long" else 1)) * 0.08)
        with wave.open(str(path), "wb") as w:
            w.setparams((1, 2, 48000, len(x), "NONE", "not compressed"))
            w.writeframes((x * 10000).astype("<i2").tobytes())


class TestWebsite(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "screens").mkdir()
        scenes = []
        for i, kind in enumerate(["start", "link", "page"], 1):
            name = f"{i:02}.png"
            Image.new("RGB", (1280, 600), "#fafafa").save(self.root / "screens" / name)
            scenes.append(dict(kind=kind, file=name, box=[80, 100, 250, 75] if i == 2 else None))
        timeline.save(self.root / "capture.json", scenes)
        timeline.save(
            self.root / "script.json",
            [{"text": "Intro"}, {"text": "Details", "spoken": "long"}, {"text": "End"}],
        )

    def test_reuse_audio_length_pointer_and_srt(self):
        out = self.root / "new"
        out.mkdir()
        with patch("website.capture", side_effect=AssertionError("No browser")):
            website.collect(out, SimpleNamespace(from_capture=self.root))
        p, s = website.compose(out, Tone(), music=False)
        self.assertEqual([q["end"] - q["start"] for q in p["shots"]], [120, 207, 120])
        with wave.open(str(out / "media/mix.wav")) as w:
            self.assertEqual(w.getnframes(), 447 * 800)
        self.assertTrue(p["shots"][1]["highlights"][0]["pointer"])
        block = list(compose.frames(out, p, s, 308, 312))
        single = next(compose.frames(out, p, s, 311, 312))
        self.assertEqual(block[-1][1].tobytes(), single[1].tobytes())
        website.studio.write_timing(p, out, 0, 447)
        subtitles = (out / "captions.srt").read_text()
        self.assertIn("Details", subtitles)
        self.assertNotIn("long", subtitles)

    def test_reject_extra_script_lines_and_bad_pointer(self):
        with patch("website.read", side_effect=[[{}], []]):
            with self.assertRaises(ValueError):
                website.compose(self.root, Tone())
        with self.assertRaisesRegex(ValueError, "highlight"):
            timeline.validate_highlights(
                dict(
                    start=0,
                    end=100,
                    highlights=[dict(start=0, end=5, box=[10, 20, 50, 16], pointer="no")],
                ),
                "fixture",
            )
