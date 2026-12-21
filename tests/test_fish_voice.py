"""Offline smoke and failure paths. Never execute project files or download real models."""

import json
import os
import shutil
import sys
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/video-studio/scripts"))
import fish_voice as fish
import fish_worker
import mandarin

# This local fixture checks framing and worker lifetime without any inference runtime.
STUB = """
import json,sys,wave
from pathlib import Path
seen = 0
for line in sys.stdin:
    j = json.loads(line)
    seen += 1
    Path(sys.argv[1], str(seen)+'.txt').write_text(j['text'],encoding='utf8')
    if j['text']=='stop':
        break
    if j['text']=='fail':
        print(json.dumps({'error':'bad model'}),flush=True)
        continue
    with wave.open(j['out'],'wb') as w:
        w.setparams((1,2,48000,4800,'NONE',''))
        w.writeframes((b'\\x00\\x00' if j['text']=='silent' else b'\\x10\\x01')*4800)
    print('{"ok":true}',flush=True)
"""


class BundledVoice(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stub = self.root / "voice worker.py"
        self.stub.write_text(STUB, encoding="utf8")
        for context in [
            patch.dict(os.environ),
            patch.object(fish, "WORKER", self.stub),
            patch.object(fish, "prepare", return_value=(sys.executable, self.root)),
        ]:
            self.prepare = context.start()
            self.addCleanup(context.stop)
        for key in ["VIDEO_STUDIO_STYLE", "VIDEO_STUDIO_HOME", "DAFEIYU_EMOTION"]:
            os.environ.pop(key, None)

    def test_reference_assets_and_speaker_selection(self):
        self.assertEqual(len(fish.check_assets()), 5)
        self.assertEqual(mandarin.get_speaker().mood, "主參考音")
        for mood, name in fish.NAMES.items():
            with patch.dict(os.environ, DAFEIYU_EMOTION=name):
                self.assertEqual(mandarin.get_speaker().mood, mood)
        with self.assertRaises(ValueError):
            fish.FishSpeaker("../../invalid")
        self.prepare.assert_not_called()

    def test_swapped_transcripts_stop_before_install(self):
        assets = self.root / "copy"
        shutil.copytree(fish.ASSETS, assets)
        manifest = assets / "references.json"
        refs = json.loads(manifest.read_text(encoding="utf8"))
        refs["平靜"]["text"] = refs["主參考音"]["text"]
        manifest.write_text(json.dumps(refs), encoding="utf8")
        with patch.object(fish, "ASSETS", assets), self.assertRaisesRegex(ValueError, "transcript"):
            mandarin.get_speaker()
        self.prepare.assert_not_called()

    def test_damage_stops_before_install(self):
        assets = self.root / "copy"
        shutil.copytree(fish.ASSETS, assets)
        (assets / "main.wav").write_bytes(b"not the voice")
        with (
            patch.object(fish, "ASSETS", assets),
            self.assertRaisesRegex(ValueError, "Broken voice"),
        ):
            mandarin.get_speaker()
        self.prepare.assert_not_called()

    def test_calls_reuse_a_single_worker_and_do_not_modify_subtitles(self):
        voice = mandarin.get_speaker(offline=True)
        self.addCleanup(voice.close)
        text = "欸你知道嗎"
        for n in (1, 2):
            output = self.root / f"{n}.wav"
            with patch.dict(os.environ, VIDEO_STUDIO_STYLE="c" if n == 1 else "literal"):
                self.assertAlmostEqual(voice.speak(text, output), 0.1)
            with wave.open(str(output), "rb") as wav:
                self.assertEqual(wav.getframerate(), 48000)
        self.prepare.assert_called_once_with(True)
        self.assertEqual((self.root / "1.txt").read_text(encoding="utf8"), "欸，你知道嗎？")
        self.assertEqual((self.root / "2.txt").read_text(encoding="utf8"), text)
        with self.assertRaises(FileExistsError):
            voice.speak(text, output)
        voice.close()
        self.assertIsNone(voice.worker)

    def test_no_fallback_on_error(self):
        with patch.object(mandarin, "Speaker", side_effect=AssertionError("No fallback")):
            for word in ["stop", "fail", "silent"]:
                out = self.root / "unsuccessful.wav"
                voice = mandarin.get_speaker()
                with self.assertRaises(ValueError):
                    voice.speak(word, out)
                self.assertFalse(out.exists())
                self.assertIsNone(voice.worker)

    def test_pause_reduction_keeps_short_breaks_and_speech(self):
        x = np.ones(1300, dtype="f")
        x[90:300] = 0
        x[400:1100] = 0
        y = fish_worker.conversational_pauses(x, 1000)
        self.assertEqual(len(y), 920)
        np.testing.assert_equal(x[:400], y[:400])
        self.assertEqual(x.sum(), y.sum())

    def test_cli_isolated_offline(self):
        with (
            patch.object(sys, "argv", ["mandarin.py", "--prepare", "--offline"]),
            patch.object(mandarin, "prepare", return_value=(sys.executable, self.root)) as ready,
        ):
            mandarin.main()
            ready.assert_called_once_with(offline=True)
