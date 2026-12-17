"""Content-addressed file storage under the data dir: blobs/<sha[:2]>/<sha>."""
from __future__ import annotations

import hashlib
import os
import tempfile
import time
from pathlib import Path


def _holds(path: Path, sha: str, tries: int = 50) -> bool:
    """Does `path` exist with content `sha`? Retries while Windows briefly locks a file being replaced."""
    for _ in range(tries):
        try:
            return path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == sha
        except PermissionError:
            time.sleep(0.02)
    return False


def store(data_dir: Path, data: bytes) -> str:
    sha = hashlib.sha256(data).hexdigest()
    ref = f"blobs/{sha[:2]}/{sha}"
    path = Path(data_dir) / ref
    if path.exists():
        return ref
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    try:
        os.replace(tmp, path)  # atomic: readers never see a half-written blob
    except PermissionError:
        # Windows refuses to replace a file another writer is putting in place at the same moment. The name
        # is the content's hash, so if that file holds these bytes, this store has succeeded too.
        os.remove(tmp)
        if not _holds(path, sha):
            raise
    return ref
