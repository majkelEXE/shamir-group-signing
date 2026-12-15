"""PEM key identity, supported algorithms, and safe export ownership."""

from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from common.crypto.keys import public_key_to_fingerprint
from client.app.storage.keys import export_public_key, import_public_key


@pytest.mark.parametrize("string_path", [False, True])
def test_public_key_round_trip_preserves_identity(tmp_path, key_pair, string_path):
    public_key = key_pair[1]
    path = tmp_path / "public.pem"
    argument = str(path) if string_path else path

    export_public_key(argument, public_key)
    loaded = import_public_key(argument)

    assert path.read_bytes().startswith(b"-----BEGIN PUBLIC KEY-----\n")
    assert loaded.public_numbers() == public_key.public_numbers()
    assert public_key_to_fingerprint(loaded) == public_key_to_fingerprint(public_key)


def test_import_rejects_malformed_pem(tmp_path):
    path = tmp_path / "public.pem"
    path.write_bytes(b"invalid PEM")

    with pytest.raises(ValueError):
        import_public_key(path)


@pytest.mark.parametrize("curve", [ec.SECP256K1(), ec.SECP384R1(), ec.SECP521R1()])
def test_import_rejects_unsupported_ec_curve(tmp_path, curve):
    public_key = ec.derive_private_key(67, curve).public_key()
    path = tmp_path / "public.pem"
    path.write_bytes(public_key.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))

    with pytest.raises(ValueError):
        import_public_key(path)


def test_import_rejects_non_ec_public_key(tmp_path):
    public_key = ed25519.Ed25519PublicKey.from_public_bytes(b"\x01" * 32)
    path = tmp_path / "public.pem"
    path.write_bytes(public_key.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))

    with pytest.raises(TypeError):
        import_public_key(path)


def test_import_rejects_private_key_pem(tmp_path, key_pair):
    path = tmp_path / "private.pem"
    path.write_bytes(
        key_pair[0].private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    )

    with pytest.raises(ValueError):
        import_public_key(path)


def test_export_preserves_existing_file(tmp_path, key_pair):
    path = tmp_path / "public.pem"
    path.write_bytes(b"Existing output")

    with pytest.raises(FileExistsError):
        export_public_key(path, key_pair[1])

    assert path.read_bytes() == b"Existing output"


@pytest.mark.parametrize("use_private_key", [False, True])
def test_export_rejects_invalid_key_before_creating_file(tmp_path, key_pair, use_private_key):
    path = tmp_path / "public.pem"
    value = key_pair[0] if use_private_key else None

    with pytest.raises(TypeError):
        export_public_key(path, value)

    assert not path.exists()


@pytest.mark.parametrize("failure_stage", ["write", "close"])
def test_export_removes_failed_output(tmp_path, key_pair, fail_exclusive_output, failure_stage):
    path = tmp_path / "public.pem"
    fail_exclusive_output(path, failure_stage)

    with pytest.raises(OSError, match=f"Simulated {failure_stage} failure"):
        export_public_key(path, key_pair[1])

    assert not path.exists()


def test_cleanup_failure_preserves_original_export_error(
    tmp_path, monkeypatch, key_pair, fail_exclusive_output
):
    path = tmp_path / "public.pem"
    fail_exclusive_output(path)

    def failing_unlink(self, *args, **kwargs):
        raise PermissionError("Simulated cleanup failure")

    monkeypatch.setattr(Path, "unlink", failing_unlink)

    with pytest.raises(OSError, match="Simulated write failure"):
        export_public_key(path, key_pair[1])


@pytest.mark.parametrize("target_exists", [False, True])
def test_export_rejects_symlinks_without_changing_target(tmp_path, key_pair, target_exists):
    target = tmp_path / "target.pem"
    if target_exists:
        target.write_bytes(b"Existing target")
    path = tmp_path / "public.pem"
    path.symlink_to(target)

    with pytest.raises(FileExistsError):
        export_public_key(path, key_pair[1])

    assert path.is_symlink()
    if target_exists:
        assert target.read_bytes() == b"Existing target"
    else:
        assert not target.exists()
