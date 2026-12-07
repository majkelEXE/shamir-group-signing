"""Encrypted share files: round trips, header reading, permissions, and failure cleanup."""

import json
import os
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from client.app.storage.shares import (
    export_encrypted_share,
    export_share,
    read_encrypted_share,
    read_share_header,
)
from common.crypto.keys import public_key_to_fingerprint
from common.crypto.share_encryption import (
    DEFAULT_KDF_PARAMS,
    MAX_ENCRYPTED_SHARE_BYTES,
    ShareDecryptionError,
    ShareHeader,
)


PASSWORD = "haslo-udzialu"
LABEL = "Zarząd"


@pytest.fixture
def share(share, key_pair):
    """The shared test share with a key ID that is a real public-key fingerprint."""
    return replace(share, key_id=public_key_to_fingerprint(key_pair[1]))


@pytest.fixture
def path(tmp_path):
    return tmp_path / "zarzad.share"


@pytest.mark.parametrize("string_path", [False, True])
def test_encrypted_share_round_trip(path, share, string_path):
    argument = str(path) if string_path else path

    export_encrypted_share(argument, share, PASSWORD, LABEL)

    assert read_encrypted_share(argument, PASSWORD) == share
    assert read_share_header(argument) == ShareHeader(share.key_id, LABEL, DEFAULT_KDF_PARAMS)


def test_file_does_not_contain_plaintext_share(path, share):
    export_encrypted_share(path, share, PASSWORD)

    payload = json.loads(path.read_bytes())
    assert payload["format"] == "sss-share-encrypted"
    assert "y" not in payload


def test_wrong_password_is_rejected(path, share):
    export_encrypted_share(path, share, PASSWORD)

    with pytest.raises(ShareDecryptionError):
        read_encrypted_share(path, "inne-haslo")


def test_modified_label_is_detected(path, share):
    export_encrypted_share(path, share, PASSWORD, LABEL)
    payload = json.loads(path.read_bytes())
    payload["label"] = "Inna grupa"
    path.write_text(json.dumps(payload), encoding="utf-8")

    assert read_share_header(path).label == "Inna grupa"
    with pytest.raises(ShareDecryptionError):
        read_encrypted_share(path, PASSWORD)


@pytest.mark.skipif(os.name != "posix", reason="POSIX file permissions")
def test_export_uses_owner_only_permissions(path, share):
    export_encrypted_share(path, share, PASSWORD)

    assert stat.S_IMODE(path.stat().st_mode) & ~0o600 == 0


def test_export_preserves_existing_file(path, share):
    path.write_bytes(b"Existing output")

    with pytest.raises(FileExistsError):
        export_encrypted_share(path, share, PASSWORD)

    assert path.read_bytes() == b"Existing output"


def test_export_rejects_symlink(tmp_path, path, share):
    target = tmp_path / "target.share"
    path.symlink_to(target)

    with pytest.raises(FileExistsError):
        export_encrypted_share(path, share, PASSWORD)

    assert path.is_symlink()
    assert not target.exists()


@pytest.mark.parametrize(
    ("changes", "password", "label"),
    [
        ({}, "short", ""),
        ({}, PASSWORD, "a\nb"),
        ({"key_id": "test-key"}, PASSWORD, ""),
        ({"x": 0}, PASSWORD, ""),
    ],
    ids=["short-password", "invalid-label", "key-id-not-fingerprint", "invalid-share"],
)
def test_invalid_input_is_rejected_before_creating_file(path, share, changes, password, label):
    with pytest.raises(ValueError):
        export_encrypted_share(path, replace(share, **changes), password, label)

    assert not path.exists()


@pytest.mark.parametrize("failure_stage", ["write", "close"])
def test_export_removes_failed_output(path, share, monkeypatch, failing_writer, failure_stage):
    real_fdopen = os.fdopen

    def failing_fdopen(descriptor, mode):
        return failing_writer(real_fdopen(descriptor, mode), failure_stage)

    monkeypatch.setattr("client.app.storage.shares.os.fdopen", failing_fdopen)

    with pytest.raises(OSError, match=f"Simulated {failure_stage} failure"):
        export_encrypted_share(path, share, PASSWORD)

    assert not path.exists()


@pytest.mark.parametrize("read", [read_share_header, lambda p: read_encrypted_share(p, PASSWORD)])
def test_oversized_file_is_rejected_without_unbounded_read(path, monkeypatch, read):
    path.write_bytes(b" " * (MAX_ENCRYPTED_SHARE_BYTES + 1))
    real_open = Path.open

    class BoundedReader:
        def __init__(self, source):
            self.source = source

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.source.close()

        def read(self, size=-1):
            assert 0 < size <= MAX_ENCRYPTED_SHARE_BYTES + 1, "Share reads must be bounded"
            return self.source.read(size)

    def bounded_open(destination, mode="r", *args, **kwargs):
        source = real_open(destination, mode, *args, **kwargs)
        if destination == path and mode == "rb":
            return BoundedReader(source)
        return source

    monkeypatch.setattr(Path, "open", bounded_open)

    with pytest.raises(ValueError, match="size limit"):
        read(path)


def test_plaintext_share_file_is_not_accepted_as_encrypted(tmp_path, share):
    plaintext_path = tmp_path / "share.json"
    export_share(plaintext_path, share)

    with pytest.raises(ValueError):
        read_share_header(plaintext_path)
