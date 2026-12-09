"""Generate key pair and encrypted shares, sign documents using saved shares or verify signatures."""

import argparse
import sys
import unicodedata
from contextlib import suppress
from getpass import getpass
from pathlib import Path

from cryptography.exceptions import UnsupportedAlgorithm

from common.crypto.keys import (
    SSS_FIELD,
    generate_key_pair,
    int_to_private_key,
    private_key_to_value,
    public_key_to_fingerprint,
    validate_private_key,
)
from common.crypto.share_encryption import ShareDecryptionError, validate_password
from common.crypto.signatures import sign, verify
from common.crypto.sss import Share, reconstruct_secret, split_secret
from client.app.storage.documents import read_document
from client.app.storage.keys import export_public_key, import_public_key
from client.app.storage.shares import (
    export_encrypted_share,
    read_encrypted_share,
    read_share_header,
)
from client.app.storage.signatures import export_signature, read_signature


def _create_directories(directory: Path) -> list[Path]:
    """Create missing directories with owner-only access and return those created here."""
    missing = [path for path in (directory, *directory.parents) if not path.exists()]
    created = []
    try:
        for path in reversed(missing):
            try:
                path.mkdir(mode=0o700)
            except FileExistsError:
                # Another process may have created it; it is not ours to remove.
                pass
            else:
                created.append(path)
        if not directory.is_dir():
            raise FileExistsError(f"Output path {directory} is not a directory.")
    except BaseException:
        for path in reversed(created):
            with suppress(OSError):
                path.rmdir()
        raise
    return created


def _ask_new_password(share_path: Path) -> str:
    """Ask twice for a new share password and check it before any key exists."""
    password = validate_password(getpass(f"New password for {share_path.name}: "))
    repeated = unicodedata.normalize("NFC", getpass(f"Repeat the password for {share_path.name}: "))
    if repeated != password:
        raise ValueError(f"Passwords for {share_path.name} do not match.")
    return password


def _generate_key_file(output_directory: Path, threshold: int, share_count: int) -> None:
    """Generate a key pair and shares, and export the public key and encrypted shares to files."""
    if not 1 <= threshold <= share_count:
        raise ValueError("Threshold and share count must satisfy 1 <= threshold <= share_count.")

    public_key_path = output_directory / "public.pem"
    share_paths = [output_directory / f"share-{i}.share" for i in range(1, share_count + 1)]
    # Report a collision before asking for passwords; exclusive creation still
    # guards against files that appear later.
    for path in (public_key_path, *share_paths):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Output file {path} already exists.")
    passwords = [_ask_new_password(path) for path in share_paths]

    created_directories = _create_directories(output_directory)

    private_key = None
    shares = []
    exported_paths = []

    try:
        # Generate key pair and shares
        private_key, public_key = generate_key_pair()
        shares = split_secret(
            secret=private_key_to_value(private_key),
            threshold=threshold,
            share_count=share_count,
            field=SSS_FIELD,
            key_id=public_key_to_fingerprint(public_key)
        )
        export_public_key(public_key_path, public_key)
        exported_paths.append(public_key_path)
        for index, path in enumerate(share_paths):
            export_encrypted_share(
                path, shares[index], passwords[index],
                label=f"Demo share {index + 1} of {share_count}",
            )
            exported_paths.append(path)


    except BaseException:
        # Remove new outputs without replacing the original error if cleanup fails.
        for path in exported_paths:
            with suppress(OSError):
                path.unlink(missing_ok=True)
        for directory in reversed(created_directories):
            with suppress(OSError):
                directory.rmdir()
        raise   # reraise the exception
    finally:
        # Clear protected data
        del private_key
        shares.clear()
        passwords.clear()

    print(f"Generated a P-256 key with a threshold of {threshold} and {share_count} shares.")
    print(f"PEM public key: {public_key_path}")
    for path in share_paths:
        print(f"Share: {path}")


def _check_share_files(share_paths: list[Path]) -> None:
    """Reject missing, repeated or unencrypted share files before asking for any password."""
    seen = set()
    for path in share_paths:
        resolved = path.resolve()
        if resolved in seen:
            raise ValueError(f"Share file {path} is given more than once.")
        seen.add(resolved)
        try:
            read_share_header(path)
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from None


def _read_share(path: Path) -> Share:
    """Ask for the password of one share file and decrypt it, naming the file on failure."""
    try:
        return read_encrypted_share(path, getpass(f"Password for {path}: "))
    except ShareDecryptionError:
        raise ShareDecryptionError(f"Incorrect password or damaged share file: {path}") from None


def _sign_document(document_path: Path, public_key_path: Path, share_paths: list[Path], output_path: Path) -> None:
    """Sign a document using a reconstructed key from shares."""
    if output_path.exists() or output_path.is_symlink():
        raise FileExistsError(f"Output file {output_path} already exists.")

    document = read_document(document_path)
    public_key = import_public_key(public_key_path)
    expected_key_id = public_key_to_fingerprint(public_key)
    shares = []

    _check_share_files(share_paths)
    try:
        for path in share_paths:
            shares.append(_read_share(path))
        if any(share.key_id != expected_key_id for share in shares):
            raise ValueError("Shares do not match the supplied public key.")
        restored_key = int_to_private_key(reconstruct_secret(shares))
        try:
            validate_private_key(restored_key, public_key)  # validate the reconstructed key against the public key
            signature = sign(restored_key, document)
        finally:
            del restored_key
    finally:
        shares.clear()

    if not verify(public_key, document, signature):
        raise ValueError("Verification failed for the generated signature.")
    export_signature(output_path, signature)
    print(f"Key reconstructed and validated using {len(share_paths)} shares.")
    print(f"DER signature: {output_path}")


def main(argv: list[str] | None = None) -> int:
    # top-level parser
    parser = argparse.ArgumentParser(description=__doc__)

    # subparsers
    actions = parser.add_subparsers(dest="action", required=True)

    # generating parser
    generating = actions.add_parser(name="generate", help="Generate a pair of keys and export the public key and password-encrypted shares.")
    generating.add_argument("output_directory", type=Path, help="Directory to store the generated public key with shares.")
    generating.add_argument("--threshold", type=int, default=3, help="Minimum shares required to reconstruct the key (default: 3).")
    generating.add_argument("--shares", type=int, default=5, help="Number of shares to generate (default: 5).")

    # signing parser
    signing = actions.add_parser(name="sign", help="Sign a document using a reconstructed key from shares.")
    signing.add_argument("document_path", type=Path, help="Path to the document to sign.")
    signing.add_argument("public_key_path", type=Path, help="Path to the public key file, used to validate the reconstructed key.")
    signing.add_argument("share_paths", type=Path, nargs="+", help="Share paths used for the key reconstruction")
    signing.add_argument(
        "--output", type=Path,
        help="Signature destination (default: DOCUMENT_NAME.sig in the working directory).",
    )

    # verification parser
    verification = actions.add_parser(name="verify", help="Verify a document using a signature and public key.")
    verification.add_argument("document_path", type=Path, help="Path to the document to verify.")
    verification.add_argument("signature_path", type=Path, help="Path to the signature file.")
    verification.add_argument("public_key_path", type=Path, help="Path to the public key file used to verify the signature.")

    args = parser.parse_args(argv)

    try:
        if args.action == "generate":
            _generate_key_file(args.output_directory, args.threshold, args.shares)
            return 0
        elif args.action == "sign":
            _sign_document(
                document_path=args.document_path,
                public_key_path=args.public_key_path,
                share_paths=args.share_paths,
                output_path=(
                    args.output
                    if args.output is not None
                    else Path(args.document_path.name + ".sig")
                ),
            )
            return 0
        elif args.action == "verify":
            valid = verify(
                public_key=import_public_key(args.public_key_path),
                document_bytes=read_document(args.document_path),
                signature=read_signature(args.signature_path)
            )
            if valid:
                print("Signature is valid.")
                return 0
            else:
                print("Signature is INVALID.")
                return 1
    except EOFError:
        print("Error: No password was entered.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        # getpass leaves the cursor after the prompt.
        print("\nCancelled.", file=sys.stderr)
        return 130
    except (OSError, ValueError, TypeError, UnsupportedAlgorithm) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2



if __name__ == "__main__":
    raise SystemExit(main())
