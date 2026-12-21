"""Local Mandarin narration with Piper. Only fixed model files are downloaded."""

import argparse
import hashlib
import json
import os
import re
import tempfile
import urllib.request
import wave
from pathlib import Path

import numpy as np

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--download", action="store_true", help="Cache and verify the default voice")
    mode.add_argument("--speak", help="Local Mandarin narration text")
    parser.add_argument("--out", type=Path, help="New WAV file")
    parser.add_argument("--model", type=Path, help="Local .onnx and adjacent .onnx.json")
    args = parser.parse_args()
    try:
        if args.download:
            if args.model or args.out:
                parser.error("--download takes no other options")
            print(download())
        else:
            if not args.out:
                parser.error("--speak requires --out")
            duration = Speaker(args.model).speak(args.speak, args.out)
            print(f"{args.out}  {duration:.3f} s")
    except (OSError, ValueError, RuntimeError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
