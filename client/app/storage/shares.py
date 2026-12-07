"""Read and export share files: password-encrypted, or plaintext JSON for the demo and tests"""

import os
from contextlib import suppress
from os import PathLike
from pathlib import Path

from common.crypto import share_encryption
from common.crypto.serialization import (
    MAX_SHARE_JSON_BYTES,
    deserialize_share,
    serialize_share,
)
from common.crypto.share_encryption import MAX_ENCRYPTED_SHARE_BYTES, ShareHeader
from common.crypto.sss import Share


def _read_bounded(path: str | PathLike[str], max_bytes: int) -> bytes:
    """Read at most one byte over the limit, so the decoder can reject oversized files."""
    with Path(path).open("rb") as source:
        return source.read(max_bytes + 1)


def _write_new_file(path: str | PathLike[str], data: bytes) -> None:
    """Create an owner-only file without overwriting, removing it if writing fails."""
    destination = Path(path)
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    # Only clean up after exclusive creation has succeeded.
    try:
        output = os.fdopen(descriptor, "wb")
    except BaseException:
        os.close(descriptor)
        with suppress(OSError):
            destination.unlink(missing_ok=True)
        raise
    try:
        with output:
            output.write(data)
    except BaseException:
        # Keep the original error if cleanup fails.
        with suppress(OSError):
            destination.unlink(missing_ok=True)
        raise


def read_share(path: str | PathLike[str]) -> Share:
    """Read a plaintext JSON file and validate its share."""
    return deserialize_share(_read_bounded(path, MAX_SHARE_JSON_BYTES))


def export_share(path: str | PathLike[str], share: Share) -> None:
    """Save plaintext JSON without overwriting files"""
    _write_new_file(path, serialize_share(share))


def read_share_header(path: str | PathLike[str]) -> ShareHeader:
    """Read the plaintext metadata of an encrypted share file without a password."""
    return share_encryption.read_share_header(_read_bounded(path, MAX_ENCRYPTED_SHARE_BYTES))


def read_encrypted_share(path: str | PathLike[str], password: str) -> Share:
    """Read and decrypt one encrypted share file."""
    return share_encryption.decrypt_share(
        _read_bounded(path, MAX_ENCRYPTED_SHARE_BYTES), password,
    )


def export_encrypted_share(
    path: str | PathLike[str], share: Share, password: str, label: str = "",
) -> None:
    """Encrypt a share with its password and save it without overwriting files."""
    _write_new_file(path, share_encryption.encrypt_share(share, password, label))
