"""Offline comparison of a captured walkthrough and its optional dialogue scenes."""

import shutil
import sys
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/video-studio/scripts"))
import compose
import timeline
import website


def speak(text, path):
    # Two short tones with a conspicuous pause, ending between frame boundaries.
    pitch = 0.06 + (sum(map(ord, text)) % 20) / 500
    signal = np.sin(np.arange(72 * 800 + 400) * pitch) * 10000
    signal[24 * 800 : 48 * 800] = 0
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        out.writeframes(signal.astype("<i2").tobytes())


class StorySite(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.voice = Mock()
        self.voice.speak.side_effect = speak

    def fixture(self, count=3):
        root = self.root / "source"
        (root / "screens").mkdir(parents=True)
        scenes, rows = [], []
        for i, kind in enumerate(("start", "link", "page")[:count], 1):
            name = f"{i:02}.png"
            Image.new("RGB", (1280, 600), (240, 250, i * 70)).save(root / "screens" / name)
            scenes.append(dict(kind=kind, file=name, box=[90, 155, 260, 72] if i == 2 else None))
            rows.append(dict(text=f"Screen {i}", spoken=f"Read {i}"))
        timeline.save(root / "capture.json", scenes)
        timeline.save(root / "script.json", rows)
        return root

    def mix(self, root, project):
        with wave.open(str(root / project["audio"])) as f:
            self.assertEqual((f.getnchannels(), f.getframerate(), f.getsampwidth()), (1, 48000, 2))
            data = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")
        self.assertEqual(data.size, project["shots"][-1]["end"] * 800)
        return data.reshape(-1, 800)

    def test_story_shifts_original_screens_cues_pointer_and_audio_together(self):
        root = self.fixture()
        original = {f: f.read_bytes() for f in root.rglob("*") if f.is_file()}
        plain = shutil.copytree(root, self.root / "plain")
        base, style = website.compose(plain, self.voice, music=False)
        self.assertEqual([s["kind"] for s in base["shots"]], ["still"] * 3)
        self.assertFalse((plain / "dialogue.json").exists())
        self.voice.reset_mock()
        story, look = website.compose(root, self.voice, music=False, presentation="story")
        self.assertTrue(all(f.read_bytes() == data for f, data in original.items()))
        self.assertEqual(len(story["shots"]), 6)
        first, _, last = story["shots"][2:-1]
        offset = first["start"]

        def shifted(item):
            return dict(item, start=item["start"] + offset, end=item["end"] + offset)

        for old, new in zip(base["shots"], story["shots"][2:-1]):
            expected = shifted(old)
            if "highlights" in old:
                expected["highlights"] = [shifted(mark) for mark in old["highlights"]]
            self.assertEqual(expected, new)
        cues = [c for c in story["cues"] if offset <= c["start"] < last["end"]]
        self.assertEqual(cues, [dict(shifted(c), layout="subtitle") for c in base["cues"]])
        # The pointer and site pixels must match above the restyled subtitles.
        n = base["shots"][1]["highlights"][0]["start"] + 19
        expected = next(compose.frames(plain, base, style, n, n + 1))[1]
        actual = next(compose.frames(root, story, look, n + offset, n + offset + 1))[1]
        self.assertEqual(actual.crop((0, 0, 1280, 600)), expected.crop((0, 0, 1280, 600)))
        np.testing.assert_array_equal(
            self.mix(root, story)[offset : last["end"]], self.mix(plain, base)
        )
        spoken = [call.args[0] for call in self.voice.speak.call_args_list]
        self.assertCountEqual(
            spoken, [cue["text"].replace("Screen ", "Read ") for cue in story["cues"]]
        )

    def test_single_screen_keeps_three_voiced_dialogue_shots_and_no_extra_steps(self):
        root = self.fixture(1)
        story, _ = website.compose(root, self.voice, music=False, presentation="story")
        shots = story["shots"]
        self.assertEqual([s["kind"] for s in shots], ["solid", "solid", "still", "solid"])
        self.assertEqual(shots[2]["event"], "start")
        self.assertFalse(shots[2].get("highlights"))
        mix = self.mix(root, story)
        lines = timeline.read(root / "dialogue.json")
        for shot, role in zip((shots[0], shots[1], shots[3]), ("kai", "lin", "kai")):
            start, end = shot["start"], shot["end"]
            cues = [c for c in story["cues"] if start <= c["start"] < end]
            self.assertIn(len(cues), (1, 2))
            self.assertEqual([c["text"] for c in cues], lines[shot["event"]])
            self.assertLessEqual(cues[-1]["end"], end)
            actor = shot["dialogue"]
            self.assertEqual(actor["actor"], role)
            self.assertTrue(actor["pose"] and actor["side"])
            mouth = actor["mouth"]
            self.assertEqual(len(mouth), end - start)
            self.assertRegex(mouth, r"^[0-9]+$")
            voiced = np.zeros(end - start, dtype=bool)
            for cue in cues:
                at = cue["start"] - start
                voiced[at : at + 24] = voiced[at + 48 : at + 73] = True
            np.testing.assert_array_equal(mix[start:end].any(axis=1), voiced)
            np.testing.assert_array_equal([v != "0" for v in mouth], voiced)

    def test_capture_only_offline_story_drafts_dialogue_without_voice(self):
        root, dest = self.fixture(1), self.root / "review"
        argv = [
            "website.py",
            "--capture-only",
            "--from-capture",
            str(root),
            "--presentation",
            "story",
            "--out",
            str(dest),
        ]
        with (
            patch.object(sys, "argv", argv),
            patch("website.capture") as browser,
            patch("mandarin.Speaker") as speaker,
        ):
            website.main()
        browser.assert_not_called()
        speaker.assert_not_called()
        self.assertTrue(timeline.read(dest / "dialogue.json"))
        self.assertFalse((dest / "media").exists())
        self.assertFalse((dest / "project.json").exists())
        self.assertFalse((root / "dialogue.json").exists())
