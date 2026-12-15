"""Synthetic keys and shares shared by the common and client tests."""

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from common.crypto.keys import SSS_FIELD
from common.crypto.sss import Share


@pytest.fixture
def key_pair():
    private_key = ec.derive_private_key(67, ec.SECP256R1())
    return private_key, private_key.public_key()


@pytest.fixture
def share():
    return Share(1, 8, 2, SSS_FIELD, "test-key")
