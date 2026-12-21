"""Synthetic narration only. The test suite never opens the user's real profile."""

import json
import os
import sys
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/video-studio/scripts"))
import mandarin
import studio
import website


class VoicePreferenceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "test profile"
        self.config = self.home / "voice.json"
        self.script = self.home / "speak.py"
        self.wav = self.root / "narration.wav"
        for target in (
            patch.dict(os.environ),
            patch("mandarin.Speaker"),
        ):
            self.piper = target.start()
            self.addCleanup(target.stop)
        os.environ.pop("VIDEO_STUDIO_HOME", None)

    def install(self):
        os.environ["VIDEO_STUDIO_HOME"] = str(self.home)
        self.home.mkdir()
        self.config.write_text(
            json.dumps(dict(schema=1, provider="local-reference", voice="demo", command="ignored"))
        )
        self.script.write_text(
            """import argparse, wave
from pathlib import Path
p = argparse.ArgumentParser()
p.add_argument("--text")
p.add_argument("--out")
args = p.parse_args()
Path("received").write_text(args.text, encoding="utf8")
with wave.open(args.out, "wb") as w:
    w.setparams((1, 2, 24000, 2400, "NONE", ""))
    w.writeframes(b"\\x00\\x10\\x00\\xf0" * 1200)
"""
        )

    def test_unconfigured_and_explicit_model(self):
        self.assertIsInstance(mandarin.get_speaker(), mandarin.FishSpeaker)
        self.piper.assert_not_called()
        self.install()
        self.assertIs(mandarin.get_speaker("own.onnx"), self.piper.return_value)
        self.piper.assert_called_with("own.onnx")

    def test_working_adapter_and_literal_text(self):
        self.install()
        os.environ["VIDEO_STUDIO_HOME"] = str(self.home)
        text = "--option 你好 $(false) & 'quoted'"
        speaker = mandarin.get_speaker()
        self.assertAlmostEqual(speaker.speak(text, self.wav), 0.1)
        with wave.open(str(self.wav)) as wav:
            self.assertEqual(wav.getnframes(), 2400)
        self.assertEqual((self.home / "received").read_text(encoding="utf8"), text)
        with self.assertRaises(FileExistsError):
            speaker.speak(text, self.wav)
        self.piper.assert_not_called()

    def test_errors_never_change_voice(self):
        self.install()
        with patch.dict(os.environ, VIDEO_STUDIO_HOME="relative"):
            with self.assertRaises(ValueError):
                mandarin.get_speaker()
        for code in ("raise SystemExit(9)", "pass"):
            self.script.write_text(code)
            with self.assertRaises(ValueError):
                mandarin.get_speaker().speak("Test", self.wav)
            self.assertFalse(self.wav.exists())
        for text in ("{", "[]", "{}", '{"schema":true,"voice":"a","provider":"local-reference"}'):
            self.config.write_text(text)
            with self.assertRaises(ValueError):
                mandarin.get_speaker()
        self.config.unlink()
        with self.assertRaises(ValueError):
            mandarin.get_speaker()
        self.piper.assert_not_called()

    def test_narrated_standard_and_story_intros(self):
        self.install()
        for style, count in [("standard", 4), ("story", 7)]:
            out = self.root / style
            args = ["studio.py", "init", str(out), "--intro", "industry", "--narrate"]
            with (
                patch.object(sys, "argv", args + ["--presentation", style]),
                patch("narration.voice_samples", return_value=np.full(144000, 0.2)) as synth,
            ):
                studio.main()
            self.assertIsInstance(synth.call_args.args[0], mandarin.LocalSpeaker)
            self.assertGreaterEqual(synth.call_count, count)
            project = json.loads((out / "project.json").read_text(encoding="utf8"))
            self.assertEqual(len(project["shots"]), count)
            with wave.open(str(out / project["audio"])) as stream:
                self.assertEqual(stream.getnframes(), project["shots"][-1]["end"] * 800)
        self.piper.assert_not_called()

    def test_website_uses_same_factory(self):
        self.install()
        args = ["website.py", "--from-capture", "mock", "--out", str(self.root / "site")]
        with (
            patch.object(sys, "argv", args),
            patch("website.collect"),
            patch("website.compose", return_value=({}, {})) as compose,
            patch("studio.inspect_project"),
            patch("studio.render"),
        ):
            website.main()
        self.assertIsInstance(compose.call_args.args[1], mandarin.LocalSpeaker)
        self.piper.assert_not_called()
