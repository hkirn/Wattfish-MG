"""Light encryption of the password file for the command line.

This is NO real protection: the key is part of the public source code, because
``wattfish-cli`` has to read the file without asking. It only keeps the password
from being readable at a glance or found by a text search, e.g. in a backup.
The protected storage is ``wattfish.secretstore``.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from typing import Any

_KEY = hashlib.sha256(b"Wattfish command line login").digest()
_NONCE = 12  # bytes
_TAG = 16    # bytes


def encode(values: dict[str, Any]) -> str:
    """Encrypt values with the built-in key (AES-256-GCM, random nonce).

    Args:
        values: JSON-compatible dict.

    Returns:
        Base64 text.
    """
    from Crypto.Cipher import AES  # noqa: PLC0415 - only needed for this file

    cipher = AES.new(_KEY, AES.MODE_GCM, nonce=os.urandom(_NONCE), mac_len=_TAG)
    data, tag = cipher.encrypt_and_digest(json.dumps(values).encode())
    return base64.b64encode(cipher.nonce + tag + data).decode()


def decode(text: str) -> dict[str, Any]:
    """Reverse :func:`encode`.

    Args:
        text: Result of :func:`encode`.

    Returns:
        The values.

    Raises:
        ValueError: The text is damaged.
    """
    from Crypto.Cipher import AES  # noqa: PLC0415

    raw = base64.b64decode(text, validate=True)
    nonce, tag, data = raw[:_NONCE], raw[_NONCE:_NONCE + _TAG], raw[_NONCE + _TAG:]
    if len(tag) != _TAG:
        raise ValueError("too short")
    values = json.loads(AES.new(_KEY, AES.MODE_GCM, nonce=nonce, mac_len=_TAG)
                        .decrypt_and_verify(data, tag))
    if not isinstance(values, dict):
        raise ValueError("not a JSON object")
    return values
