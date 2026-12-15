"""DER byte preservation, validation before creation, overwrite protection, and failure cleanup."""

from pathlib import Path

import pytest

from common.crypto.signatures import sign
from client.app.storage.signatures import export_signature, read_signature


@pytest.mark.parametrize("string_path", [False, True])
def test_signature_file_round_trip_preserves_exact_bytes(tmp_path, key_pair, string_path):
    signature = sign(key_pair[0], b"Document")
    path = tmp_path / "document.sig"
    argument = str(path) if string_path else path

    export_signature(argument, signature)

    assert read_signature(argument) == signature


@pytest.mark.parametrize("signature", [b"", b"\x30\x00"])
def test_read_rejects_malformed_der(tmp_path, signature):
    path = tmp_path / "document.sig"
    path.write_bytes(signature)

    with pytest.raises(ValueError, match="not a valid DER-encoded ECDSA signature"):
        read_signature(path)


def test_export_preserves_existing_file(tmp_path, key_pair):
    path = tmp_path / "document.sig"
    path.write_bytes(b"Existing output")

    with pytest.raises(FileExistsError):
        export_signature(path, sign(key_pair[0], b"Document"))

    assert path.read_bytes() == b"Existing output"


def test_export_rejects_symlink_without_changing_target(tmp_path, key_pair):
    target = tmp_path / "target"
    target.write_bytes(b"Existing target")
    path = tmp_path / "document.sig"
    path.symlink_to(target)

    with pytest.raises(FileExistsError):
        export_signature(path, sign(key_pair[0], b"Document"))

    assert path.is_symlink()
    assert target.read_bytes() == b"Existing target"


@pytest.mark.parametrize(
    "signature,error,message",
    [
        (b"", ValueError, "not a valid DER-encoded ECDSA signature"),
        (b"\x30\x00", ValueError, "not a valid DER-encoded ECDSA signature"),
        ("signature", TypeError, "must be bytes"),
    ],
)
def test_invalid_signature_is_rejected_before_creating_file(tmp_path, signature, error, message):
    path = tmp_path / "document.sig"

    with pytest.raises(error, match=message):
        export_signature(path, signature)

    assert not path.exists()


@pytest.mark.parametrize("failure_stage", ["write", "close"])
def test_export_removes_failed_output(tmp_path, key_pair, fail_exclusive_output, failure_stage):
    path = tmp_path / "document.sig"
    fail_exclusive_output(path, failure_stage)

    with pytest.raises(OSError, match=f"Simulated {failure_stage} failure"):
        export_signature(path, sign(key_pair[0], b"Document"))

    assert not path.exists()


def test_cleanup_failure_preserves_original_export_error(
    tmp_path, monkeypatch, key_pair, fail_exclusive_output
):
    path = tmp_path / "document.sig"
    fail_exclusive_output(path)

    def failing_unlink(self, *args, **kwargs):
        raise PermissionError("Simulated cleanup failure")

    monkeypatch.setattr(Path, "unlink", failing_unlink)

    with pytest.raises(OSError, match="Simulated write failure"):
        export_signature(path, sign(key_pair[0], b"Document"))
