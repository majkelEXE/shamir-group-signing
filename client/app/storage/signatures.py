"""Read and export detached ECDSA signatures as raw DER files."""

from contextlib import suppress
from os import PathLike
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature


def _require_valid_der_signature(signature: bytes) -> None:
    """Raise ValueError if the signature is not a valid DER-encoded ECDSA signature."""
    try:
        decode_dss_signature(signature)
    except ValueError:
        raise ValueError("Signature is not a valid DER-encoded ECDSA signature.") from None


def read_signature(path: str | PathLike[str]) -> bytes:
    """Read DER-encoded signature bytes, rejecting malformed encoding."""
    signature = Path(path).read_bytes()
    _require_valid_der_signature(signature) # check encoding validity
    return signature


def export_signature(path: str | PathLike[str], signature: bytes) -> None:
    """Save a DER-encoded ECDSA signature without overwriting an existing file."""
    if not isinstance(signature, bytes):
        raise TypeError("Signature must be bytes.")
    # Check the encoding before creating a file; this does not verify the signature.
    _require_valid_der_signature(signature)
    destination = Path(path)
    # Only clean up after exclusive creation has succeeded.
    output = destination.open("xb")
    try:
        with output:
            output.write(signature)
    except BaseException:
        with suppress(OSError):
            destination.unlink(missing_ok=True)
        raise
