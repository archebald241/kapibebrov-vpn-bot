"""Encrypt short secrets at rest with a key derived from SESSION_SECRET."""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken


def _fernet(session_secret: str) -> Fernet:
    if not session_secret:
        raise RuntimeError("SESSION_SECRET is required to store SSH passwords")
    digest = hashlib.sha256(session_secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(session_secret: str, plaintext: str) -> str:
    return _fernet(session_secret).encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(session_secret: str, token: str) -> str:
    try:
        return _fernet(session_secret).decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise RuntimeError("Stored SSH password could not be decrypted") from exc
