"""Pinned Qwen3-TTS weights. Pure standard library, no login or hub code required."""

import hashlib
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

MODEL = "Qwen3-TTS-12Hz-1.7B-Base"
REVISION = "fd4b254389122332181a7c3db7f27e918eec64e3"
BASE = f"https://huggingface.co/Qwen/{MODEL}/resolve/{REVISION}/"
MANIFEST = Path(__file__).resolve().parents[1] / "assets" / "voice" / "model.json"
CHUNK = 16 * 1024 * 1024
EXPECTED = {
    "config.json",
    "generation_config.json",
    "merges.txt",
    "model.safetensors",
    "preprocessor_config.json",
    "tokenizer_config.json",
    "vocab.json",
    "speech_tokenizer/config.json",
    "speech_tokenizer/configuration.json",
    "speech_tokenizer/model.safetensors",
    "speech_tokenizer/preprocessor_config.json",
}


def _files():
    data = json.loads(MANIFEST.read_text(encoding="utf8"))
    files = data["files"]
    if (data["repo"], data["revision"]) != ("Qwen/" + MODEL, REVISION) or set(files) != EXPECTED:
        raise ValueError("Unexpected Qwen model revision or file list")
    for info in files.values():
        if (
            not isinstance(info["size"], int)
            or info["size"] < 1
            or not re.fullmatch("[0-9a-f]{64}", info["sha256"])
        ):
            raise ValueError("Invalid Qwen model manifest")
    return files


class _HubRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urllib.parse.urlsplit(newurl)
        host = url.hostname or ""
        if (
            url.scheme != "https"
            or url.username is not None
            or url.port not in (None, 443)
            or not (host == "huggingface.co" or host.endswith((".huggingface.co", ".hf.co")))
        ):
            raise ValueError("Unexpected model download redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch(name, start, stop, size):
    headers = {"Accept-Encoding": "identity"}
    if start or stop != size:
        headers["Range"] = f"bytes={start}-{stop - 1}"
    request = urllib.request.Request(BASE + name, headers=headers)
    for attempt in range(3):
        try:
            with urllib.request.build_opener(_HubRedirect()).open(request, timeout=120) as reply:
                if reply.status == 206:
                    expected = f"bytes {start}-{stop - 1}/{size}"
                    if reply.headers.get("Content-Range") != expected:
                        raise ValueError(f"Invalid byte range for {name}")
                elif reply.status != 200 or "Range" in headers:
                    raise ValueError(f"Model server or proxy did not honor byte range for {name}")
                data = reply.read(stop - start + 1)
                if len(data) != stop - start:
                    raise OSError("Incomplete or oversized model response")
                return data
        except (OSError, http.client.HTTPException) as exc:
            if attempt == 2 or getattr(exc, "code", 500) in (401, 403, 404):
                # Avoid printing the CDN's signed redirect URL or any query parameters.
                code = getattr(exc, "code", type(exc).__name__)
                raise ValueError(
                    f"Could not download {name} at {start} ({code}). Check access to "
                    "huggingface.co and *.hf.co, then retry to resume."
                ) from None
            time.sleep(2**attempt)


@lru_cache(maxsize=64)
def _sha256(path, identity):
    # Repeated calls in a single production reuse only unchanged file identities.
    digest = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _valid(path, info):
    if not path.is_file():
        return False
    st = path.stat()
    key = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    return st.st_size == info["size"] and _sha256(path, key) == info["sha256"]


@contextmanager
def cache_lock(folder):
    # The OS releases this lock even when a long download is interrupted.
    with (folder / ".weights.lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except PermissionError:
                    time.sleep(1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _download(name, path, info):
    """Resume a partial prefix, append in order, publish only a verified whole file."""
    size = info["size"]
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".part")
    if temp.is_symlink() or (temp.exists() and (not temp.is_file() or temp.stat().st_nlink != 1)):
        raise ValueError(f"Unsafe temporary file: {temp}")
    start = temp.stat().st_size if temp.exists() else 0
    print(f"Qwen3-TTS {name}: {start:,} / {size:,} bytes", file=sys.stderr, flush=True)
    # Keep a bounded window rather than submitting the entire 4.5 GB to the executor.
    with ThreadPoolExecutor(4) as pool, temp.open("ab") as out:
        pending = deque()
        last_progress = start
        for pos in range(start, size, CHUNK):
            end = min(pos + CHUNK, size)
            pending.append(pool.submit(_fetch, name, pos, end, size))
            if len(pending) == 4:
                out.write(pending.popleft().result())
                received = out.tell()
                if received - last_progress >= 128 * 1024 * 1024:
                    print(f"{name}: {received / size:.0%}", file=sys.stderr, flush=True)
                    last_progress = received
        for job in pending:
            out.write(job.result())
    if not _valid(temp, info):
        temp.unlink()
        raise ValueError(f"SHA-256 mismatch for {name}. Rerun to fetch a fresh copy.")
    temp.replace(path)


def ensure_model(cache: Path, offline=False) -> Path:
    """Resolve an explicit read-only model or prepare the private cache on first use."""
    override = os.environ.get("DAFEIYU_MODEL")
    root = Path(override).expanduser() if override is not None else Path(cache) / "models" / MODEL
    if override is not None and not root.is_absolute():
        raise ValueError("DAFEIYU_MODEL must be an absolute path to the full local model")
    offline = offline or os.getenv("HF_HUB_OFFLINE", "").lower() in {"1", "true", "on", "yes"}
    files = _files()
    needed = [name for name, info in files.items() if not _valid(root / name, info)]
    if not needed:
        return root
    if override is not None or offline:
        reason = "DAFEIYU_MODEL is read-only" if override is not None else "offline mode"
        raise ValueError(
            f"Missing or invalid model files in {root} ({reason}): {', '.join(needed)}"
        )
    root.mkdir(parents=True, exist_ok=True)
    with cache_lock(root):
        for name in sorted(needed, key=lambda n: files[n]["size"]):
            path = root / name
            if not path.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"Unsafe model cache path: {name}")
            if not _valid(path, files[name]):
                _download(name, path, files[name])
    return root
