"""No network or weights required. Exercise the installer with short byte strings."""

import hashlib
import io
import os
import sys
import unittest
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/video-studio/scripts"))
import fish_model as fish


class FishModelTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)
        self.root = self.cache / "models" / fish.MODEL
        self.payload = b"synthetic, not model weights"
        self.name = "speech_tokenizer/config.json"
        self.dest = self.root / self.name
        self.part = self.dest.with_name("config.json.part")
        self.info = {
            "size": len(self.payload),
            "sha256": hashlib.sha256(self.payload).hexdigest(),
        }
        for context in (
            patch.dict(os.environ),
            patch.object(fish, "_files", return_value={self.name: self.info}),
            patch.object(fish, "CHUNK", 6),
        ):
            context.start()
            self.addCleanup(context.stop)
        os.environ.pop("HF_HUB_OFFLINE", None)
        os.environ.pop("DAFEIYU_MODEL", None)

    def test_resume_and_revalidate_without_network(self):
        self.part.parent.mkdir(parents=True)
        self.part.write_bytes(self.payload[:7])

        def fake_range(name, a, b, total):
            self.assertEqual(name, self.name)
            self.assertEqual(total, len(self.payload))
            self.assertGreaterEqual(a, 7)
            self.assertLessEqual(b - a, 6)
            return self.payload[a:b]

        with patch.object(fish, "_fetch", side_effect=fake_range):
            self.assertEqual(fish.ensure_model(self.cache), self.root)
        self.assertEqual(self.dest.read_bytes(), self.payload)
        self.assertFalse(self.part.exists())
        with patch.object(fish, "_fetch") as network:
            self.assertEqual(fish.ensure_model(self.cache, offline=True), self.root)
            self.dest.write_bytes(b"!" + self.payload[1:])
            with patch.dict(os.environ, HF_HUB_OFFLINE="1"):
                with self.assertRaisesRegex(ValueError, "invalid"):
                    fish.ensure_model(self.cache)
            network.assert_not_called()

    def test_failure_never_publishes_unverified_weights(self):
        self.dest.parent.mkdir(parents=True)
        self.dest.write_bytes(b"old file")
        with patch.object(fish, "_fetch", side_effect=lambda n, a, b, t: b"?" * (b - a)):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                fish.ensure_model(self.cache)
        self.assertFalse(self.part.exists())
        self.assertEqual(self.dest.read_bytes(), b"old file")

    def test_early_stop_resumes_on_retry(self):
        def interrupted(name, a, b, total):
            if a >= 12:
                raise OSError("Disconnected")
            return self.payload[a:b]

        with patch.object(fish, "_fetch", side_effect=interrupted):
            with self.assertRaises(OSError):
                fish.ensure_model(self.cache)
        self.assertFalse(self.dest.exists())
        self.assertEqual(self.part.read_bytes(), self.payload[:12])
        with patch.object(fish, "_fetch", side_effect=lambda n, a, b, t: self.payload[a:b]):
            fish.ensure_model(self.cache)
        self.assertEqual(self.payload, self.dest.read_bytes())

    def test_explicit_model_is_read_only_and_offline_never_downloads(self):
        with patch.object(fish, "_fetch") as network:
            with self.assertRaisesRegex(ValueError, "offline"):
                fish.ensure_model(self.cache, offline=True)
            with patch.dict(os.environ, DAFEIYU_MODEL="relative"):
                with self.assertRaisesRegex(ValueError, "absolute"):
                    fish.ensure_model(self.cache)
            with patch.dict(os.environ, DAFEIYU_MODEL=str(self.root)):
                with self.assertRaisesRegex(ValueError, "read-only"):
                    fish.ensure_model(self.cache)
                self.assertFalse(self.root.exists())
                self.dest.parent.mkdir(parents=True)
                self.dest.write_bytes(self.payload)
                self.assertEqual(fish.ensure_model(self.cache), self.root)
                self.assertFalse((self.root / ".weights.lock").exists())
            network.assert_not_called()

    def test_http_range_and_redirect_validation(self):
        with patch("urllib.request.build_opener") as opener:
            response = io.BytesIO(b"xyz")
            response.status = 206
            response.headers = {"Content-Range": "bytes 3-5/12"}
            request = opener.return_value.open
            request.return_value = response
            self.assertEqual(fish._fetch(self.name, 3, 6, 12), b"xyz")
            sent = request.call_args.args[0]
            self.assertEqual(sent.full_url, fish.BASE + self.name)
            self.assertEqual(sent.get_header("Range"), "bytes=3-5")
            response = io.BytesIO(b"xyz")
            response.status = 206
            response.headers = {"Content-Range": "bytes 0-2/12"}
            request.return_value = response
            with self.assertRaisesRegex(ValueError, "Invalid byte range"):
                fish._fetch(self.name, 3, 6, 12)
        redirect = fish._HubRedirect()
        req = urllib.request.Request(fish.BASE + self.name)
        for url in ("https://evil.example/x", "http://huggingface.co/x", "file:///tmp/x"):
            with self.assertRaisesRegex(ValueError, "redirect"):
                redirect.redirect_request(req, None, 302, "", {}, url)
        cdn = "https://us.aws.cdn.hf.co/public"
        allowed = redirect.redirect_request(req, None, 302, "", {}, cdn)
        self.assertEqual(allowed.full_url, cdn)


class FishManifestTests(unittest.TestCase):
    def test_pinned_bundle(self):
        files = fish._files()
        self.assertEqual(len(files), 11)
        self.assertEqual(sum(row["size"] for row in files.values()), 4_544_170_364)
