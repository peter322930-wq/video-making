"""Offline voice tests. No Piper installation, microphone, network or real model."""

import hashlib
import io
import json
import os
import sys
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/video-studio/scripts"))
import mandarin


class MandarinTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "voice.onnx"
        self.path.write_bytes(b"fake")
        self.config = Path(str(self.path) + ".json")
        self.config.write_text(json.dumps({"espeak": {"voice": "cmn"}}))
        self.voice = Mock(config=SimpleNamespace(sample_rate=16000))
        self.converter = Mock()
        self.converter.convert.side_effect = lambda s: s.replace("網站", "网站")
        modules = {
            "onnxruntime": Mock(),
            "piper": SimpleNamespace(
                PiperVoice=Mock(load=Mock(return_value=self.voice)), SynthesisConfig=Mock()
            ),
            "opencc": SimpleNamespace(OpenCC=Mock(return_value=self.converter)),
        }
        stubs = patch.dict(sys.modules, modules)
        stubs.start()
        self.addCleanup(stubs.stop)
        env = patch.dict(os.environ, VIDEO_STUDIO_VOICE_DIR=str(self.root / "cache"))
        env.start()
        self.addCleanup(env.stop)
        network = patch(
            "mandarin.urllib.request.urlopen", side_effect=AssertionError("No network")
        )
        self.url = network.start()
        self.addCleanup(network.stop)

    def test_verified_download_is_reused(self):
        data = b"fixture"
        files = {mandarin.VOICE: (len(data), hashlib.sha256(data).hexdigest())}
        fake = io.BytesIO(data)
        fake.geturl = lambda: "https://example.invalid/model"
        self.url.side_effect = [fake]
        with patch.dict(mandarin.FILES, files, clear=True):
            path = mandarin.download()
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(path, mandarin.download())
            path.write_bytes(b"damaged")
            with self.assertRaises(ValueError):
                mandarin.download()
        self.url.assert_called_once()

    def test_bad_download_not_installed(self):
        fake = io.BytesIO(b"corrupt")
        fake.geturl = lambda: "https://example.invalid/model"
        self.url.side_effect = [fake]
        with self.assertRaises(ValueError):
            mandarin.download()
        self.assertEqual(list((self.root / "cache").iterdir()), [])

    def test_local_traditional_mandarin(self):
        signal = np.sin(np.arange(3200) * 0.2)
        self.voice.synthesize.return_value = [SimpleNamespace(audio_float_array=signal)]
        voice = mandarin.Speaker(self.path)
        output = self.root / "local" / "out.wav"
        duration = voice.speak("打開網站，輸入關鍵字。", output)
        self.converter.convert.assert_called_once_with("打開網站，輸入關鍵字。")
        self.assertIn("网站", self.voice.synthesize.call_args_list[0].args[0])
        self.assertEqual(self.voice.synthesize.call_count, 2)
        with wave.open(str(output)) as wav:
            self.assertEqual(
                (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()), (16000, 1, 2)
            )
            self.assertAlmostEqual(wav.getnframes() / wav.getframerate(), duration)
            samples = np.frombuffer(wav.readframes(wav.getnframes()), "<i2")
        self.assertGreater(np.max(np.abs(samples)), 1000)
        self.assertTrue(np.all(samples[3200:5440] == 0))
        with self.assertRaises(FileExistsError):
            voice.speak("不要覆蓋", output)
        self.url.assert_not_called()

    def test_reject_broken_local_configuration(self):
        self.config.write_text(json.dumps({"phoneme_type": "pinyin"}))
        with self.assertRaises(ValueError):
            mandarin.Speaker(self.path)
        self.config.unlink()
        with self.assertRaises(ValueError):
            mandarin.Speaker(self.path)
        self.url.assert_not_called()

    def test_reject_silence_or_no_words(self):
        voice = mandarin.Speaker(self.path)
        output = self.root / "failed.wav"
        for text, samples in [
            ("   ", []),
            ("？！", []),
            ("測試", np.zeros(100)),
            ("測試", [0.5, np.nan]),
        ]:
            self.voice.synthesize.return_value = [SimpleNamespace(audio_float_array=samples)]
            with self.assertRaises(ValueError):
                voice.speak(text, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
