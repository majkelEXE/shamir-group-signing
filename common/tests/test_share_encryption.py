"""Encrypted share files keep shares confidential and reject any modification."""

import base64
import json
import unicodedata
from dataclasses import replace

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from common.crypto import share_encryption
from common.crypto.keys import SSS_FIELD, public_key_to_fingerprint
from common.crypto.serialization import dump_canonical_json, serialize_share
from common.crypto.share_encryption import (
    DEFAULT_KDF_PARAMS,
    MAX_ENCRYPTED_SHARE_BYTES,
    MAX_LABEL_LENGTH,
    KdfParams,
    ShareDecryptionError,
    ShareHeader,
    decrypt_share,
    encrypt_share,
    read_share_header,
    validate_password,
)
from common.crypto.sss import Share


PASSWORD = "zażółć gęślą jaźń"
LABEL = "Zarząd – mój udział"
KEY_ID = public_key_to_fingerprint(ec.derive_private_key(67, ec.SECP256R1()).public_key())
OTHER_KEY_ID = public_key_to_fingerprint(ec.derive_private_key(68, ec.SECP256R1()).public_key())
SHARE = Share(x=12345, y=SSS_FIELD - 1, threshold=2, field=SSS_FIELD, key_id=KEY_ID)


@pytest.fixture(scope="module")
def encrypted():
    return encrypt_share(SHARE, PASSWORD, LABEL)


def _payload(data: bytes) -> dict:
    return json.loads(data)


def _dump(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def _random_b64(size: int) -> str:
    return base64.b64encode(bytes(range(size))).decode("ascii")


@pytest.fixture
def no_kdf(monkeypatch):
    """Fail the test if a key would be derived."""
    def fail(*args, **kwargs):
        raise AssertionError("Argon2id must not run for a malformed file.")
    monkeypatch.setattr(share_encryption, "Argon2id", fail)


# Successful round trips

def test_round_trip_restores_share_and_header(encrypted):
    assert decrypt_share(encrypted, PASSWORD) == SHARE
    assert read_share_header(encrypted) == ShareHeader(KEY_ID, LABEL, DEFAULT_KDF_PARAMS)


def test_file_uses_documented_format_and_defaults(encrypted):
    payload = _payload(encrypted)

    assert set(payload) == {"format", "version", "key_id", "label", "kdf", "cipher", "ciphertext"}
    assert payload["format"] == "sss-share-encrypted"
    assert payload["version"] == 1
    assert payload["key_id"] == KEY_ID
    assert payload["label"] == LABEL
    assert payload["kdf"]["name"] == "argon2id"
    assert (
        payload["kdf"]["time_cost"], payload["kdf"]["memory_cost"], payload["kdf"]["parallelism"]
    ) == (3, 65536, 4)
    assert len(base64.b64decode(payload["kdf"]["salt"])) == 16
    assert payload["cipher"] == {"name": "AES-256-GCM", "nonce": payload["cipher"]["nonce"]}
    assert len(base64.b64decode(payload["cipher"]["nonce"])) == 12
    assert encrypted == dump_canonical_json(payload, MAX_ENCRYPTED_SHARE_BYTES, "Test")


def test_plaintext_share_is_not_visible(encrypted):
    assert format(SHARE.y, "x").encode() not in encrypted
    assert b'"y"' not in encrypted


def test_every_encryption_uses_new_salt_and_nonce(encrypted):
    first = _payload(encrypted)
    second = _payload(encrypt_share(SHARE, PASSWORD, LABEL))

    assert first["kdf"]["salt"] != second["kdf"]["salt"]
    assert first["cipher"]["nonce"] != second["cipher"]["nonce"]
    assert first["ciphertext"] != second["ciphertext"]


def test_password_is_normalized_before_key_derivation():
    nfd_password = unicodedata.normalize("NFD", PASSWORD)
    assert nfd_password != PASSWORD

    data = encrypt_share(SHARE, nfd_password)

    assert decrypt_share(data, PASSWORD) == SHARE


def test_empty_label_is_allowed():
    data = encrypt_share(SHARE, PASSWORD)

    assert read_share_header(data).label == ""


def test_reformatted_file_still_decrypts(encrypted):
    payload = _payload(encrypted)
    reordered = dict(reversed(list(payload.items())))
    reformatted = json.dumps(reordered, indent=4).encode("utf-8")

    assert decrypt_share(reformatted, PASSWORD) == SHARE


# Wrong password and authenticated changes

def test_wrong_password_is_rejected(encrypted):
    with pytest.raises(ShareDecryptionError, match="Incorrect password or damaged"):
        decrypt_share(encrypted, PASSWORD + "!")


def test_decryption_error_is_a_value_error():
    assert issubclass(ShareDecryptionError, ValueError)


@pytest.mark.parametrize(
    "change",
    [
        lambda p: p.update(key_id=OTHER_KEY_ID),
        lambda p: p.update(label="Inna etykieta"),
        lambda p: p["kdf"].update(time_cost=2),
        lambda p: p["kdf"].update(memory_cost=65536 + 1024),
        lambda p: p["kdf"].update(parallelism=2),
        lambda p: p["kdf"].update(salt=_random_b64(16)),
        lambda p: p["cipher"].update(nonce=_random_b64(12)),
    ],
    ids=["key_id", "label", "time_cost", "memory_cost", "parallelism", "salt", "nonce"],
)
def test_change_of_any_plaintext_field_is_detected(encrypted, change):
    payload = _payload(encrypted)
    change(payload)

    with pytest.raises(ShareDecryptionError):
        decrypt_share(_dump(payload), PASSWORD)


@pytest.mark.parametrize(
    "change",
    [
        lambda c: bytes([c[0] ^ 1]) + c[1:],
        lambda c: c[:-1] + bytes([c[-1] ^ 1]),
        lambda c: c[:-1],
        lambda c: c[1:],
        lambda c: c + b"\x00",
    ],
    ids=["first-byte", "tag-byte", "truncated-tag", "truncated-start", "extended"],
)
def test_change_of_ciphertext_is_detected(encrypted, change):
    payload = _payload(encrypted)
    ciphertext = base64.b64decode(payload["ciphertext"])
    payload["ciphertext"] = base64.b64encode(change(ciphertext)).decode("ascii")

    with pytest.raises(ShareDecryptionError):
        decrypt_share(_dump(payload), PASSWORD)


def test_inner_key_id_must_match_header():
    # Build a correctly authenticated file whose header names a different key.
    salt, nonce = bytes(16), bytes(12)
    header = ShareHeader(OTHER_KEY_ID, "", DEFAULT_KDF_PARAMS)
    header_payload = share_encryption._header_payload(
        header, base64.b64encode(salt).decode(), base64.b64encode(nonce).decode(),
    )
    associated_data = dump_canonical_json(header_payload, MAX_ENCRYPTED_SHARE_BYTES, "Test")
    key = share_encryption._derive_key(PASSWORD.encode(), salt, DEFAULT_KDF_PARAMS)
    ciphertext = AESGCM(key).encrypt(nonce, serialize_share(SHARE), associated_data)
    data = dump_canonical_json(
        {**header_payload, "ciphertext": base64.b64encode(ciphertext).decode()},
        MAX_ENCRYPTED_SHARE_BYTES, "Test",
    )

    with pytest.raises(ValueError, match="does not match") as error:
        decrypt_share(data, PASSWORD)
    assert not isinstance(error.value, ShareDecryptionError)


# Malformed files are rejected before key derivation

@pytest.mark.parametrize(
    "change",
    [
        lambda p: p.pop("label"),
        lambda p: p.update(extra=1),
        lambda p: p["kdf"].update(extra=1),
        lambda p: p["cipher"].pop("nonce"),
        lambda p: p.update(format="sss-share"),
        lambda p: p.update(version=2),
        lambda p: p.update(version="1"),
        lambda p: p.update(version=True),
        lambda p: p["kdf"].update(name="scrypt"),
        lambda p: p["cipher"].update(name="AES-128-GCM"),
        lambda p: p.update(kdf=[]),
        lambda p: p.update(key_id=KEY_ID.upper()),
        lambda p: p.update(key_id=KEY_ID[:-1]),
        lambda p: p.update(key_id=1),
        lambda p: p.update(label="x" * (MAX_LABEL_LENGTH + 1)),
        lambda p: p.update(label="a\nb"),
        lambda p: p.update(label="a\u202eb"),
        lambda p: p.update(label=None),
        lambda p: p["kdf"].update(time_cost=0),
        lambda p: p["kdf"].update(time_cost=11),
        lambda p: p["kdf"].update(time_cost=True),
        lambda p: p["kdf"].update(time_cost=3.0),
        lambda p: p["kdf"].update(memory_cost=10 * 1024 * 1024),
        lambda p: p["kdf"].update(memory_cost=8 * 1024),
        lambda p: p["kdf"].update(parallelism=0),
        lambda p: p["kdf"].update(parallelism=17),
        lambda p: p["kdf"].update(salt=_random_b64(15)),
        lambda p: p["kdf"].update(salt=_random_b64(17)),
        lambda p: p["kdf"].update(salt=1),
        lambda p: p["cipher"].update(nonce=_random_b64(16)),
        lambda p: p["cipher"].update(nonce="AAAAAAAAAAAAAAA!"),
        lambda p: p["cipher"].update(nonce=p["cipher"]["nonce"] + "\n"),
        lambda p: p.update(ciphertext=_random_b64(16)),
        lambda p: p.update(ciphertext=""),
    ],
)
def test_malformed_file_is_rejected_without_key_derivation(encrypted, no_kdf, change):
    payload = _payload(encrypted)
    change(payload)

    with pytest.raises(ValueError) as error:
        decrypt_share(_dump(payload), PASSWORD)
    assert not isinstance(error.value, ShareDecryptionError)
    with pytest.raises(ValueError):
        read_share_header(_dump(payload))


def test_non_canonical_base64_is_rejected(encrypted, no_kdf):
    payload = _payload(encrypted)
    salt = payload["kdf"]["salt"]
    assert salt.endswith("==")
    # The last character before padding carries unused bits; changing them keeps
    # the decoded bytes but produces a second encoding.
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    last = alphabet.index(salt[-3])
    payload["kdf"]["salt"] = salt[:-3] + alphabet[last ^ 1] + "=="
    assert base64.b64decode(payload["kdf"]["salt"]) == base64.b64decode(salt)

    with pytest.raises(ValueError, match="canonical"):
        read_share_header(_dump(payload))


def test_duplicate_keys_are_rejected(encrypted, no_kdf):
    duplicated = b'{"label":"other",' + encrypted[1:]

    with pytest.raises(ValueError, match="duplicate"):
        read_share_header(duplicated)


def test_oversized_file_is_rejected(encrypted, no_kdf):
    padded = encrypted + b" " * (MAX_ENCRYPTED_SHARE_BYTES - len(encrypted))
    read_share_header(padded)

    with pytest.raises(ValueError, match="size limit"):
        read_share_header(padded + b" ")


@pytest.mark.parametrize("data", [b"", b"[]", b"null", b"\xff", "{}"])
def test_non_object_input_is_rejected(no_kdf, data):
    with pytest.raises((TypeError, ValueError)):
        read_share_header(data)


def test_decrypt_requires_string_password(encrypted):
    with pytest.raises(TypeError):
        decrypt_share(encrypted, PASSWORD.encode())


# Encryption input validation

def test_short_password_is_rejected_after_normalization():
    # Seven characters in NFC, fourteen code points in NFD.
    password = unicodedata.normalize("NFD", "ąęółśżź")

    with pytest.raises(ValueError, match="at least 8"):
        encrypt_share(SHARE, password)
    encrypt_share(SHARE, "ąęółśżźń")


def test_validate_password_counts_characters_after_normalization():
    with pytest.raises(ValueError, match="at least 8"):
        validate_password(unicodedata.normalize("NFD", "ąęółśżź"))
    assert validate_password(unicodedata.normalize("NFD", "ąęółśżźń")) == "ąęółśżźń"


@pytest.mark.parametrize("password", [b"password123", None, 12345678])
def test_password_must_be_a_string(password):
    with pytest.raises(TypeError):
        encrypt_share(SHARE, password)


@pytest.mark.parametrize(
    ("label", "error"),
    [
        ("x" * (MAX_LABEL_LENGTH + 1), ValueError),
        ("tab\there", ValueError),
        ("\ud800", ValueError),
        ("abc\u202edcba", ValueError),
        ("zero\u200bwidth", ValueError),
        ("\ufeffbom", ValueError),
        ("line\u2028separator", ValueError),
        ("paragraph\u2029separator", ValueError),
        (None, TypeError),
    ],
)
def test_invalid_label_is_rejected(label, error):
    with pytest.raises(error):
        encrypt_share(SHARE, PASSWORD, label)


def test_plaintext_share_file_is_reported_as_unencrypted(no_kdf):
    with pytest.raises(ValueError, match="unencrypted share file"):
        decrypt_share(serialize_share(SHARE), PASSWORD)
    with pytest.raises(ValueError, match="unencrypted share file"):
        read_share_header(serialize_share(SHARE))


def test_longest_label_is_accepted():
    data = encrypt_share(SHARE, PASSWORD, "ż" * MAX_LABEL_LENGTH)

    assert read_share_header(data).label == "ż" * MAX_LABEL_LENGTH


def test_key_id_must_be_a_fingerprint():
    with pytest.raises(ValueError, match="64 lowercase hexadecimal"):
        encrypt_share(replace(SHARE, key_id="test-key"), PASSWORD)


def test_invalid_share_is_rejected():
    with pytest.raises(TypeError):
        encrypt_share((1, 2), PASSWORD)
    with pytest.raises(ValueError):
        encrypt_share(replace(SHARE, x=0), PASSWORD)


# KDF parameters

def test_default_kdf_params_follow_rfc_9106_low_memory_option():
    assert DEFAULT_KDF_PARAMS == KdfParams(time_cost=3, memory_cost=64 * 1024, parallelism=4)


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"time_cost": 0}, ValueError),
        ({"memory_cost": 19 * 1024 - 1}, ValueError),
        ({"memory_cost": 1024 * 1024 + 1}, ValueError),
        ({"parallelism": 17}, ValueError),
        ({"time_cost": True}, TypeError),
        ({"memory_cost": 65536.0}, TypeError),
    ],
)
def test_kdf_params_are_bounded(changes, error):
    with pytest.raises(error):
        KdfParams(**changes)
