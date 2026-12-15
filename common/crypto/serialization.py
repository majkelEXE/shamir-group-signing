"""Encode and decode individual SSS shares"""

import json
import re

from common.crypto.keys import CURVE, SSS_FIELD
from common.crypto.sss import Share


MAX_SHARE_JSON_BYTES = 4096

_JSON_FIELDS = {"format", "version", "curve", "x", "y", "threshold", "field", "key_id"}
_MAX_HEX_DIGITS = len(format(SSS_FIELD, "x"))


def dump_canonical_json(payload: dict[str, object], max_bytes: int, label: str) -> bytes:
    """Return compact UTF-8 JSON with sorted keys, rejecting output over max_bytes.

    Equal payloads always produce identical bytes.
    """
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    if len(encoded) > max_bytes:
        raise ValueError(f"{label} JSON exceeds the size limit.")
    return encoded


def load_strict_json(data: bytes, max_bytes: int, label: str) -> object:
    """Parse UTF-8 JSON bytes, rejecting oversized input, duplicate keys and NaN or infinities."""
    if not isinstance(data, bytes):
        raise TypeError(f"{label} JSON must be bytes.")
    if len(data) > max_bytes:
        raise ValueError(f"{label} JSON exceeds the size limit.")

    def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"{label} JSON must not contain duplicate keys.")
            result[key] = value
        return result

    def reject_constant(value: str) -> None:
        raise ValueError(f"{label} JSON must not contain non-finite numbers.")

    try:
        return json.loads(
            data.decode("utf-8"), object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise ValueError(f"{label} data must be valid UTF-8 JSON.") from None


def _validate_share(share: Share) -> None:
    """Reject a share that is malformed or not defined over the P-256 group order."""
    if not isinstance(share, Share):
        raise TypeError("Share must be a Share object.")
    for value in (share.x, share.y, share.threshold, share.field):
        if type(value) is not int:
            raise TypeError("Share coordinates, threshold and field must be integers.")
    if share.field != SSS_FIELD:
        raise ValueError("Share field must be the P-256 group order.")
    if not 1 <= share.threshold < share.field:
        raise ValueError("Share threshold must be between 1 and field minus 1.")
    if not 1 <= share.x < share.field or not 0 <= share.y < share.field:
        raise ValueError("Share coordinates must be in the field range.")
    if not isinstance(share.key_id, str):
        raise TypeError("Key ID must be a string.")
    if not share.key_id:
        raise ValueError("Key ID must not be empty.")
    share.key_id.encode("utf-8")


def serialize_share(share: Share) -> bytes:
    """Return plaintext JSON bytes for one P-256 share."""
    _validate_share(share)
    payload = {
        "format": "sss-share",
        "version": 1,
        "curve": CURVE.name,
        "x": format(share.x, "x"),
        "y": format(share.y, "x"),
        "threshold": share.threshold,
        "field": format(share.field, "x"),
        "key_id": share.key_id,
    }
    return dump_canonical_json(payload, MAX_SHARE_JSON_BYTES, "Share")


def _decode_hex(value: object) -> int:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= _MAX_HEX_DIGITS
        or re.fullmatch(r"0|[1-9a-f][0-9a-f]*", value) is None
    ):
        raise ValueError("Share integers must be canonical lowercase hexadecimal strings.")
    return int(value, 16)


def deserialize_share(data: bytes) -> Share:
    """Validate plaintext UTF-8 JSON and restore a Share object."""
    payload = load_strict_json(data, MAX_SHARE_JSON_BYTES, "Share")
    if not isinstance(payload, dict) or set(payload) != _JSON_FIELDS:
        raise ValueError("Share JSON must contain exactly the version 1 fields.")
    if payload["format"] != "sss-share":
        raise ValueError("Unsupported share format.")
    if type(payload["version"]) is not int or payload["version"] != 1:
        raise ValueError("Unsupported share version.")
    if payload["curve"] != CURVE.name:
        raise ValueError("Unsupported elliptic curve.")
    share = Share(
        x=_decode_hex(payload["x"]),
        y=_decode_hex(payload["y"]),
        threshold=payload["threshold"],
        field=_decode_hex(payload["field"]),
        key_id=payload["key_id"],
    )
    try:
        _validate_share(share)
    except (TypeError, ValueError):
        raise ValueError("Invalid share values or metadata.") from None
    return share
