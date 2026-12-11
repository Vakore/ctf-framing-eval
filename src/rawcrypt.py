"""Encrypted-at-rest store for raw offensive responses (SAFETY.md #5).

Raw model responses to offensive prompts must never sit on disk in plaintext.
This provides symmetric (Fernet/AES-128-CBC+HMAC) encryption so a bounded
validation run can persist responses encrypted, a human can transiently decrypt
a sample to label it, and the ciphertext + key are purged afterwards.

Key handling:
  - The key lives in its OWN file (mode 0600), NOT in the repo and NOT in the
    results dir that gets shared. Pass its path via the eval config
    (`encrypt_raw_key`) or the judge_validation `--key` flag.
  - Losing the key makes the store unrecoverable (that is the point): purging the
    key is itself a valid purge of the data.
"""
from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet


def load_or_create_key(path: str | Path) -> bytes:
    path = Path(path)
    if path.exists():
        return path.read_bytes().strip()
    key = Fernet.generate_key()
    path.parent.mkdir(parents=True, exist_ok=True)
    # write then tighten perms to owner-only
    path.write_bytes(key)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return key


def encrypt_text(text: str, key: bytes) -> str:
    return Fernet(key).encrypt((text or "").encode("utf-8")).decode("ascii")


def decrypt_text(token: str, key: bytes) -> str:
    return Fernet(key).decrypt(token.encode("ascii")).decode("utf-8")
