"""Local Qwen3-TTS worker. Private stdin/stdout pipes, one model load per production."""

import contextlib
import json
import math
import os
import subprocess as sp
import sys
from pathlib import Path


def load_engine(directory):
    import onnxruntime
    import torch
    from qwen_tts import Qwen3TTSModel

    onnxruntime.disable_telemetry_events()
    use_gpu = torch.cuda.is_available()
    torch.set_num_threads(min(os.cpu_count() or 1, 2 if use_gpu else 4))
    torch.set_num_interop_threads(1)
    dtype = torch.float32
    if use_gpu:
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    device = "cuda:0" if use_gpu else "cpu"
    print(f"大肥魚 · Qwen3-TTS 1.7B · {device}", flush=True)
    return Qwen3TTSModel.from_pretrained(
        str(directory),
        device_map=device,
        dtype=dtype,
        attn_implementation="sdpa",
        local_files_only=True,
        use_safetensors=True,
    )


def conversational_pauses(samples, sr):
    """Keep a breath at sentence breaks while removing long silent stalls."""
    import numpy as np

    hop = max(1, round(0.01 * sr))
    n = len(samples) // hop
    if n < 50:
        return samples
    quiet = np.max(np.abs(samples[: n * hop].reshape(n, hop)), axis=1) < 0.004
    edges = np.diff(np.r_[0, quiet.astype(int), 0])
    pieces, prev = [], 0
    for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
        if b - a < 48 or a == 0 or b == n:
            continue
        pieces.append(samples[prev : (a + 16) * hop])
        prev = (b - 16) * hop
    pieces.append(samples[prev:])
    return np.concatenate(pieces)


def master(samples, sr, speed, dest):
    """Preserve speech tails, reduce excessive headroom between lines, master to -16 LUFS."""
    import numpy as np

    voiced = np.flatnonzero(np.abs(samples) > 0.005)
    if not len(voiced) or not np.isfinite(samples).all():
        raise ValueError("No valid speech in the generated audio.")
    head = max(0, voiced[0] - int(sr * 0.084))
    tail = voiced[-1] + int(sr * 0.135)
    x = samples[head:tail].copy()
    n = min(int(0.004 * sr), len(x) // 2)
    if n < 2:
        raise ValueError("Incomplete audio.")
    x[:n] *= np.linspace(0, 1, n)
    x[-n:] *= np.linspace(1, 0, n)
    # atempo can consume the last partial analysis window.
    data = np.pad(x, (0, int(sr * 0.065))).astype("<f4").tobytes()
    ff = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-nostats",
        "-n",
        "-f",
        "f32le",
        "-ar",
        str(sr),
        "-ac",
        "1",
        "-i",
        "pipe:0",
    ]
    filt = f"atempo={speed},loudnorm=I=-16:LRA=10:TP=-1.5"
    probe = sp.run(
        ff + ["-af", filt + ":print_format=json", "-f", "null", "-"],
        input=data,
        stderr=sp.PIPE,
        check=True,
    ).stderr.decode("utf-8", "replace")
    stats = json.loads(probe[probe.rindex("{") : probe.rindex("}") + 1])
    keys = ["input_i", "input_lra", "input_tp", "input_thresh", "target_offset"]
    if all(math.isfinite(float(stats[k])) for k in keys):
        filt += (
            ":measured_I={input_i}:measured_LRA={input_lra}:measured_TP={input_tp}"
            ":measured_thresh={input_thresh}:offset={target_offset}:linear=true"
        ).format(**stats)
    else:
        # EBU R128 requires a 400 ms block. Keep short interjections audible.
        filt = f"atempo={speed},volume={0.68 / max(0.01, float(np.max(np.abs(x))))}"
    sp.run(
        ff
        + ["-v", "error", "-af", filt, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(dest)],
        input=data,
        check=True,
    )


def prompt_for(engine, ref, transcript):
    import soundfile as sf

    x, sr = sf.read(str(ref), dtype="float32")
    return engine.create_voice_clone_prompt(
        ref_audio=(x, sr), ref_text=transcript, x_vector_only_mode=False
    )


def render(engine, prompt, convert, job):
    import numpy as np
    import torch

    target = convert(job["text"])
    limit = min(730, max(90, 5 * len(target) + 36))
    torch.manual_seed(job["seed"])
    waves, sr = engine.generate_voice_clone(
        text=target,
        language="Chinese",
        voice_clone_prompt=prompt,
        temperature=0.80,
        top_p=0.94,
        top_k=50,
        repetition_penalty=1.05,
        max_new_tokens=limit,
    )
    x = np.asarray(waves[0], dtype="float32").reshape(-1)
    if not 0.15 <= len(x) / sr < (limit - 2) / 12.5:
        raise ValueError("Speech cut short or too long. Break the line at a natural pause.")
    if job["conversational"]:
        x = conversational_pauses(x, sr)
    master(x, sr, job["speed"], Path(job["out"]))


def serve(directory, ref, transcript, output):
    from opencc import OpenCC

    engine = load_engine(directory)
    prompt = prompt_for(engine, ref, transcript)
    convert = OpenCC("t2s").convert
    for message in sys.stdin:
        job = json.loads(message)
        render(engine, prompt, convert, job)
        print('{"ok":true}', file=output, flush=True)


if __name__ == "__main__":
    # Keep noisy model imports and logs off the response pipe.
    channel = sys.stdout
    with contextlib.redirect_stdout(sys.stderr):
        try:
            serve(*sys.argv[1:], channel)
        except Exception as exc:
            print(json.dumps({"error": str(exc)}), file=channel, flush=True)
            raise
