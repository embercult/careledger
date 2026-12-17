"""Content-addressed file storage under the data dir: blobs/<sha[:2]>/<sha>."""
from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path


def store(data_dir: Path, data: bytes) -> str:
    sha = hashlib.sha256(data).hexdigest()
    ref = f"blobs/{sha[:2]}/{sha}"
    path = Path(data_dir) / ref
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)  # atomic: readers never see a half-written blob
    return ref
