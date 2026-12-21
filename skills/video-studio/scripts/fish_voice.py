"""Bundled 大肥魚 reference voice. No network, imports of ML packages or installs on selection."""

import hashlib
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile
import wave
from array import array
from pathlib import Path

from fish_model import cache_lock, ensure_model
from fish_runtime import ensure_python
from voice_style import conversational, spoken_text

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "voice"
WORKER = Path(__file__).with_name("fish_worker.py").resolve()
NAMES = {"主參考音": "main", "平靜": "calm", "得意": "proud", "慌張": "panic", "沮喪": "sad"}


# Bind reference audio to exact transcripts, independent of line endings.
REFERENCE_DIGEST = "61d4f429fccff737f0f8451366e396c23bfcb6fd4b6551cebbfe843d630bc594"


def check_assets():
    refs = json.loads((ASSETS / "references.json").read_text(encoding="utf8"))
    if not isinstance(refs, dict) or refs.keys() != NAMES.keys():
        raise ValueError("Missing or unexpected reference voices")
    for mood, stem in NAMES.items():
        row = refs[mood]
        name = stem + ".wav"
        if (
            not isinstance(row, dict)
            or row.get("file") != name
            or not isinstance(row.get("text"), str)
            or not row["text"].strip()
        ):
            raise ValueError(f"Missing reference transcript: {mood}")
        path = ASSETS / name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != row.get("sha256"):
            raise ValueError(f"Broken voice asset: {name}. Reinstall the complete skill.")
        with wave.open(str(path), "rb") as wav:
            if wav.getparams()[:3] != (1, 2, 24000) or wav.getnframes() < 48000:
                raise ValueError(f"Unexpected reference format: {name}")
    if hashlib.sha256(json.dumps(refs, sort_keys=True).encode()).hexdigest() != REFERENCE_DIGEST:
        raise ValueError("Reference transcript mismatch. Reinstall the complete skill.")
    return refs


def cache_dir():
    root = Path(os.getenv("VIDEO_STUDIO_CACHE", "~/.cache/video-studio")).expanduser()
    if not root.is_absolute():
        raise ValueError("Set VIDEO_STUDIO_CACHE to a trusted absolute path")
    return root / "dafeiyu"


def publish_wav(staged, dest):
    if not staged.is_file() or staged.is_symlink():
        raise ValueError("No voice recording returned")
    try:
        with wave.open(str(staged), "rb") as wav:
            n, rate = wav.getnframes(), wav.getframerate()
            if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or not 0 < n <= rate * 60:
                raise ValueError("Expected a mono PCM16 voice of at most 60 seconds")
            pcm = array("h", wav.readframes(n))
            if sys.byteorder == "big":
                pcm.byteswap()
            if len(pcm) != n or max(map(abs, pcm)) < 33:
                raise ValueError("Truncated or silent narration")
    except (wave.Error, EOFError) as exc:
        raise ValueError("Invalid voice WAV") from exc
    with staged.open("rb") as source, dest.open("xb") as output:
        shutil.copyfileobj(source, output)
    return n / rate


def prepare(offline=False):
    if not shutil.which("ffmpeg"):
        raise ValueError("Install FFmpeg before preparing the narrator.")
    root = cache_dir()
    root.mkdir(mode=0o700, exist_ok=True, parents=True)
    offline = offline or os.getenv("HF_HUB_OFFLINE", "").lower() in ("1", "true", "on", "yes")
    with cache_lock(root):
        python = ensure_python(root, offline=offline)
        model = ensure_model(root, offline=offline)
    return python, model


class FishSpeaker:
    """One local worker per production. A failed request never changes the voice."""

    def __init__(self, emotion=None, seed=7853, offline=False):
        name = emotion or os.environ.get("DAFEIYU_EMOTION", "主參考音")
        self.mood = next((k for k, v in NAMES.items() if name in (k, v)), None)
        if not self.mood:
            raise ValueError(f"Unknown emotion. Choose from {', '.join(NAMES)}")
        if not 0 <= seed <= 2**32 - 1:
            raise ValueError("Seed must be an unsigned 32-bit integer")
        self.reference = check_assets()[self.mood]
        self.seed = seed
        self.offline = offline
        self.worker = None

    def _start(self):
        python, model = prepare(self.offline)
        row = self.reference
        env = dict(
            os.environ,
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            TOKENIZERS_PARALLELISM="false",
            HF_HOME=str(cache_dir() / "hf"),
            NUMBA_CACHE_DIR=str(cache_dir() / "numba"),
            OPENBLAS_NUM_THREADS="1",
            OMP_NUM_THREADS="4",
            MKL_NUM_THREADS="4",
        )
        # Reference and transcript come from the skill. The model is loaded offline.
        self.worker = sp.Popen(
            [
                str(python),
                "-I",
                "-X",
                "utf8",
                "-u",
                str(WORKER),
                str(model),
                str(ASSETS / row["file"]),
                row["text"],
            ],
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            text=True,
            encoding="utf-8",
            env=env,
        )

    def close(self):
        proc, self.worker = self.worker, None
        if proc is None:
            return
        try:
            proc.stdin.close()
            proc.wait(timeout=15)
        except (BrokenPipeError, sp.TimeoutExpired):
            proc.kill()
            proc.wait()
        finally:
            proc.stdout.close()

    def speak(self, text, path):
        path = Path(path).absolute()
        if path.exists() or path.is_symlink():
            raise FileExistsError(path)
        if not isinstance(text, str) or not any(c.isalnum() for c in text) or len(text) > 190:
            raise ValueError("Provide one spoken line (1–190 characters).")
        words = spoken_text(text)
        path.parent.mkdir(parents=True, exist_ok=True)
        if self.worker is None:
            self._start()
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            staged = Path(tmp) / "line.wav"
            job = {
                "out": str(staged),
                "text": words,
                "speed": 0.93,
                "seed": self.seed,
                "conversational": conversational(),
            }
            try:
                self.worker.stdin.write(json.dumps(job) + "\n")
                self.worker.stdin.flush()
                reply = self.worker.stdout.readline()
                if not reply:
                    raise ValueError(
                        "Qwen3-TTS stopped unexpectedly. Check runtime and available RAM."
                    )
                result = json.loads(reply)
                if result.get("ok") is not True:
                    raise ValueError("Qwen3-TTS: " + result.get("error", "synthesis failed"))
                return publish_wav(staged, path)
            except BaseException:
                self.close()
                raise
