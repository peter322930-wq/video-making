"""Local Mandarin narration. Default: 大肥魚 + conversational C."""

import argparse
import hashlib
import json
import os
import re
import subprocess as sp
import sys
import tempfile
import urllib.request
import wave
from pathlib import Path

from fish_voice import FishSpeaker, check_assets, prepare, publish_wav

VOICE = "zh_CN-huayan-medium.onnx"
BASE = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/"
    "496a42ec36e99a5b544de784a102fbbb35b9967d/zh/zh_CN/huayan/medium/"
)
# The model card lists the training dataset license as unknown. Check usage terms
# before publication or use a separately licensed, local Mandarin Piper voice.
FILES = {
    VOICE + ".json": (4822, "d521dc45504a8ccc99e325822b35946dd701840bfb07e3dbb31a40929ed6a82b"),
    VOICE: (63201294, "9929917bf8cabb26fd528ea44d3a6699c11e87317a14765312420be230be0f3d"),
}


def _verify(path, size, expected):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    if path.stat().st_size != size or digest.hexdigest() != expected:
        raise ValueError(f"Voice verification failed for {path.name}. Check the model cache.")


def download():
    """Verify cached files independently and fetch missing ones via HTTPS."""
    folder = os.environ.get("VIDEO_STUDIO_VOICE_DIR", "~/.cache/video-studio/voices")
    cache = Path(folder).expanduser()
    cache.mkdir(parents=True, exist_ok=True)
    for name, (size, digest) in FILES.items():
        dest = cache / name
        if dest.exists():
            _verify(dest, size, digest)
            continue
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            stage = Path(tmp) / name
            with urllib.request.urlopen(BASE + name, timeout=90) as source, stage.open("xb") as f:
                if not source.geturl().startswith("https://"):
                    raise ValueError("Refusing a non-HTTPS model redirect")
                while block := source.read(1024 * 1024):
                    if f.tell() + len(block) > size:
                        raise ValueError("Unexpected voice file size")
                    f.write(block)
            _verify(stage, size, digest)
            stage.replace(dest)
    return cache / VOICE


def _phrases(text):
    # Piper can run Chinese clauses together. Use punctuation as breath marks,
    # preserving decimal numbers and small phrases joined with enumeration commas.
    for part in re.split(r"(?<=[，,。！？!?；;\n])", text):
        phrase = part.strip()
        if not any(c.isalnum() for c in phrase):
            continue
        pause = 0.14 if phrase.endswith(("，", ",")) else 0.26
        yield phrase, pause


class Speaker:
    """Create one reusable CPU voice. A local model path disables downloads."""

    def __init__(self, model_path=None):
        try:
            import onnxruntime
            from opencc import OpenCC
            from piper import PiperVoice, SynthesisConfig
        except ImportError as e:
            raise ValueError(
                "Install piper-tts==1.4.2 and opencc-python-reimplemented==0.1.7 "
                "in the active Python environment."
            ) from e
        onnxruntime.disable_telemetry_events()
        model = download() if model_path is None else Path(model_path).expanduser()
        config = Path(str(model) + ".json")
        if not (model.is_file() and config.is_file()):
            raise ValueError("Supply a local Mandarin .onnx and adjacent .onnx.json")
        # The separate pinyin frontend can trigger additional network access.
        data = json.loads(config.read_text(encoding="utf-8"))
        if data.get("phoneme_type", "espeak") != "espeak" or not data.get("espeak", {}).get(
            "voice", ""
        ).startswith(("cmn", "zh")):
            raise ValueError("Choose a Mandarin Piper voice with eSpeak phonemes")
        self.model_path = model
        self.converter = OpenCC("t2s")
        self.voice = PiperVoice.load(str(model))
        self.rate = self.voice.config.sample_rate
        self.settings = SynthesisConfig(length_scale=1.10, noise_scale=0.46, noise_w_scale=0.40)

    def speak(self, text, path):
        """Synthesize one line to a new mono PCM16 WAV and return its duration."""
        import numpy as np

        path = Path(path)
        if path.exists():
            raise FileExistsError(path)
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Narration text is empty")
        pieces = []
        gap = 0
        for part, pause in _phrases(self.converter.convert(text)):
            if len(part) > 256:
                raise ValueError("Break long narration into short phrases with punctuation")
            for chunk in self.voice.synthesize(part, syn_config=self.settings):
                x = np.asarray(chunk.audio_float_array, dtype=np.float32).copy()
                active = np.flatnonzero(np.abs(x) > 0.005)
                if not len(active) or not np.isfinite(x).all():
                    raise ValueError("Piper produced invalid or silent audio")
                margin = self.rate // 20
                x = x[max(0, active[0] - margin) : active[-1] + margin + 1]
                n = min(self.rate // 200, len(x) // 2)
                ramp = np.linspace(0, 1, n)
                x[:n] *= ramp
                x[::-1][:n] *= ramp
                pieces.extend([np.zeros(round(gap * self.rate), dtype=np.float32), x])
                gap = pause
        if not pieces:
            raise ValueError("No pronounceable text")
        audio = np.concatenate(pieces)
        if np.sqrt(np.mean(audio**2)) < 0.001:
            raise ValueError("Narration is silent")
        pcm = np.rint(np.clip(audio, -1, 1) * 28500).astype("<i2")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file, wave.open(file, "wb") as wav:
            wav.setparams((1, 2, self.rate, len(pcm), "NONE", "not compressed"))
            wav.writeframes(pcm.tobytes())
        return len(pcm) / self.rate


def get_speaker(model_path=None, *, emotion=None, seed=7853, offline=False):
    """Prefer the bundled voice. Only explicit options can select another backend."""
    if model_path is not None:
        return Speaker(model_path)
    override = os.environ.get("VIDEO_STUDIO_HOME")
    if override is None:
        return FishSpeaker(emotion=emotion, seed=seed, offline=offline)
    home = Path(override).expanduser()
    if not home.is_absolute() or not home.is_dir():
        raise ValueError("VIDEO_STUDIO_HOME must be an existing absolute, trusted directory")
    config = home / "voice.json"
    adapter = home / "speak.py"
    if not config.is_file() or not adapter.is_file():
        raise ValueError(f"Personal voice requires voice.json and speak.py in {home}")
    try:
        data = json.loads(config.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise ValueError(f"Invalid voice configuration: {config}") from exc
    if not (
        isinstance(data, dict)
        and type(data.get("schema")) is int
        and data["schema"] == 1
        and data.get("provider") == "local-reference"
        and isinstance(data.get("voice"), str)
        and data["voice"].strip()
    ):
        raise ValueError(f"Invalid personal voice schema, provider or voice: {config}")
    return LocalSpeaker(adapter)


class LocalSpeaker:
    """Only the trusted local adapter provides code. Project text is a single argument."""

    def __init__(self, adapter):
        self.adapter = adapter

    def speak(self, text, path):
        path = Path(path).absolute()
        if path.exists() or path.is_symlink():
            raise FileExistsError(path)
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Narration text is empty")
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            staged = Path(tmp) / "line.wav"
            args = [sys.executable, str(self.adapter), "--out", str(staged)]
            args.extend(["--text", text] if not text.startswith("-") else [f"--text={text}"])
            result = sp.run(args, cwd=self.adapter.parent, stdin=sp.DEVNULL)
            if result.returncode or not staged.is_file() or staged.is_symlink():
                raise ValueError("Local voice synthesis failed. Check the configured adapter.")
            return publish_wav(staged, path)


def close_speaker(speaker):
    if isinstance(speaker, FishSpeaker):
        speaker.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action="store_true", help="Prepare Qwen runtime and model")
    mode.add_argument("--check", action="store_true", help="Verify all five bundled voice assets")
    mode.add_argument("--download", action="store_true", help="Legacy Piper download only")
    mode.add_argument("--speak", help="Mandarin narration text")
    parser.add_argument("--out", type=Path, help="New WAV file")
    parser.add_argument("--model", type=Path, help="Use a specific local Piper .onnx file")
    parser.add_argument(
        "--offline", action="store_true", help="No downloads for the bundled voice"
    )
    parser.add_argument("--emotion", help="主參考音 / 平靜 / 得意 / 慌張 / 沮喪")
    parser.add_argument("--seed", type=int, default=7853, help="Alternate reading, same voice")
    args = parser.parse_args()
    speaker = None
    try:
        if args.speak is None and (args.out or args.model or args.emotion or args.seed != 7853):
            parser.error("Voice and output options require --speak")
        if args.check:
            print("大肥魚 · " + " / ".join(check_assets()))
        elif args.prepare:
            check_assets()
            python, model = prepare(offline=args.offline)
            print(f"Ready: {python}\n{model}")
        elif args.download:
            if args.offline:
                parser.error("--download is for the legacy online Piper download")
            print(download())
        else:
            if not args.out or args.out.suffix.lower() != ".wav":
                parser.error("--speak requires --out name.wav")
            if (args.model or os.getenv("VIDEO_STUDIO_HOME")) and (
                args.emotion or args.seed != 7853
            ):
                parser.error("Emotion and seed overrides require the bundled 大肥魚 voice")
            speaker = get_speaker(
                args.model, emotion=args.emotion, seed=args.seed, offline=args.offline
            )
            duration = speaker.speak(args.speak, args.out)
            print(f"{args.out}  {duration:.3f} s")
    except (OSError, ValueError, RuntimeError, sp.CalledProcessError) as e:
        parser.error(str(e))
    finally:
        close_speaker(speaker)


if __name__ == "__main__":
    main()
