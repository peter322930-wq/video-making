"""On-demand inference environment. The caller holds the voice cache lock."""

import hashlib
import os
import shutil
import subprocess as sp
import sys
from pathlib import Path

_REQUIREMENTS = Path(__file__).resolve().parents[1] / "requirements-voice.txt"
_TORCH = "2.8.0"
_QWEN = "0.1.1"
_OVERRIDE = "VIDEO_STUDIO_TTS_PYTHON"
_CPU_INDEX = "https://download.pytorch.org/whl/cpu"

_SUPPORTED = """
import sys
if sys.implementation.name != 'cpython' or not (3, 10) <= sys.version_info[:2] <= (3, 12):
    sys.exit('Use CPython 3.10, 3.11 or 3.12')
"""
# Avoid importing PyTorch and allocating memory for two model processes. The actual
# synthesis worker imports the modules and reports any platform/driver errors.
_CHECK = (
    _SUPPORTED
    + """
from importlib.util import find_spec
from importlib.metadata import version
for module in ('torch', 'torchaudio', 'qwen_tts', 'accelerate', 'transformers',
               'numpy', 'librosa', 'scipy', 'soundfile', 'sox', 'onnxruntime',
               'safetensors', 'einops', 'opencc', 'huggingface_hub'):
    if find_spec(module) is None:
        sys.exit('Missing ' + module)
if version('qwen-tts') != '0.1.1' or version('transformers') != '4.57.3':
    sys.exit('Use qwen-tts 0.1.1 and transformers 4.57.3')
if version('torch').split('+')[0] != version('torchaudio').split('+')[0]:
    sys.exit('PyTorch and torchaudio versions must match')
"""
)


def _probe(cmd, script):
    try:
        result = sp.run(
            [*map(str, cmd), "-I", "-c", script],
            stdin=sp.DEVNULL,
            stdout=sp.DEVNULL,
            stderr=sp.PIPE,
            env=dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1"),
            timeout=30,
        )
    except (OSError, sp.TimeoutExpired) as exc:
        return str(exc)
    if result.returncode:
        lines = result.stderr.decode("utf-8", "replace").strip().splitlines()
        return lines[-1] if lines else f"Python exited with status {result.returncode}"
    return ""


def _creator():
    candidates = [[sys.executable]]
    for version in ("3.12", "3.11", "3.10"):
        executable = shutil.which(f"python{version}")
        if executable:
            candidates.append([executable])
        launcher = shutil.which("py") if os.name == "nt" else None
        if launcher:
            candidates.append([launcher, f"-{version}"])
    for cmd in candidates:
        if not _probe(cmd, _SUPPORTED + "\nimport ensurepip, venv"):
            return cmd
    raise ValueError(
        f"Install CPython 3.10–3.12 with venv and ensurepip, or set {_OVERRIDE} to a prepared interpreter."
    )


def _install(folder, python):
    install = [
        str(python),
        "-I",
        "-m",
        "pip",
        "--isolated",
        "--require-virtualenv",
        "--disable-pip-version-check",
        "--no-input",
        "install",
        "--no-cache-dir",
        "--no-compile",
        "--timeout",
        "180",
    ]
    index = ["--index-url", _CPU_INDEX] if sys.platform in ("linux", "win32") else []
    try:
        for args in (
            [*_creator(), "-I", "-m", "venv", str(folder)],
            [
                *install,
                *index,
                "--no-deps",
                "--only-binary=:all:",
                f"torch=={_TORCH}",
                f"torchaudio=={_TORCH}",
            ],
            [*install, "-r", str(_REQUIREMENTS)],
            [*install, "--no-deps", "--only-binary=:all:", f"qwen-tts=={_QWEN}"],
        ):
            sp.run(args, check=True, stdin=sp.DEVNULL, stdout=sys.stderr)
    except (OSError, sp.CalledProcessError) as exc:
        raise ValueError(
            "Could not prepare Qwen3-TTS. Check venv/ensurepip, CPU wheel availability, "
            f"network and disk space. Retry or set {_OVERRIDE} to a ready interpreter."
        ) from exc


def ensure_python(cache: Path, offline=False) -> Path:
    """Use an explicit read-only runtime or create and reuse a dedicated CPU venv."""
    override = os.environ.get(_OVERRIDE)
    if override is not None:
        python = Path(override).expanduser()
        if not python.is_absolute() or not python.is_file():
            raise ValueError(f"{_OVERRIDE} must be an absolute path to an existing interpreter")
        reason = _probe([python], _CHECK)
        if reason:
            raise ValueError(f"Incompatible {_OVERRIDE}: {reason}")
        # Preserve venv symlinks. Resolving bin/python would select the base interpreter.
        return python

    tag = hashlib.sha256(_REQUIREMENTS.read_bytes() + f"{_TORCH}:{_QWEN}".encode()).hexdigest()
    folder = Path(cache).absolute() / f"runtime-{tag[:12]}"
    if folder.is_symlink():
        raise ValueError(f"Refusing to install into a symlink. Use {_OVERRIDE} instead.")
    python = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if python.is_file() and not _probe([python], _CHECK):
        return python
    if offline:
        raise ValueError(
            f"No ready Qwen3-TTS environment at {folder}. Run setup online or set {_OVERRIDE}."
        )
    folder.parent.mkdir(parents=True, exist_ok=True)
    _install(folder, python)
    reason = _probe([python], _CHECK)
    if reason:
        raise ValueError(f"Qwen3-TTS environment check failed: {reason}")
    return python
