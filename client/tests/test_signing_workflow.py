"""Integration of document bytes, serialized SSS shares, and ECDSA."""

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from common.crypto.keys import (
    SSS_FIELD,
    int_to_private_key,
    private_key_to_value,
    public_key_to_fingerprint,
    validate_private_key,
)
from common.crypto.serialization import deserialize_share, serialize_share
from common.crypto.signatures import sign, verify
from common.crypto.sss import reconstruct_secret, split_secret
from client.app.storage.documents import read_document


@pytest.mark.parametrize("use_maximum_scalar", [False, True])
def test_serialized_shares_reconstruct_key_and_sign_document(tmp_path, use_maximum_scalar):
    scalar = SSS_FIELD - 1 if use_maximum_scalar else 1
    original = ec.derive_private_key(scalar, ec.SECP256R1())
    public_key = original.public_key()
    path = tmp_path / "document.bin"
    path.write_bytes(b"\x00\xff\r\nDocument\n")
    document = read_document(path)
    shares = split_secret(scalar, 3, 5, SSS_FIELD, public_key_to_fingerprint(public_key))
    selected = [deserialize_share(serialize_share(shares[index])) for index in (4, 0, 2)]

    restored = int_to_private_key(reconstruct_secret(selected))

    assert private_key_to_value(restored) == scalar
    validate_private_key(restored, public_key)
    signature = sign(restored, document)
    assert verify(public_key, document, signature)
    assert not verify(public_key, document + b"changed", signature)
