"""Password-based encryption of individual SSS shares.

A share is serialized with serialize_share(), encrypted with AES-256-GCM under a key
derived from the share password with Argon2id, and wrapped in a JSON envelope. Every
envelope field except the ciphertext is authenticated as AES-GCM associated data.

Public API: KdfParams, ShareHeader, ShareDecryptionError, encrypt_share,
validate_password, read_share_header and decrypt_share.
"""

import base64
import re
import unicodedata
from dataclasses import dataclass
from secrets import token_bytes

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

from common.crypto.serialization import (
    deserialize_share,
    dump_canonical_json,
    load_strict_json,
    serialize_share,
)
from common.crypto.sss import Share


FORMAT = "sss-share-encrypted"
PLAINTEXT_FORMAT = "sss-share"
VERSION = 1
KDF_NAME = "argon2id"
CIPHER_NAME = "AES-256-GCM"

MAX_ENCRYPTED_SHARE_BYTES = 8192
MAX_LABEL_LENGTH = 64
MIN_PASSWORD_LENGTH = 8

SALT_BYTES = 16
NONCE_BYTES = 12
KEY_BYTES = 32
TAG_BYTES = 16

# Accepted ranges of KDF parameters read from a file. memory_cost is in KiB.
# The lower bounds follow the OWASP minimum; the upper bounds stop a crafted file
# from making the application allocate excessive memory or run for minutes,
# while allowing future updates
TIME_COST_RANGE = (1, 10)
MEMORY_COST_RANGE = (19 * 1024, 1024 * 1024)
PARALLELISM_RANGE = (1, 16)

_LABEL = "Encrypted share"
_FIELDS = {"format", "version", "key_id", "label", "kdf", "cipher", "ciphertext"}
_KDF_FIELDS = {"name", "salt", "time_cost", "memory_cost", "parallelism"}
_CIPHER_FIELDS = {"name", "nonce"}
_KEY_ID_PATTERN = re.compile(r"[0-9a-f]{64}")
# The label is shown before it is authenticated, so characters that are invisible
# or change how the surrounding text is displayed are rejected: control (Cc),
# format (Cf, e.g. bidirectional overrides and zero-width characters), line and
# paragraph separators (Zl, Zp) and surrogates (Cs).
_FORBIDDEN_LABEL_CATEGORIES = {"Cc", "Cf", "Cs", "Zl", "Zp"}


class ShareDecryptionError(ValueError):
    """The password is incorrect or the authenticated share file was modified.

    AES-GCM cannot tell these cases apart, so neither can this error.
    """


@dataclass(frozen=True)
class KdfParams:
    """Argon2id cost parameters stored in an encrypted share file."""
    time_cost: int = 3
    memory_cost: int = 64 * 1024
    parallelism: int = 4

    # check for valid attributes
    def __post_init__(self) -> None:
        for name, (low, high) in (
            ("time_cost", TIME_COST_RANGE),
            ("memory_cost", MEMORY_COST_RANGE),
            ("parallelism", PARALLELISM_RANGE),
        ):
            value = getattr(self, name)
            if type(value) is not int:
                raise TypeError(f"KDF {name} must be an integer.")
            if not low <= value <= high:
                raise ValueError(f"KDF {name} must be between {low} and {high}.")


DEFAULT_KDF_PARAMS = KdfParams()


# used for GUI presentation
@dataclass(frozen=True)
class ShareHeader:
    """Plaintext metadata of an encrypted share, readable without the password."""
    key_id: str
    label: str
    kdf: KdfParams


# parse result
@dataclass(frozen=True)
class _Envelope:
    header: ShareHeader
    associated_data: bytes
    salt: bytes
    nonce: bytes
    ciphertext: bytes


def _validate_key_id(key_id: object) -> str:
    if not isinstance(key_id, str):
        raise TypeError("Key ID must be a string.")
    if _KEY_ID_PATTERN.fullmatch(key_id) is None:
        raise ValueError("Key ID must be 64 lowercase hexadecimal characters.")
    return key_id


def _validate_label(label: object) -> str:
    if not isinstance(label, str):
        raise TypeError("Label must be a string.")
    if len(label) > MAX_LABEL_LENGTH:
        raise ValueError(f"Label must not exceed {MAX_LABEL_LENGTH} characters.")
    if any(unicodedata.category(character) in _FORBIDDEN_LABEL_CATEGORIES for character in label):
        raise ValueError(
            "Label must not contain control, format or separator characters, or surrogates."
        )
    return label


def _normalize_password(password: object) -> str:
    """Return the NFC form, so equivalent Unicode spellings derive the same key."""
    if not isinstance(password, str):
        raise TypeError("Password must be a string.")
    return unicodedata.normalize("NFC", password)


def validate_password(password: object) -> str:
    """Return the NFC form of a new share password, or raise if it is too short.

    The length is counted after normalization, as encrypt_share counts it, so a
    caller can check a password before doing any work that depends on it.
    """
    normalized_password = _normalize_password(password)
    if len(normalized_password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must have at least {MIN_PASSWORD_LENGTH} characters.")
    return normalized_password


def _derive_key(password: bytes, salt: bytes, params: KdfParams) -> bytes:
    return Argon2id(
        salt=salt,
        length=KEY_BYTES,
        iterations=params.time_cost,
        lanes=params.parallelism,
        memory_cost=params.memory_cost,
    ).derive(password)


def _b64encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _b64decode(value: object, name: str) -> bytes:
    """Decode canonical padded base64, so each byte string has one accepted encoding."""
    if not isinstance(value, str):
        raise ValueError(f"Encrypted share {name} must be a base64 string.")
    try:
        decoded = base64.b64decode(value, validate=True)
    except ValueError:
        raise ValueError(f"Encrypted share {name} must be valid base64.") from None
    if _b64encode(decoded) != value:
        raise ValueError(f"Encrypted share {name} must be canonical base64.")
    return decoded


def _require_fields(value: object, fields: set[str], name: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError(f"Encrypted share {name} must contain exactly the version 1 fields.")
    return value


def _header_payload(header: ShareHeader, salt: str, nonce: str) -> dict[str, object]:
    """Return every envelope field except the ciphertext, i.e. the associated data."""
    return {
        "format": FORMAT,
        "version": VERSION,
        "key_id": header.key_id,
        "label": header.label,
        "kdf": {
            "name": KDF_NAME,
            "salt": salt,
            "time_cost": header.kdf.time_cost,
            "memory_cost": header.kdf.memory_cost,
            "parallelism": header.kdf.parallelism,
        },
        "cipher": {"name": CIPHER_NAME, "nonce": nonce},
    }


def _parse_envelope(data: bytes) -> _Envelope:
    payload = load_strict_json(data, MAX_ENCRYPTED_SHARE_BYTES, _LABEL)
    if isinstance(payload, dict) and payload.get("format") == PLAINTEXT_FORMAT:
        raise ValueError("This is an unencrypted share file; only encrypted share files are accepted.")
    payload = _require_fields(payload, _FIELDS, "JSON")
    if payload["format"] != FORMAT:
        raise ValueError("Unsupported encrypted share format.")
    if type(payload["version"]) is not int or payload["version"] != VERSION:
        raise ValueError("Unsupported encrypted share version.")

    kdf = _require_fields(payload["kdf"], _KDF_FIELDS, "KDF")
    if kdf["name"] != KDF_NAME:
        raise ValueError("Unsupported key derivation function.")
    cipher = _require_fields(payload["cipher"], _CIPHER_FIELDS, "cipher")
    if cipher["name"] != CIPHER_NAME:
        raise ValueError("Unsupported cipher.")

    try:
        header = ShareHeader(
            key_id=_validate_key_id(payload["key_id"]),
            label=_validate_label(payload["label"]),
            kdf=KdfParams(
                time_cost=kdf["time_cost"],
                memory_cost=kdf["memory_cost"],
                parallelism=kdf["parallelism"],
            ),
        )
    except TypeError as error:
        raise ValueError(str(error)) from None

    salt = _b64decode(kdf["salt"], "salt")
    if len(salt) != SALT_BYTES:
        raise ValueError(f"Encrypted share salt must be {SALT_BYTES} bytes.")
    nonce = _b64decode(cipher["nonce"], "nonce")
    if len(nonce) != NONCE_BYTES:
        raise ValueError(f"Encrypted share nonce must be {NONCE_BYTES} bytes.")
    ciphertext = _b64decode(payload["ciphertext"], "ciphertext")
    if len(ciphertext) <= TAG_BYTES:
        raise ValueError("Encrypted share ciphertext is too short.")

    # Rebuild the associated data from the parsed values; the strict field checks
    # above ensure this is exactly what the writer authenticated.
    associated_data = dump_canonical_json(
        _header_payload(header, kdf["salt"], cipher["nonce"]),
        MAX_ENCRYPTED_SHARE_BYTES, _LABEL,
    )
    return _Envelope(header, associated_data, salt, nonce, ciphertext)


def encrypt_share(share: Share, password: str, label: str = "") -> bytes:
    """Return the encrypted JSON file contents for one share.

    The share key ID must be a public-key fingerprint. A new salt and nonce are
    generated on every call, so the same inputs never produce the same output.
    """
    plaintext = serialize_share(share)
    _validate_key_id(share.key_id)
    _validate_label(label)
    normalized_password = validate_password(password)

    salt = token_bytes(SALT_BYTES)
    nonce = token_bytes(NONCE_BYTES)
    header = ShareHeader(key_id=share.key_id, label=label, kdf=DEFAULT_KDF_PARAMS)
    header_payload = _header_payload(header, _b64encode(salt), _b64encode(nonce))
    associated_data = dump_canonical_json(header_payload, MAX_ENCRYPTED_SHARE_BYTES, _LABEL)

    key = _derive_key(normalized_password.encode("utf-8"), salt, header.kdf)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, associated_data)
    return dump_canonical_json(
        {**header_payload, "ciphertext": _b64encode(ciphertext)},
        MAX_ENCRYPTED_SHARE_BYTES, _LABEL,
    )


def read_share_header(data: bytes) -> ShareHeader:
    """Validate an encrypted share file and return its plaintext metadata.

    No password is needed. The returned values are not authenticated until the file
    has been decrypted successfully.
    """
    return _parse_envelope(data).header


def decrypt_share(data: bytes, password: str) -> Share:
    """Decrypt and validate one share.

    Raises ShareDecryptionError for an incorrect password or a modified file, and
    ValueError for a file that is malformed before decryption.
    """
    envelope = _parse_envelope(data)
    password_bytes = _normalize_password(password).encode("utf-8")
    key = _derive_key(password_bytes, envelope.salt, envelope.header.kdf)
    try:
        plaintext = AESGCM(key).decrypt(
            envelope.nonce, envelope.ciphertext, envelope.associated_data,
        )
    except InvalidTag:
        raise ShareDecryptionError("Incorrect password or damaged share file.") from None

    share = deserialize_share(plaintext)
    if share.key_id != envelope.header.key_id:
        raise ValueError("Encrypted share key ID does not match its contents.")
    return share
