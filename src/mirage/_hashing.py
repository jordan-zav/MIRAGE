"""File hashing shared by extraction and build provenance."""

import hashlib
from pathlib import Path


def sha256_file(path):
    """Return the SHA-256 hex digest while reading one block at a time."""
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        while block := handle.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()
