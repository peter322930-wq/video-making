"""Exercise the narration bootstrap without downloading or loading packages."""

import os
import subprocess as sp
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/video-studio/scripts"))
import fish_runtime as runtime


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cache = self.root / "private cache"
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(runtime._OVERRIDE, None)
        run = patch("fish_runtime.sp.run", autospec=True)
        self.run = run.start()
        self.addCleanup(run.stop)
        self.run.return_value = sp.CompletedProcess([], 0, stderr=b"")

    def test_no_download_offline(self):
        with self.assertRaisesRegex(ValueError, "online"):
            runtime.ensure_python(self.cache, offline=True)
        self.run.assert_not_called()
        self.assertFalse(self.cache.exists())

    def test_explicit_path_keeps_venv_and_is_never_modified(self):
        path = self.root / "own runtime" / "python"
        path.parent.mkdir()
        path.touch()
        os.environ[runtime._OVERRIDE] = str(path)
        self.assertEqual(runtime.ensure_python(self.cache, offline=True), path)
        self.run.assert_called_once()
        self.assertEqual(self.run.call_args.args[0][:3], [str(path), "-I", "-c"])
        self.assertEqual(self.run.call_args.kwargs["env"]["HF_HUB_OFFLINE"], "1")
        self.run.return_value = sp.CompletedProcess([], 1, stderr=b"Missing torch\n")
        with self.assertRaisesRegex(ValueError, "Missing torch"):
            runtime.ensure_python(self.cache)
        self.assertFalse(self.cache.exists())
        self.assertEqual(self.run.call_count, 2)

    def test_invalid_override_does_not_select_a_different_runtime(self):
        for path in ("", "relative/python", str(self.root), str(self.root / "missing")):
            with self.subTest(path=path), patch.dict(os.environ, VIDEO_STUDIO_TTS_PYTHON=path):
                with self.assertRaisesRegex(ValueError, runtime._OVERRIDE):
                    runtime.ensure_python(self.cache)
        self.run.assert_not_called()

    def test_create_and_reuse_cpu_runtime(self):
        with patch.object(runtime, "_creator", return_value=["base-python"]):
            python = runtime.ensure_python(self.cache)
        self.assertTrue(python.is_relative_to(self.cache))
        commands = [c.args[0] for c in self.run.call_args_list]
        self.assertEqual(commands[0][:4], ["base-python", "-I", "-m", "venv"])
        self.assertEqual(commands[1][-2:], ["torch==2.8.0", "torchaudio==2.8.0"])
        if sys.platform in ("linux", "win32"):
            self.assertIn(runtime._CPU_INDEX, commands[1])
        self.assertIn("--no-deps", commands[3])
        self.assertIn("qwen-tts==0.1.1", commands[3])
        self.assertEqual(commands[2][-2:], ["-r", str(runtime._REQUIREMENTS)])
        for args in commands[1:]:
            self.assertEqual(args[0], str(python))
        for args in commands[1:4]:
            self.assertIn("--require-virtualenv", args)
        self.assertEqual(commands[-1][-2], "-c")
        python.parent.mkdir(parents=True)
        python.touch()
        self.run.reset_mock()
        self.assertEqual(runtime.ensure_python(self.cache, offline=True), python)
        self.run.assert_called_once()

    def test_find_supported_interpreter(self):
        probe = patch.object(runtime, "_probe", side_effect=["unsupported", ""])
        with probe as check, patch.object(runtime.shutil, "which", return_value="python3.12"):
            self.assertEqual(runtime._creator(), ["python3.12"])
        self.assertEqual(check.call_args_list[0].args[0], [sys.executable])
        self.assertEqual(check.call_args_list[-1].args[0], ["python3.12"])

    def test_install_failure_stops_before_inference(self):
        self.run.side_effect = sp.CalledProcessError(1, "venv")
        with patch.object(runtime, "_creator", return_value=["base-python"]):
            with self.assertRaisesRegex(ValueError, runtime._OVERRIDE):
                runtime.ensure_python(self.cache)
        self.run.assert_called_once()

    def test_incomplete_runtime_not_accepted_offline(self):
        with (
            patch.object(runtime, "_install") as install,
            patch.object(runtime, "_probe") as probe,
        ):
            probe.return_value = "Missing torch"
            with self.assertRaisesRegex(ValueError, "Missing torch"):
                runtime.ensure_python(self.cache)
            path = install.call_args.args[1]
            path.parent.mkdir(parents=True)
            path.touch()
            with self.assertRaisesRegex(ValueError, "online"):
                runtime.ensure_python(self.cache, offline=True)
            self.assertEqual(probe.call_args_list, [call([path], runtime._CHECK)] * 2)
            install.assert_called_once()
