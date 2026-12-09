# Storage module

## Scope

Reading local documents, importing and exporting detached ECDSA signatures and
public keys, and reading and exporting SSS share files, either encrypted with a
password or as plaintext JSON.

All functions accept `str` or `os.PathLike[str]` paths, including `pathlib.Path`.
Export functions create new files without overwriting existing destinations;
their parent directories must already exist. File extensions are conventions,
not validation rules.

## File representations

| Content | In Python | On disk |
| --- | --- | --- |
| Document | `bytes` | Original file bytes, with no decoding or normalization. |
| Signature | `bytes` | Detached DER-encoded ECDSA signature containing the signature integers `r` and `s`. |
| Public key | `ec.EllipticCurvePublicKey` | PEM-encoded SubjectPublicKeyInfo, including the curve identifier and public point. |
| Encrypted share | `Share` | UTF-8 JSON envelope with the share encrypted under its password (`sss-share-encrypted`, version 1). |
| Plaintext share | `Share` | UTF-8 JSON using the version 1 share contract (`sss-share`). |

Public-key exports use the `BEGIN PUBLIC KEY` and `END PUBLIC KEY` PEM markers.
Signature files contain only the DER signature; the document, public key, and
hash algorithm are supplied separately when verifying.

The `Share` dataclass and JSON fields, types, and validation rules are defined in
[Share representation](crypto.md#share-representation), and the encrypted
format in [Share encryption](crypto.md#share-encryption). Storage delegates
encoding, encryption and decoding to `common.crypto`.

## Document functions

### `read_document`

Reads document bytes from a local file.

```python
read_document(
    path: str | PathLike[str],
) -> bytes
```

| Parameter | Type | Description |
| --- | --- | --- |
| `path` | `str` or `PathLike[str]` | Path to the document, for example a string or `pathlib.Path`. |

**Returns:** The complete file contents as bytes. An empty file returns `b""`.
Binary data and line endings are preserved unchanged.

**Errors:** Propagates file access errors such as `FileNotFoundError`,
`IsADirectoryError`, and `PermissionError`. Unsupported path types raise
`TypeError`.

**Security:** The complete file is loaded into memory without a size limit.
Signing and verification must use the exact bytes returned by this function.

## Signature functions

### `read_signature`

Reads a DER-encoded ECDSA signature from a local file.

```python
read_signature(
    path: str | PathLike[str],
) -> bytes
```

| Parameter | Type | Description |
| --- | --- | --- |
| `path` | `str` or `PathLike[str]` | Path to the signature file, for example `document.pdf.sig`. |

**Returns:** The original signature bytes after validating DER encoding with
`decode_dss_signature()`. The signature is not re-encoded.

**Errors:** Raises `ValueError` for empty or malformed DER signatures.
Propagates filesystem errors such as `FileNotFoundError`, `IsADirectoryError`
and `PermissionError`. Unsupported path types raise `TypeError`.

**Security:** DER validation only checks the encoding. Pass the returned bytes
with the document bytes and a trusted public key to `verify()` to check signature
validity. The complete signature file is loaded into memory.

### `export_signature`

Exports a DER-encoded ECDSA signature to a new binary file.

```python
export_signature(
    path: str | PathLike[str],
    signature: bytes,
) -> None
```

| Parameter | Type | Description |
| --- | --- | --- |
| `path` | `str` or `PathLike[str]` | Destination for the signature, for example `document.pdf.sig`. |
| `signature` | `bytes` | DER-encoded ECDSA signature returned by `sign()`. |

**Input constraints:** The destination must not exist and its parent directory
must already exist. The signature must have valid DER encoding.

**Returns:** `None`. The signature bytes are written unchanged to the output file.
Type and DER validation happen before the destination is created. The file is
created exclusively; existing paths, including symbolic links, are rejected. If
writing or closing fails, the function attempts to remove the file it just
created and propagates the original error.

**Errors:** Raises `TypeError` for a non-bytes signature and `ValueError` for
malformed DER. Existing destinations raise `FileExistsError`; other filesystem
errors propagate. Unsupported path types raise `TypeError`.

**Security:** Export validates the DER encoding. Use `verify()` with the document
and trusted public key to check signature validity before exporting.

## Key functions

### `import_public_key`

Imports an ECDSA public key from a PEM file.

```python
import_public_key(
    path: str | PathLike[str],
) -> ec.EllipticCurvePublicKey
```

| Parameter | Type | Description |
| --- | --- | --- |
| `path` | `str` or `PathLike[str]` | Path to the PEM public key, for example `public.pem`. |

**Input constraints:** The file must contain a PEM-encoded EC public key on
P-256 (`secp256r1`).

**Returns:** An ECDSA public key object usable with `verify()` and
`public_key_to_fingerprint()`. The curve and public coordinates are loaded from
the file; the caller does not supply a curve argument.

**Errors:** Raises `ValueError` for empty or malformed PEM, private-key PEM or
a curve other than P-256. Raises `TypeError` for a loaded public key that is not
an EC key, or for an unsupported path type. Library `UnsupportedAlgorithm`
errors and filesystem errors such as `FileNotFoundError`, `IsADirectoryError`
and `PermissionError` propagate.

**Security:** Importing validates the key type and curve, but does not authenticate
the owner.

### `export_public_key`

Exports an ECDSA public key to a new PEM file.

```python
export_public_key(
    path: str | PathLike[str],
    public_key: ec.EllipticCurvePublicKey,
) -> None
```

| Parameter | Type | Description |
| --- | --- | --- |
| `path` | `str` or `PathLike[str]` | Destination for the public key, for example `public.pem`. |
| `public_key` | `ec.EllipticCurvePublicKey` | Public key corresponding to the signing private key. |

**Input constraints:** The destination must not exist and its parent directory
must already exist. The argument must be an `ec.EllipticCurvePublicKey`.
Export does not apply the P-256 restriction used by `import_public_key()`.

**Returns:** `None`. Writes a PEM-encoded SubjectPublicKeyInfo public key,
including curve information, with the `BEGIN PUBLIC KEY` header. The private
scalar is not included. Type validation and serialization happen before the
destination is created. The file is created exclusively; existing paths,
including symbolic links, are rejected. If writing or closing fails, the
function attempts to remove the file it just created and propagates the
original error.

**Errors:** Raises `TypeError` when `public_key` is not an ECDSA public key,
including when a private key is supplied. Existing destinations raise
`FileExistsError`; other filesystem errors propagate. Unsupported path types
raise `TypeError`. Errors from the library's public-key serialization propagate.

**Security:** Public keys can be shared, but their origin must be trusted before
verification. Exporting a key does not authenticate its owner.

## Encrypted share functions

These functions read and write share files in the encrypted format documented
in [Share encryption](crypto.md#share-encryption). The demo uses them for every
share it saves or reads, with the `.share` extension.

### `read_share_header`

Reads the plaintext metadata of an encrypted share file without a password.

```python
read_share_header(
    path: str | PathLike[str],
) -> ShareHeader
```

| Parameter | Type | Description |
| --- | --- | --- |
| `path` | `str` or `PathLike[str]` | Path to one encrypted share file, for example `share-1.share`. |

**Input constraints:** The file must contain one version 1 encrypted share,
at most `MAX_ENCRYPTED_SHARE_BYTES = 8192` bytes long.

**Returns:** A `ShareHeader` with the key ID, label and KDF parameters, as
returned by `common.crypto.share_encryption.read_share_header()`. At most 8193
bytes are read, so a larger file is rejected without loading it completely.

**Errors:** Raises `ValueError` for an oversized or malformed file. A plaintext
`sss-share` JSON file is reported as unencrypted. Unsupported path types raise `TypeError`.
Filesystem errors such as `FileNotFoundError`, `IsADirectoryError` and
`PermissionError` propagate.

**Security:** The header is not authenticated until the file is decrypted.
Use it to show the user which share a file holds, not to make trust decisions.

### `read_encrypted_share`

Reads and decrypts one encrypted share file.

```python
read_encrypted_share(
    path: str | PathLike[str],
    password: str,
) -> Share
```

| Parameter | Type | Description |
| --- | --- | --- |
| `path` | `str` or `PathLike[str]` | Path to one encrypted share file. |
| `password` | `str` | Password of this share. |

**Input constraints:** As for `read_share_header()`.

**Returns:** The decrypted and validated `Share`. The file is read with the same
8193-byte bound.

**Errors:** Raises `ShareDecryptionError`, a subclass of `ValueError`, for an
incorrect password or a modified file. Raises `ValueError` for an oversized or
malformed file, which is rejected before the key is derived, or for a share
whose key ID differs from the header's. A non-string password or an unsupported
path type raises `TypeError`. Filesystem errors propagate.

**Security:** The caller must still check the share's key ID against a trusted
public key before using it for reconstruction.

### `export_encrypted_share`

Encrypts one share with its password and exports it to a new file.

```python
export_encrypted_share(
    path: str | PathLike[str],
    share: Share,
    password: str,
    label: str = "",
) -> None
```

| Parameter | Type | Description |
| --- | --- | --- |
| `path` | `str` or `PathLike[str]` | Destination for one share, for example `share-1.share`. |
| `share` | `Share` | Share whose key ID is a public-key fingerprint. |
| `password` | `str` | Password protecting this share, at least 8 characters after NFC normalization. |
| `label` | `str` | Optional description, at most 64 characters, readable without the password. |

**Input constraints:** The destination must not exist and its parent directory
must already exist. The share, password and label must be accepted by
`encrypt_share()`.

**Returns:** `None`. Writes the bytes returned by `encrypt_share()` unchanged.
Validation, key derivation and encryption happen before the destination is
created. The file is then created as by `export_share()`: exclusively, with
mode `0o600` requested on POSIX, and removed again if writing or closing fails.

**Errors:** Propagates `TypeError` and `ValueError` from `encrypt_share()` for
an invalid share, key ID, label or password. Existing destinations raise
`FileExistsError`; other filesystem errors propagate. Cleanup errors are
suppressed so that they do not replace the original error.

**Security:** The share is protected by its password and by AES-GCM
authentication. The label and key ID are stored in plaintext.

## Plaintext share functions

These functions read and write the plaintext JSON representation documented in
[crypto.md](crypto.md#share-representation). The application and the demo do
not use them; they remain for tests and for tools that handle shares in memory.

### `read_share`

Reads one plaintext JSON share file and validates its contents.

```python
read_share(
    path: str | PathLike[str],
) -> Share
```

| Parameter | Type | Description |
| --- | --- | --- |
| `path` | `str` or `PathLike[str]` | Path to one share file, for example `share-1.json`. |

**Input constraints:** The file must contain one version 1 share JSON object
encoded as UTF-8, at most `MAX_SHARE_JSON_BYTES = 4096` bytes long. The share's
field must be the P-256 group order.

**Returns:** A validated `Share` object returned by `deserialize_share()`.
The file is opened in binary mode and read up to 4097 bytes, allowing files
exceeding the 4096-byte limit to be rejected without loading them completely.

**Errors:** Raises `ValueError` for oversized files or contents rejected by
`deserialize_share()`, including invalid UTF-8, malformed JSON, unsupported
metadata, or out-of-range share values. Unsupported path types raise
`TypeError`. Filesystem errors such as `FileNotFoundError`, `IsADirectoryError`,
and `PermissionError` propagate.

**Security:** The file contains a plaintext share. Successful reading checks
its structure and values, including the P-256 field; the caller must check its
key ID against a trusted public key before using it for reconstruction.

### `export_share`

Validates and exports one share to a new plaintext JSON file.

```python
export_share(
    path: str | PathLike[str],
    share: Share,
) -> None
```

| Parameter | Type | Description |
| --- | --- | --- |
| `path` | `str` or `PathLike[str]` | Destination for one share, for example `share-1.json`. |
| `share` | `Share` | Share accepted by `serialize_share()`. |

**Input constraints:** The destination must not exist and its parent directory
must already exist. The share must satisfy the version 1 JSON contract,
including the P-256 field, coordinate ranges, and the 4096-byte encoded limit.

**Returns:** `None`. Writes the bytes returned by `serialize_share()` unchanged.
Validation and serialization happen before the destination is created.
The file is created exclusively using `O_CREAT | O_EXCL`; an existing path,
including a symbolic link, is rejected. On POSIX, creation requests mode `0o600`
(owner read/write), subject to the process umask. If opening the file object,
writing or closing fails, the function closes the descriptor if needed, attempts
to remove the newly created file and propagates the original error.

**Errors:** Propagates `TypeError` or `ValueError` from `serialize_share()` for
invalid share types, values, metadata, or encoded size. A key ID that cannot be
UTF-8 encoded raises `UnicodeEncodeError`, a subclass of `ValueError`.
Unsupported path types raise `TypeError`. Existing destinations raise
`FileExistsError`; other filesystem errors propagate. Cleanup errors are
suppressed so that they do not replace the original error.

**Security:** File permissions restrict access on POSIX, but the file remains
plaintext and has no integrity protection. Use `export_encrypted_share()` for
shares that are stored.

## Tests

Run the suite from the repository root in the configured virtual environment:

```sh
python3 -m pytest client/tests -q
```

| Test module | Contract covered |
| --- | --- |
| [test_documents.py](../client/tests/test_documents.py) | Empty files, arbitrary binary bytes, mixed line endings, and string/Path input. |
| [test_public_key_storage.py](../client/tests/test_public_key_storage.py) | PEM identity for string and `Path` arguments, rejection of other curves and key types, validation before creation, existing-file and symlink protection, write/close cleanup, and preservation of the original error when cleanup fails. |
| [test_signature_storage.py](../client/tests/test_signature_storage.py) | Exact DER byte round trips, malformed DER rejection, validation before creation, existing-file and symlink protection, write/close cleanup, and preservation of the original error when cleanup fails. |
| [test_encrypted_share_storage.py](../client/tests/test_encrypted_share_storage.py) | Encrypted round trips for string and `Path` arguments, no plaintext share in the file, wrong passwords, detection of a modified label, POSIX owner-only permissions, existing-file and symlink protection, validation before creation, write/close cleanup, bounded reads of oversized files, and rejection of plaintext share files. |
| [test_share_storage.py](../client/tests/test_share_storage.py) | Plaintext share round trips, POSIX owner-only permissions, existing-path protection, write/close cleanup, descriptor cleanup, preservation of the original error when cleanup fails, input validation, and bounded reads of oversized files. |
| [test_demo_generation.py](../client/tests/test_demo_generation.py) | New and existing directories, owner-only parent directories, removal of created parent directories after failure, output collisions reported before any password prompt, repeated generation, cleanup of failed public-key/share exports, preservation of directories created by another process, shares encrypted with the entered passwords and labelled, rejection of short (also after NFC normalization) and mismatched passwords before any key or file is created, and end of input or Ctrl+C at a password prompt. |
| [test_demo_signing.py](../client/tests/test_demo_signing.py) | Local generate/sign/verify flow, default and explicit signature destinations, invalid shares, wrong passwords and modified share files named in the error, missing, repeated, plaintext and malformed share files rejected before any password prompt, Ctrl+C at a password prompt, modified verification inputs, and CLI exit codes. |


## Integration limits

- Signature files contain only the detached DER signature. The document, trusted
  public key and ECDSA/SHA-256 algorithm contract are supplied separately.
- Importing a public key does not authenticate its source. The application must
  establish trust before using it for signature verification or share validation.
- Encrypted share files are protected only by their passwords, which the user
  must not lose: a share cannot be recovered without its password. The label
  and key ID are readable by anyone who has the file.
- Documents, signatures, and public-key files are loaded completely into memory
  without size limits. Share-file reads are bounded by the size limit of their
  format.
- Signature, public-key and share exports attempt cleanup after output failures.
  Cleanup can fail, and removing a plaintext share file does not guarantee that
  its bytes are erased from storage.
- There is no private-key import or export function. The demo persists the
  public key and individual shares, then reconstructs the private key for signing.
