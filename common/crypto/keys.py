"""Generate ECDSA key pair"""

from hashlib import sha256

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


CURVE = ec.SECP256R1()
SSS_FIELD = CURVE.group_order


def validate_curve(curve: ec.EllipticCurve) -> None:
    """Reject invalid curve arguments and curves other than P-256."""
    if not isinstance(curve, ec.EllipticCurve):
        raise TypeError("Curve must be an elliptic curve.")
    if curve.name != CURVE.name:
        raise ValueError(f"Unsupported elliptic curve: {curve.name}.")


def generate_key_pair() -> tuple[ec.EllipticCurvePrivateKey, ec.EllipticCurvePublicKey]:
    """Return a new ECDSA key pair on P-256."""
    private_key = ec.generate_private_key(CURVE)
    return private_key, private_key.public_key()


def private_key_to_value(
    private_key: ec.EllipticCurvePrivateKey,
) -> int:
    """Convert a private key object to an integer."""
    if not isinstance(private_key, ec.EllipticCurvePrivateKey):
        raise TypeError("Private key must be an ECDSA private key.")
    return private_key.private_numbers().private_value


def int_to_private_key(private_value: int) -> ec.EllipticCurvePrivateKey:
    """Restore a P-256 private key from its scalar."""
    return ec.derive_private_key(private_value, CURVE)


def public_key_to_fingerprint(
    public_key: ec.EllipticCurvePublicKey,
) -> str:
    """Return an SHA-256 fingerprint of an ECDSA public key."""
    if not isinstance(public_key, ec.EllipticCurvePublicKey):
        raise TypeError("Public key must be an ECDSA public key.")

    public_key_bytes = public_key.public_bytes(
        encoding=Encoding.X962,
        format=PublicFormat.UncompressedPoint,
    )
    fingerprint_input = public_key.curve.name.encode("ascii") + b":" + public_key_bytes
    return sha256(fingerprint_input).hexdigest()


def validate_private_key(
    private_key: ec.EllipticCurvePrivateKey,
    expected_public_key: ec.EllipticCurvePublicKey,
) -> None:
    """Reject a private key that does not match the expected public key."""
    if not isinstance(private_key, ec.EllipticCurvePrivateKey):
        raise TypeError("Private key must be an ECDSA private key.")
    if not isinstance(expected_public_key, ec.EllipticCurvePublicKey):
        raise TypeError("Expected public key must be an ECDSA public key.")
    if private_key.public_key().public_numbers() != expected_public_key.public_numbers():
        raise ValueError("Reconstructed key does not match the expected public key.")
