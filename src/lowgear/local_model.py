"""User-initiated, hash-checked installation of the optional CPU planner."""

import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import urllib.request

from .errors import ProviderError

MODEL_NAME = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
URL = "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/" + MODEL_NAME + "?download=true"
DIGEST = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
SIZE = 1117320736


def model_path():
    return Path(os.getenv("LOCALAPPDATA") or Path.home())/"Lowgear"/"models"/MODEL_NAME


def install(cancel, progress):
    target = model_path()
    target.parent.mkdir(exist_ok=True, parents=True)
    if target.exists():
        with target.open("rb") as existing:
            if hashlib.file_digest(existing,"sha256").hexdigest() != DIGEST:
                raise ProviderError("An existing model has a different checksum. Select a trusted GGUF manually.")
        return target
    name = None
    try:
        with urllib.request.urlopen(URL, timeout=60) as data, NamedTemporaryFile(
                dir=target.parent, delete=False, suffix=".partial") as output:
            name = Path(output.name)
            digest = hashlib.sha256()
            received = 0
            while not cancel.is_set():
                block = data.read(1024*512)
                if not block:
                    break
                received += len(block)
                if received > SIZE:
                    raise ProviderError("Unexpected file size.")
                digest.update(block)
                output.write(block)
                progress(received,SIZE)
        if cancel.is_set():
            return None
        if received != SIZE or digest.hexdigest()!=DIGEST:
            raise ProviderError("The downloaded model failed verification. Try a manual download.")
        name.rename(target)
        return target
    finally:
        if name:
            name.unlink(missing_ok=True)
