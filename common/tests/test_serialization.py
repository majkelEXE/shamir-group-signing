"""Versioned share JSON preserves values and rejects malformed input."""

import json
from dataclasses import replace

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from common.crypto.keys import SSS_FIELD
from common.crypto.serialization import (
    MAX_SHARE_JSON_BYTES,
    deserialize_share,
    dump_canonical_json,
    load_strict_json,
    serialize_share,
)
from common.crypto.sss import Share


def test_round_trip_preserves_large_coordinates_and_wire_schema():
    field = SSS_FIELD
    share = Share(field - 1, field - 2, 3, field, "test-key")

    encoded = serialize_share(share)

    assert deserialize_share(encoded) == share
    assert json.loads(encoded) == {
        "format": "sss-share", "version": 1, "curve": "secp256r1",
        "x": format(share.x, "x"), "y": format(share.y, "x"),
        "threshold": 3, "field": format(field, "x"), "key_id": "test-key",
    }


def test_zero_y_threshold_one_and_unicode_key_id_round_trip(share):
    share = replace(share, y=0, threshold=1, key_id="klucz-żółć")

    assert deserialize_share(serialize_share(share)) == share


def test_decoder_accepts_whitespace_and_different_field_order(share):
    payload = json.loads(serialize_share(share))
    reordered = dict(reversed(list(payload.items())))

    assert deserialize_share(json.dumps(reordered, indent=2).encode("utf-8")) == share


@pytest.mark.parametrize("value", [None, {}])
def test_serializer_requires_share_object(value):
    with pytest.raises(TypeError):
        serialize_share(value)


@pytest.mark.parametrize(
    "attribute,value",
    [
        ("x", True), ("y", True), ("threshold", True), ("field", True),
        ("x", 1.0), ("threshold", "1"), ("field", None),
    ],
)
def test_serializer_requires_integer_numeric_fields(share, attribute, value):
    with pytest.raises(TypeError):
        serialize_share(replace(share, **{attribute: value}))


@pytest.mark.parametrize(
    "change",
    [
        {"x": 0}, {"x": ec.SECP256R1().group_order},
        {"y": -1}, {"y": ec.SECP256R1().group_order},
        {"threshold": 0}, {"threshold": ec.SECP256R1().group_order},
        {"field": 17}, {"field": ec.SECP384R1().group_order},
        {"field": ec.SECP521R1().group_order},
        {"key_id": ""}, {"key_id": "\ud800"},
    ],
)
def test_serializer_rejects_invalid_values(share, change):
    with pytest.raises(ValueError):
        serialize_share(replace(share, **change))


def test_serializer_requires_string_key_id(share):
    with pytest.raises(TypeError):
        serialize_share(replace(share, key_id=123))


@pytest.mark.parametrize("value", ["{}", bytearray(b"{}")])
def test_decoder_requires_bytes(value):
    with pytest.raises(TypeError):
        deserialize_share(value)


@pytest.mark.parametrize(
    "encoded",
    [
        b"", b"{} trailing", b"\xff", b"[]", b"null", b"NaN",
        b"[" * 1500 + b"]" * 1500,
    ],
)
def test_decoder_rejects_malformed_or_nonobject_json(encoded):
    with pytest.raises(ValueError):
        deserialize_share(encoded)


@pytest.mark.parametrize(
    "change",
    [
        {"format": "other"},
        {"version": 2}, {"version": True}, {"version": 1.0},
        {"curve": "secp256k1"}, {"curve": "secp384r1"}, {"curve": "secp521r1"},
        {"curve": []},
        {"threshold": True}, {"threshold": 2.0}, {"threshold": 0},
        {"key_id": ""}, {"key_id": None}, {"key_id": "\ud800"},
        {"x": "0"}, {"field": "11"},
    ],
)
def test_decoder_rejects_invalid_metadata_and_values(share, change):
    payload = json.loads(serialize_share(share))
    payload.update(change)

    with pytest.raises(ValueError):
        deserialize_share(json.dumps(payload).encode("utf-8"))


@pytest.mark.parametrize("curve", [ec.SECP384R1(), ec.SECP521R1()])
def test_decoder_rejects_consistent_share_on_other_curve(share, curve):
    payload = json.loads(serialize_share(share))
    payload.update(curve=curve.name, field=format(curve.group_order, "x"))

    with pytest.raises(ValueError):
        deserialize_share(json.dumps(payload).encode("utf-8"))


@pytest.mark.parametrize("value", ["", "01", "A", "0x1", "+1", "-1", " 1", "1_0", 1, True, "1" * 65])
def test_decoder_rejects_noncanonical_hex(share, value):
    payload = json.loads(serialize_share(share))
    payload["x"] = value

    with pytest.raises(ValueError):
        deserialize_share(json.dumps(payload).encode("utf-8"))


@pytest.mark.parametrize("attribute", ["y", "field"])
def test_hex_validation_applies_to_remaining_integer_strings(share, attribute):
    payload = json.loads(serialize_share(share))
    payload[attribute] = "01"

    with pytest.raises(ValueError):
        deserialize_share(json.dumps(payload).encode("utf-8"))


@pytest.mark.parametrize("attribute", ["x", "y"])
def test_decoder_rejects_coordinates_at_field_boundary(share, attribute):
    payload = json.loads(serialize_share(share))
    payload[attribute] = payload["field"]

    with pytest.raises(ValueError):
        deserialize_share(json.dumps(payload).encode("utf-8"))


@pytest.mark.parametrize(
    "attribute", ["format", "version", "curve", "x", "y", "threshold", "field", "key_id"]
)
def test_decoder_rejects_missing_fields(share, attribute):
    payload = json.loads(serialize_share(share))
    del payload[attribute]

    with pytest.raises(ValueError):
        deserialize_share(json.dumps(payload).encode("utf-8"))


def test_decoder_rejects_extra_fields(share):
    payload = json.loads(serialize_share(share))
    payload["share_set_id"] = "not-supported"

    with pytest.raises(ValueError):
        deserialize_share(json.dumps(payload).encode("utf-8"))


def test_decoder_rejects_duplicate_identity_field(share):
    encoded = b'{"key_id":"other-key",' + serialize_share(share)[1:]

    with pytest.raises(ValueError, match="duplicate"):
        deserialize_share(encoded)


def test_codec_enforces_size_boundary(share):
    encoded = serialize_share(share)
    at_limit = encoded + b" " * (MAX_SHARE_JSON_BYTES - len(encoded))

    assert deserialize_share(at_limit) == share
    with pytest.raises(ValueError, match="size limit"):
        deserialize_share(at_limit + b" ")
    with pytest.raises(ValueError, match="size limit"):
        serialize_share(replace(share, key_id="k" * MAX_SHARE_JSON_BYTES))


def test_canonical_json_is_independent_of_key_order():
    first = dump_canonical_json({"b": 1, "a": {"d": "ż", "c": 2}}, 100, "Test")
    second = dump_canonical_json({"a": {"c": 2, "d": "ż"}, "b": 1}, 100, "Test")

    assert first == second == '{"a":{"c":2,"d":"ż"},"b":1}'.encode("utf-8")


def test_canonical_json_enforces_size_limit_with_label():
    encoded = dump_canonical_json({"a": 1}, 7, "Test")

    assert len(encoded) == 7
    with pytest.raises(ValueError, match="^Test JSON exceeds the size limit"):
        dump_canonical_json({"a": 1}, 6, "Test")


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b'{"a":{"b":1,"b":2}}', "^Test JSON must not contain duplicate keys"),
        (b'{"a":-Infinity}', "^Test JSON must not contain non-finite numbers"),
        (b'{"a":"\xff"}', "^Test data must be valid UTF-8 JSON"),
        (b"[" * 100_000 + b"]" * 100_000, "^Test data must be valid UTF-8 JSON"),
    ],
)
def test_strict_json_rejects_unsafe_input_with_label(data, message):
    with pytest.raises(ValueError, match=message):
        load_strict_json(data, len(data), "Test")


def test_strict_json_enforces_size_limit_with_label():
    assert load_strict_json(b"{} ", 3, "Test") == {}
    with pytest.raises(ValueError, match="^Test JSON exceeds the size limit"):
        load_strict_json(b"{}  ", 3, "Test")


def test_strict_json_requires_bytes():
    with pytest.raises(TypeError, match="^Test JSON must be bytes"):
        load_strict_json(bytearray(b"{}"), 10, "Test")
