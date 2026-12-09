# Cryptographic module

## Scope

ECDSA key generation and validation, share serialization, password-based share
encryption, document signing, signature verification, SSS splitting and key
reconstruction.

The signing workflow reconstructs the complete private key from SSS shares on
the server, then uses that key for ECDSA signing.

## Signature functions

### `sign`

Signs document bytes using ECDSA with SHA-256.

```python
sign(
    private_key: ec.EllipticCurvePrivateKey,
    document_bytes: bytes,
) -> bytes
```

| Parameter        | Type                         | Description                                          |
| ---------------- | ---------------------------- | ---------------------------------------------------- |
| `private_key`    | `ec.EllipticCurvePrivateKey` | Private key used to sign the document.               |
| `document_bytes` | `bytes`                      | Document content to sign. Empty bytes are supported. |

**Returns:** A DER-encoded ECDSA signature as bytes. The curve comes from the supplied key.

**Errors:** Raises `TypeError` when `private_key` is not an ECDSA private key or `document_bytes` is not `bytes`.

**Security:** The function hashes the document internally using SHA-256.

### `verify`

Verifies an ECDSA/SHA-256 signature against document bytes and a public key.

```python
verify(
    public_key: ec.EllipticCurvePublicKey,
    document_bytes: bytes,
    signature: bytes,
) -> bool
```

| Parameter        | Type                        | Description                                         |
| ---------------- | --------------------------- | --------------------------------------------------- |
| `public_key`     | `ec.EllipticCurvePublicKey` | Public key used to verify the signature.            |
| `document_bytes` | `bytes`                     | Document content whose signature is being verified. |
| `signature`      | `bytes`                     | DER-encoded ECDSA signature.                        |

**Returns:** `True` for a valid signature; `False` for an invalid or malformed signature, a changed document, or an unrelated public key.

**Errors:** Raises `TypeError` when `public_key` is not an ECDSA public key, or when `document_bytes` or `signature` is not `bytes`.

**Security:** Verification checks that the signature matches the document and
supplied public key.

## Key functions

### `generate_key_pair`

Generates a new ECDSA private key on P-256 and its corresponding public key.

```python
generate_key_pair() -> tuple[ec.EllipticCurvePrivateKey, ec.EllipticCurvePublicKey]
```


**Returns:** A tuple containing the private key and public key.

**Security:** The returned private key must be kept secret.

### `private_key_to_value`

Extracts the private scalar as an integer for Shamir splitting.

```python
private_key_to_value(
    private_key: ec.EllipticCurvePrivateKey,
) -> int
```

| Parameter     | Type                         | Description                                 |
| ------------- | ---------------------------- | ------------------------------------------- |
| `private_key` | `ec.EllipticCurvePrivateKey` | Private key whose scalar will be extracted. |

**Returns:** The private scalar as an integer.

**Errors:** Raises `TypeError` when `private_key` is not an ECDSA private key.

**Security:** The integer contains the complete private key material, which cannot be exposed.

### `int_to_private_key`

Restores a P-256 private key from an integer scalar.

```python
int_to_private_key(
    private_value: int,
) -> ec.EllipticCurvePrivateKey
```

| Parameter | Type | Description |
| --- | --- | --- |
| `private_value` | `int` | Private scalar, for example one reconstructed from shares. |

**Input constraints:** `private_value` must be an integer between 1 and `SSS_FIELD - 1`.

**Returns:** A P-256 private key object for the supplied scalar.

**Errors:** The underlying library raises `TypeError` for noninteger scalars and
`ValueError` for nonpositive scalars or values that produce an invalid key.
The function delegates scalar validation to the library rather than explicitly checking
the full scalar range.

**Security:** The restored key must be validated against a trusted public key.

### `CURVE` and `SSS_FIELD`

Constants describing the supported curve.

| Constant | Type | Value |
| --- | --- | --- |
| `CURVE` | `ec.EllipticCurve` | `ec.SECP256R1()`, the P-256 curve. |
| `SSS_FIELD` | `int` | `CURVE.group_order`, the SSS field modulus. |

`SSS_FIELD` is the curve's prime group order. Every valid private scalar is in
`[1, SSS_FIELD)` (not the modulus of the elliptic curve's
coordinate field).

### `public_key_to_fingerprint`

Creates the `key_id` used in SSS share metadata from an ECDSA public key.

```python
public_key_to_fingerprint(
    public_key: ec.EllipticCurvePublicKey,
) -> str
```


| Parameter    | Type                        | Description                                                |
| ------------ | --------------------------- | ---------------------------------------------------------- |
| `public_key` | `ec.EllipticCurvePublicKey` | Public key associated with the private scalar being split. |

**Returns:** A 64-character lowercase hexadecimal SHA-256 fingerprint computed
from `curve.name.encode("ascii") + b":" + public_key_bytes`, where
`public_key_bytes` is the uncompressed X9.62 point encoding. The curve name is
part of the fingerprint input.

**Errors:** Raises `TypeError` when `public_key` is not an ECDSA public key.

**Security:** The fingerprint identifies the public key without exposing the
private scalar.

### `validate_private_key`

Checks that a private key produces the expected public key, comparing the curve
and public coordinates.

```python
validate_private_key(
    private_key: ec.EllipticCurvePrivateKey,
    expected_public_key: ec.EllipticCurvePublicKey,
) -> None
```

| Parameter             | Type                         | Description                                                  |
| --------------------- | ---------------------------- | ------------------------------------------------------------ |
| `private_key`         | `ec.EllipticCurvePrivateKey` | Private key to validate after reconstruction.                |
| `expected_public_key` | `ec.EllipticCurvePublicKey`  | Trusted public key associated with the original signing key. |

**Returns:** `None`

**Errors:** Raises `TypeError` when `private_key` is not an ECDSA private key
or `expected_public_key` is not an ECDSA public key. Raises `ValueError` with the
message `Reconstructed key does not match the expected public key.` if the keys
differ.

### `validate_curve`

Checks that a curve is P-256.

```python
validate_curve(
    curve: ec.EllipticCurve,
) -> None
```

| Parameter | Type | Description |
| --- | --- | --- |
| `curve` | `ec.EllipticCurve` | Curve to check, for example the curve of an imported public key. |

**Returns:** `None` for P-256 (`secp256r1`).

**Errors:** Raises `TypeError` for a non-elliptic-curve argument and
`ValueError` for any other curve.


## Share representation

### Dataclass: `Share`

`common.crypto.sss.Share` is a frozen dataclass with the following fields:

```python
@dataclass(frozen=True)
class Share:
    x: int
    y: int
    threshold: int
    field: int
    key_id: str
```

| Field | Type | Description |
| --- | --- | --- |
| `x` | `int` | Nonzero share coordinate. Must satisfy `1 <= x < field`; coordinates must be distinct within a reconstruction. |
| `y` | `int` | Polynomial value at `x`, reduced modulo `field`. Must satisfy `0 <= y < field`; zero is allowed. |
| `threshold` | `int` | Minimum number of distinct shares required for reconstruction (`k`). |
| `field` | `int` | Prime modulus used for SSS arithmetic. For ECDSA keys, use `SSS_FIELD`. |
| `key_id` | `str` | Nonempty key identifier. The application uses `public_key_to_fingerprint(public_key)`. |

The object contains one polynomial point `(x, y)` and its reconstruction metadata.
Its fields cannot be reassigned. The constructor does not validate types or
values; validation occurs in the functions that consume shares.

The total share count (`n`), curve name, participant identity, and share-set
identifier are not stored in `Share`. The serialization layer accepts only
`SSS_FIELD` as `field` and always writes `"secp256r1"` as the curve name. In
these modules a `key_id` identifies a signing key, not a
particular split of that key; the application relies on the server never
splitting a key twice (see [Integration limits](#integration-limits)). SSS and
serialization accept any nonempty string as `key_id`; they do not enforce the
fingerprint's length or hexadecimal syntax.

### Serialization: version 1 JSON

`common.crypto.serialization.serialize_share()` encodes one `Share` as a
UTF-8 JSON object. `deserialize_share()` restores it. The object must contain
exactly these eight fields:

| JSON field  | JSON type | Value or constraint                                                                           |
| ----------- | --------- | --------------------------------------------------------------------------------------------- |
| `format`    | string    | Exactly `"sss-share"`.                                                                        |
| `version`   | integer   | Exactly `1`; `true` and `1.0` are rejected.                                                   |
| `curve`     | string    | Exactly `"secp256r1"` (P-256).                                                                |
| `x`         | string    | `Share.x` as canonical lowercase hexadecimal; `1 <= x < field`.                               |
| `y`         | string    | `Share.y` as canonical lowercase hexadecimal; `0 <= y < field`.                               |
| `threshold` | integer   | `Share.threshold`; `1 <= threshold < field`. Booleans and floating-point values are rejected. |
| `field`     | string    | `Share.field` as canonical lowercase hexadecimal; must equal the P-256 group order.           |
| `key_id`    | string    | `Share.key_id`, preserved unchanged; must be nonempty and encodable as UTF-8.                 |

`x`, `y`, and `field` are strings to preserve large integers in JSON consumers.
Their syntax is `0|[1-9a-f][0-9a-f]*`: no `0x` prefix, uppercase letters, signs,
whitespace, or leading zeros. Zero is encoded as `"0"`. Each hexadecimal string
is limited to 64 digits, the length of the P-256 group order; the field and
coordinate checks still enforce the exact ranges.

The JSON input and output are limited to `MAX_SHARE_JSON_BYTES = 4096` bytes,
including whitespace. Missing, extra, or duplicate fields are rejected, as are
`NaN` and infinities. The serializer sorts object keys, omits optional whitespace,
and writes Unicode as UTF-8. The deserializer accepts other field orders,
whitespace, and valid JSON string escapes.

Example:
The following share

```python
from common.crypto.keys import SSS_FIELD
from common.crypto.sss import Share

share = Share(
    x=1,
    y=8,
    threshold=2,
    field=SSS_FIELD,
    key_id="example-key",
)
```

has the following JSON representation, formatted here for readability:

```json
{
  "curve": "secp256r1",
  "field": "ffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551",
  "format": "sss-share",
  "key_id": "example-key",
  "threshold": 2,
  "version": 1,
  "x": "1",
  "y": "8"
}
```

`"example-key"` illustrates an accepted identifier; application shares use the
public-key fingerprint instead.

**Security:** This JSON contains a plaintext share. Serialization provides no
encryption, integrity protection, or peer authentication. Share files written by
the demo encrypt this JSON as described in [Share encryption](#share-encryption).

## SSS functions

Defined in `common.crypto.sss`.

### `split_secret`

Splits an integer secret into `share_count` Shamir shares.

```python
split_secret(
    secret: int,
    threshold: int,
    share_count: int,
    field: int,
    key_id: str,
) -> list[Share]
```

| Parameter | Type | Description |
| --- | --- | --- |
| `secret` | `int` | Secret to split; for ECDSA, the scalar returned by `private_key_to_value()`. |
| `threshold` | `int` | Required number of shares (`k`). |
| `share_count` | `int` | Total number of shares to generate (`n`). |
| `field` | `int` | Prime SSS modulus; use `SSS_FIELD` for an ECDSA key. |
| `key_id` | `str` | Nonempty identifier shared by all generated shares. |

**Input constraints:** `1 <= secret < field` and
`1 <= threshold <= share_count < field`. Numeric arguments must be Python
integers; booleans are rejected. The caller must supply a prime `field`;
the implementation checks only its type and that it is greater than 1.

**Returns:** A list of `share_count` `Share` objects with distinct randomly
selected nonzero `x` coordinates and matching `threshold`, `field`, and `key_id`.
The polynomial degree is exactly `threshold - 1`, with a nonzero leading
coefficient when the degree is positive. A threshold of `1` uses a constant
polynomial, so each share contains the secret as its `y` value.

**Errors:** Raises `TypeError` for invalid argument types and `ValueError` for
invalid ranges or an empty key ID.

**Security:** Coefficients and coordinates use `secrets.randbelow()`. Keep the
secret and returned shares out of logs and unprotected persistent storage.

### `reconstruct_secret`

Reconstructs an integer secret by Lagrange interpolation at `x = 0`.

```python
reconstruct_secret(
    shares: list[Share],
) -> int
```

| Parameter | Type | Description |
| --- | --- | --- |
| `shares` | `list[Share]` | Shares used for reconstruction; tuples, generators, and non-`Share` elements are rejected. |

**Input constraints:** The list must be nonempty and contain at least
`threshold` shares with matching `threshold`, `field`, and nonempty `key_id`.
Numeric fields must be Python integers, excluding booleans; `threshold >= 1`
and `field > 1`. Each share must satisfy `1 <= x < field` and
`0 <= y < field`. Complete duplicates and repeated `x` coordinates are rejected.
As with splitting, primality is the caller's responsibility.

**Returns:** An integer in `[0, field)`, calculated using every supplied share.
For compatible, unmodified shares from `split_secret()`, this is the original
secret. The function neither restores an ECDSA object nor validates the scalar
against an expected public key.

**Errors:** Raises `TypeError` for a non-list argument, non-`Share` elements,
or invalid numeric types. Raises `ValueError` for an empty list, insufficient
shares, incompatible metadata, invalid ranges, duplicate shares or coordinates,
or an empty or non-string key ID. Invalid dataclass fields that cannot be hashed
can also raise `TypeError` during duplicate detection.

**Security:** Metadata checks do not prove that a share is honest or that all
shares came from the same split. Before signing, compare the shares' key IDs
with a trusted public key's fingerprint and their fields with `SSS_FIELD`,
restore the scalar with `int_to_private_key()`, and call
`validate_private_key()`.

## Share serialization functions

Defined in `common.crypto.serialization`. Both functions use the version 1
JSON contract above. Unlike the general SSS functions, they accept only
`SSS_FIELD`, the P-256 group order, as the field.

### `serialize_share`

Validates a `Share` and encodes it as plaintext UTF-8 JSON bytes.

```python
serialize_share(
    share: Share,
) -> bytes
```

| Parameter | Type | Description |
| --- | --- | --- |
| `share` | `Share` | Share with values satisfying the version 1 JSON constraints. |

**Returns:** Compact JSON bytes containing exactly the eight version 1 fields.
The curve name is always `"secp256r1"`; the input object is not modified.

**Errors:** Raises `TypeError` for a non-`Share` input, invalid numeric types
(including booleans), or a non-string key ID. Raises `ValueError` for a field
other than the P-256 group order, out-of-range values, an empty key ID, or
output exceeding 4096 bytes.
A key ID that cannot be UTF-8 encoded raises `UnicodeEncodeError`, a subclass of
`ValueError`.

**Security:** The returned bytes contain the share in plaintext. This function
does not check the key ID against a public key or authenticate the share.

### `deserialize_share`

Validates plaintext UTF-8 JSON bytes and restores one `Share` object.

```python
deserialize_share(
    data: bytes,
) -> Share
```

| Parameter | Type | Description |
| --- | --- | --- |
| `data` | `bytes` | One UTF-8 JSON object satisfying the version 1 contract, at most 4096 bytes long. |

**Returns:** A `Share` with `x`, `y`, and `field` converted back to Python
integers. The envelope fields `format`, `version`, and `curve` are validated
but are not stored in the returned object.

**Errors:** Raises `TypeError` when `data` is not `bytes`, including `str` and
`bytearray`. Raises `ValueError` for invalid UTF-8 or JSON, excessive size or
nesting, missing, extra, or duplicate fields, unsupported format, version, or
curve, invalid hexadecimal values, or invalid share values or metadata,
including a field other than the P-256 group order.

**Security:** Successful decoding establishes structural validity, not the
share's origin, integrity, or association with a trusted public key.

## Share encryption

Defined in `common.crypto.share_encryption`. Each share is protected with its
own password. Files have a JSON envelope: the share is serialized with
`serialize_share()` and encrypted with AES-256-GCM, using a 256-bit key derived
from the password with Argon2id. Every envelope field except the ciphertext is
authenticated as AES-GCM associated data.

### Encrypted file format: version 1

The file is a UTF-8 JSON object of at most `MAX_ENCRYPTED_SHARE_BYTES = 8192`
bytes, containing exactly these fields:

| JSON field | JSON type | Value or constraint |
| --- | --- | --- |
| `format` | string | Exactly `"sss-share-encrypted"`. |
| `version` | integer | Exactly `1`; `true` and `1.0` are rejected. |
| `key_id` | string | Public-key fingerprint: exactly 64 lowercase hexadecimal characters. Must equal the `key_id` of the encrypted share. |
| `label` | string | Description for the user, at most `MAX_LABEL_LENGTH = 64` characters. Characters that are invisible or change how text is displayed are rejected: control (`Cc`), format (`Cf`, e.g. `U+202E` or zero-width characters), line and paragraph separators (`Zl`, `Zp`) and surrogates (`Cs`). May be empty. |
| `kdf` | object | Exactly `name`, `salt`, `time_cost`, `memory_cost` and `parallelism`. |
| `kdf.name` | string | Exactly `"argon2id"`. |
| `kdf.salt` | string | 16 random bytes, canonical padded base64. |
| `kdf.time_cost` | integer | Argon2id iterations, `1` to `10`. |
| `kdf.memory_cost` | integer | Argon2id memory in KiB, `19456` (19 MiB) to `1048576` (1 GiB). |
| `kdf.parallelism` | integer | Argon2id lanes, `1` to `16`. |
| `cipher` | object | Exactly `name` and `nonce`. |
| `cipher.name` | string | Exactly `"AES-256-GCM"`. |
| `cipher.nonce` | string | 12 random bytes, canonical padded base64. |
| `ciphertext` | string | AES-GCM output of the version 1 share JSON, with the 16-byte tag appended, canonical padded base64. |

New files use `DEFAULT_KDF_PARAMS`: `time_cost=3`, `memory_cost=65536` (64 MiB)
and `parallelism=4`, the second recommended option of RFC 9106. The KDF ranges
are checked before any key is derived: the lower bounds follow the OWASP
minimum, and the upper bounds stop a crafted file from making the application
allocate excessive memory or run for minutes, while leaving room to raise the
defaults later.

The associated data is the envelope without `ciphertext`, encoded as compact
UTF-8 JSON with sorted keys. The reader rebuilds it from the parsed values, so a
file whose whitespace or field order changed still decrypts, while a changed
value is detected. The writer produces the same canonical form. Base64 values
must be canonical, so each byte string has exactly one accepted encoding.

Example, formatted here for readability, with shortened base64 values:

```json
{
  "cipher": {"name": "AES-256-GCM", "nonce": "q1Xb...=="},
  "ciphertext": "8Zk3...",
  "format": "sss-share-encrypted",
  "kdf": {
    "memory_cost": 65536,
    "name": "argon2id",
    "parallelism": 4,
    "salt": "J2c0...==",
    "time_cost": 3
  },
  "key_id": "3f6a...c91e",
  "label": "Demo share 1 of 5",
  "version": 1
}
```

### Passwords

Passwords are Python strings. Before deriving a key, they are normalized to
Unicode NFC and encoded as UTF-8, so the same visible password produces the same
key whether the input method composes characters (`ą` as `U+0105`) or decomposes
them (`a` followed by `U+0328`). A new password must have at least
`MIN_PASSWORD_LENGTH = 8` characters, counted after normalization. Decryption
does not check the length: any string is tried, and a wrong one fails as a wrong
password.

### Types

`KdfParams` is a frozen dataclass with the fields `time_cost`, `memory_cost`
(KiB) and `parallelism`. Its defaults are those of `DEFAULT_KDF_PARAMS`.
Creating it raises `TypeError` for a value that is not an `int` (booleans
included) and `ValueError` for a value outside the ranges above.

`ShareHeader` is a frozen dataclass with the fields `key_id: str`,
`label: str` and `kdf: KdfParams`. It holds the plaintext metadata of an
encrypted file, so the application can show which share a file holds before
asking for its password.

`ShareDecryptionError` is a subclass of `ValueError` raised when AES-GCM
authentication fails. AES-GCM cannot tell an incorrect password from a modified
file, so neither can this error. Catching `ValueError` also catches it.

### `validate_password`

Checks a new share password, so a caller can reject it before doing any work
that depends on it, such as generating a key.

```python
validate_password(
    password: object,
) -> str
```

| Parameter | Type | Description |
| --- | --- | --- |
| `password` | `str` | Password entered for a new share. |

**Returns:** The NFC form of the password. `encrypt_share()` applies the same
check, so validating first is optional, but it lets the caller report a short
password early.

**Errors:** Raises `TypeError` for a non-string password and `ValueError` for
a password shorter than 8 characters after normalization.

### `encrypt_share`

Encrypts one share and returns the contents of its file.

```python
encrypt_share(
    share: Share,
    password: str,
    label: str = "",
) -> bytes
```

| Parameter | Type | Description |
| --- | --- | --- |
| `share` | `Share` | Share accepted by `serialize_share()`, whose `key_id` is a public-key fingerprint. |
| `password` | `str` | Password protecting this share; checked with `validate_password()`. |
| `label` | `str` | Optional description shown before decryption. |

**Returns:** Compact UTF-8 JSON bytes in the version 1 encrypted format. A new
salt and nonce are generated with `secrets.token_bytes()` on every call, so the
same inputs never produce the same output. Files are always written with
`DEFAULT_KDF_PARAMS`.

**Errors:** Propagates `TypeError` and `ValueError` from `serialize_share()`.
Raises `TypeError` for a non-string key ID, label or password, and `ValueError`
for a key ID that is not a fingerprint, an invalid label or a short password.

**Security:** Key derivation deliberately takes about 64 MiB of memory and a
noticeable fraction of a second. The password and the derived key are not
stored. Python cannot guarantee that their memory is erased.

### `read_share_header`

Validates an encrypted file and returns its plaintext metadata without a
password.

```python
read_share_header(
    data: bytes,
) -> ShareHeader
```

| Parameter | Type | Description |
| --- | --- | --- |
| `data` | `bytes` | Contents of one encrypted share file. |

**Returns:** A `ShareHeader` with the file's key ID, label and KDF parameters.

**Errors:** Raises `TypeError` when `data` is not `bytes`, and `ValueError` for
a file that does not follow the version 1 format: invalid UTF-8 or JSON,
duplicate, missing or extra fields, an unsupported format, version, KDF or
cipher, out-of-range KDF parameters, an invalid key ID or label, non-canonical
base64, wrong salt or nonce lengths, a ciphertext no longer than the tag, or
more than 8192 bytes. A plaintext `sss-share` file is rejected with a message
saying that it is unencrypted.

**Security:** The header is not authenticated until the file has been decrypted
successfully. Treat the label and key ID returned here as unverified input.

### `decrypt_share`

Decrypts and validates one share.

```python
decrypt_share(
    data: bytes,
    password: str,
) -> Share
```

| Parameter | Type | Description |
| --- | --- | --- |
| `data` | `bytes` | Contents of one encrypted share file. |
| `password` | `str` | Password of this share. |

**Returns:** The decrypted `Share`, validated with `deserialize_share()`.

**Errors:** The file is validated as in `read_share_header()` before any key
is derived, so a malformed file raises `ValueError` without the cost of
Argon2id. A non-string password raises `TypeError`. An incorrect password or a
change to any authenticated field or to the ciphertext raises
`ShareDecryptionError`. A decrypted share whose `key_id` differs from the
header's raises `ValueError`.

**Security:** Successful decryption proves that the file was written by someone
who knew the password and was not changed afterwards. It does not prove that the
share belongs to a trusted public key: compare its key ID with the key's
fingerprint before reconstruction, as for any share.

## Tests

Run the suite from the repository root in the configured virtual environment:

```sh
python3 -m pytest common/tests client/tests/test_signing_workflow.py -q
```

| Test module | Contract covered |
| --- | --- |
| [test_keys.py](../common/tests/test_keys.py) | P-256 key-pair generation, scalar conversion, invalid scalar types, scalar boundaries, the `SSS_FIELD` value, rejection of other curves, fixed fingerprint vectors, rejection of unrelated keys, and key-type checks in conversion and validation. |
| [test_sss.py](../common/tests/test_sss.py) | Public splitting and reconstruction APIs, independent polynomial vectors, every sufficient subset of small share sets, thresholds from 1 to n, and malformed or incompatible shares. |
| [test_signatures.py](../common/tests/test_signatures.py) | ECDSA/SHA-256 interoperability in both directions, empty and binary documents, tampering, unrelated keys, malformed DER, and invalid API argument roles. |
| [test_serialization.py](../common/tests/test_serialization.py) | Version 1 JSON schema, large integers, rejection of shares on other curves, canonical hexadecimal values, metadata validation, duplicate fields, Unicode, and the exact size boundary. |
| [test_share_encryption.py](../common/tests/test_share_encryption.py) | Round trips, the documented file format and default KDF parameters, a new salt and nonce on every call, NFC password normalization and length counting, reformatted files, wrong passwords, detection of a change to any authenticated field or the ciphertext, a mismatched inner key ID, plaintext share files reported as unencrypted, rejection of malformed, non-canonical, duplicate-key and oversized files before key derivation, and label (including invisible and bidirectional formatting characters), key ID and KDF parameter bounds. |
| [test_signing_workflow.py](../client/tests/test_signing_workflow.py) | Binary document reading, serialized-share reconstruction, public-key validation, signing, verification, and changed-document rejection at the minimum and maximum valid scalars. |


## Integration limits

- Public keys used to identify shares, validate reconstruction, and verify
  signatures must come from a trusted application source. These helpers do not
  establish that trust.
- The share format has no share-set identifier. The server generates a new
  key for every group and never splits the same key twice, so `key_id`
  identifies both the key and its share set. Callers must keep this
  invariant; reconstruction cannot distinguish two splits of the same key.
- Share files are protected only by their passwords. An attacker who copies a
  file can try passwords offline; Argon2id makes each attempt expensive but does
  not stop a weak password from being found. Shares travel between the client
  and the server only over TLS.
- The encrypted header (key ID, label, KDF parameters) is readable without the
  password and is authenticated only by a successful decryption.
- Callers control the lifetime of private keys, scalars, and share objects.
  Releasing Python references does not guarantee that their memory is erased.
