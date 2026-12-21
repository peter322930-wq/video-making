"""Frame-aligned local speech and music for 60 fps introductions."""

import subprocess as sp
import wave

import numpy as np
from timeline import check

FPS, RATE = 60, 48000
SAMPLES = RATE // FPS


def voice_samples(speaker, text, wav):
    speaker.speak(text, wav)
    data = sp.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            wav,
            "-ar",
            str(RATE),
            "-ac",
            "1",
            "-f",
            "f32le",
            "-",
        ]
    )
    voice = np.frombuffer(data, dtype="<f4")
    check(
        0 < len(voice) <= RATE * 60 and np.all(np.isfinite(voice)),
        "Invalid narration length or samples",
    )
    volume = float(np.sqrt(np.mean(voice**2)))
    check(volume > 0.001, "Silent narration")
    return voice * min(0.87 / np.max(np.abs(voice)), 0.145 / volume)


def bed(length):
    """A soft, original plucked motif beneath the voice."""
    track = np.zeros(length, dtype=np.float32)
    for i, start in enumerate(range(0, length, RATE // 2)):
        note = (50, 57, 64, 69, 54, 62, 69, 76, 43, 55, 59, 66, 45, 57, 64, 71)[i % 16]
        part = track[start : start + RATE * 2]
        t = np.arange(len(part)) / RATE
        angle = 2 * np.pi * 440 * 2 ** ((note - 69) / 12) * t
        gain = 0.024 * np.minimum(1, t * 90) * np.exp(-3.2 * t)
        part += gain * (np.sin(angle) + 0.18 * np.sin(2 * angle))
    tail = min(RATE, length)
    track[-tail:] *= np.linspace(1, 0, tail)
    return track


def write_mix(media, blocks, music=True):
    mix = np.concatenate(blocks)
    if music:
        mix += bed(len(mix))
    with wave.open(str(media / "mix.wav"), "wb") as out:
        out.setparams((1, 2, RATE, len(mix), "NONE", "not compressed"))
        out.writeframes(np.rint(np.clip(mix, -1, 1) * 32767).astype("<i2").tobytes())
