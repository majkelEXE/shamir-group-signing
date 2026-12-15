# Group Document Signing with Shamir Secret Sharing and ECDSA

Desktop application for group document signing. A group ECDSA private key is split into
Shamir Secret Sharing (SSS) shares. Signing requires a configured number of group members
to provide their shares.

The current implementation includes the cryptographic module, part of the server API and
a desktop GUI running on demo data. See
[primary assumptions](assumptions/primary_assumptions.md) for the planned complete workflow.

## Quick start

Run every command from the repository root.

### 1. Prepare the project

```sh
git clone https://github.com/majkelEXE/projekt-kryptografia.git
cd projekt-kryptografia

python3 -m venv .venv
source .venv/bin/activate
pip install -r server/requirements.txt -r client/requirements.txt
```

### 2. Configure the server

```sh
cp server/.env.example server/.env
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Copy the generated value into `server/.env`:

```dotenv
SSS_JWT_SECRET=<generated value>
SSS_SEED_PASSWORD=haslo123
```

`SSS_SEED_PASSWORD` is the initial password for the four demo accounts:
`maciej`, `piotr`, `mateusz` and `michal`.

### 3. Generate a TLS certificate

For testing on the same computer:

```sh
python3 -m server.generate_cert
```

For access from other computers in the local network, include the server's LAN address:

```sh
python3 -m server.generate_cert --host 192.168.1.100
```

Replace `192.168.1.100` with the actual address of the server computer. Generate the
certificate once. If the address changes, regenerate it and give the new
`server/certs/server.crt` to every client.

### 4. Start the server

Development mode with automatic reload and HTTPS:

```sh
uvicorn server.app.main:app --reload \
  --ssl-keyfile server/certs/server.key \
  --ssl-certfile server/certs/server.crt
```

Alternatively, start it without automatic reload:

```sh
python3 -m server.run
```

On its first start, the server creates `server/server.db` and the four demo accounts.

### 5. Start the desktop application

Open another terminal:

```sh
cd projekt-kryptografia
source .venv/bin/activate
python3 -m client.app
```

Enter the server address as `host:port`, for example `127.0.0.1:8000`.

The GUI currently runs in demo mode: logging in through the server is not connected yet,
so any username and password open the main window with sample data. Buttons requiring the
server or encrypted share files display `Jeszcze niezaimplementowane`. Verifying a signature
(`Weryfikacja podpisu`) already works, because it needs only local files.

### 6. Quickly test the server API

With the HTTPS development server running, open:

```text
https://127.0.0.1:8000/docs
```

The browser may warn about the self-signed certificate. For this local project, open the
page only after checking that it is the certificate generated in step 3.

Example flow in Swagger UI:

1. Open `POST /auth/login`, click **Try it out**, and send:

   ```json
   {"username": "piotr", "password": "haslo123"}
   ```

2. Copy `access_token`.
3. Click **Authorize**, paste the token and confirm.
4. Run `GET /users` and note Maciej's user ID.
5. Run `POST /groups`:

   ```json
   {"name": "Management", "threshold": 2, "invitee_ids": [<Maciej's ID>]}
   ```

6. Log in as `maciej`, replace the token under **Authorize**, and run `GET /groups`.
7. Run `POST /groups/{id}/accept`.
8. Run `GET /groups/{id}`. The group should now have the `ready` status.

Creating the group key and operations that send shares are not implemented yet and return
`501 Not Implemented`.

### 7. Run all tests

```sh
python3 -m pytest common/tests client/tests server/tests -q
```

## Team Git workflow

Create a separate branch for each feature or fix:

```sh
git switch main
git pull origin main
git switch -c feature/websockets-communication

# Work and commit your changes.
git push -u origin feature/websockets-communication
```

Open a pull request from your branch to `main`. After it is merged, update your local
`main` before starting the next task.

## Project structure

```text
common/                    used by both the server and the client
├── crypto/
│   ├── sss.py             Shamir Secret Sharing: Share, split_secret, reconstruct_secret
│   ├── keys.py            ECDSA key generation, key ID and key validation
│   ├── signatures.py      ECDSA/SHA-256 signing and verification
│   ├── serialization.py   JSON format of a share
│   └── share_encryption.py password-based encryption of a share file
└── tests/

server/
├── app/
│   ├── main.py            FastAPI application
│   ├── core/              configuration, database, passwords, JWT and seed accounts
│   ├── models/            SQLAlchemy tables; statuses are in enums.py
│   ├── schemas/           Pydantic request and response bodies
│   ├── routers/           REST and WebSocket endpoints
│   └── services/          application logic that is not an endpoint or database table
├── generate_cert.py       python3 -m server.generate_cert
├── run.py                 python3 -m server.run
└── tests/

client/
├── app/                   desktop application: python3 -m client.app
│   ├── __main__.py
│   ├── core/              QSettings and the logged-in session
│   ├── models.py          server data as seen by the client
│   ├── api/               REST client and WebSocket notifications
│   ├── storage/           documents, keys, signatures and shares
│   └── gui/
│       ├── windows/       login and main windows
│       ├── shell/         group rail, sidebar and side panels of the main window
│       ├── views/         pages opened from the sidebar
│       ├── dialogs/       new group, share passwords and rejection reason
│       ├── widgets/       shared GUI widgets
│       ├── theme/         colors, style sheet, font and icons
│       └── demo_data.py   sample data used before server integration
├── demo.py                command-line cryptographic demo
└── tests/

docs/                      crypto and storage module reference
assumptions/               project assumptions in Polish
conftest.py                fixtures shared by common, client and server tests
```

Packages import one another by their full paths, such as `common.crypto.sss` and
`server.app.core.config`. Always run commands from the repository root.

`server.app.models` and `server.app.schemas` re-export their classes. Server logic that is
neither an endpoint nor a table, such as the WebSocket hub, belongs in
`server/app/services/`.

## Cryptographic command-line demo

This demo runs the complete SSS and ECDSA flow locally, without the server.

### Generation

```sh
python3 -m client.demo generate keyset --threshold 3 --shares 5
```

`generate DIRECTORY [--threshold K] [--shares N]` generates a fresh P-256 key
pair and splits the private scalar into `N` shares with threshold `K`. Defaults
are 3 of 5. The output directory is created if missing; an existing directory
is also accepted.

Before the key is generated, the command asks twice for a separate password for
each share, with at least 8 characters. The generated files are:

- `public.pem`: PEM public key using SubjectPublicKeyInfo
- `share-1.share` through `share-N.share`: individual shares, each encrypted
  with its own password (Argon2id and AES-256-GCM)

Existing output paths are rejected without overwriting them, before any password
is requested. Unrelated files
in the directory are preserved. On failure, the command attempts to remove
only files created by the current invocation, including a partially written
public-key file. It also attempts to remove the output directory if it created
it; an existing directory is retained.

### Signing

```sh
python3 -m client.demo sign document.pdf keyset/public.pem \
  keyset/share-1.share keyset/share-3.share keyset/share-5.share
```

`sign DOCUMENT PUBLIC_KEY SHARE [SHARE ...] [--output SIGNATURE]` first checks
that every share file exists, is given once and is an encrypted share. It then
asks for the password of each share, decrypts the shares and reconstructs the
private key. An incorrect password or a modified share file stops signing, and
the error names the file. At least `K` distinct shares with compatible metadata
are required. Their key IDs and fields must match the supplied public key.

Pressing Ctrl+C at a password prompt cancels the command with exit code 130.
A forgotten share password cannot be recovered: that share is lost.

The reconstructed key is validated against the public key before signing the
document with ECDSA/SHA-256. The generated signature is verified before export.
By default, the detached DER signature is saved in the current working
directory using the document's filename plus `.sig`. For example, signing
`/somewhere/document.pdf` creates `document.pdf.sig` in the working directory.
Use `--output PATH` to choose a different destination. Existing output files
are rejected without overwriting them.

### Verification

```sh
python3 -m client.demo verify document.pdf document.pdf.sig keyset/public.pem
```

`verify DOCUMENT SIGNATURE PUBLIC_KEY` reads the document, detached DER signature
and PEM public key, then reports whether the signature is valid. It does not
require shares or a private key and writes no files.

### Exit codes

- `0`: generation or signing succeeded, or the signature is valid
- `1`: the signature is well-formed but does not match the document and public key
- `2`: invalid arguments, shares or public keys, malformed signature files,
  unsupported algorithms, or file errors

### Tests

```sh
python3 -m pytest common/tests client/tests -q
```

## Server details

### HTTPS and certificate pinning

Clients connect over TLS and trust the generated server certificate instead of public
certificate authorities. `python3 -m server.generate_cert` creates:

```text
server/certs/server.crt    public certificate distributed to clients
server/certs/server.key    private key that must remain on the server
```

Both files are ignored by Git. The generator prints the certificate's SHA-256 fingerprint,
which can be compared on the server and client computers.

To verify the running server from the command line:

```sh
curl --cacert server/certs/server.crt https://localhost:8000/health
```

### Development without TLS

For isolated development on your own computer only:

```sh
uvicorn server.app.main:app --reload
```

The API documentation is then available at:

```text
http://127.0.0.1:8000/docs
```

Do not use this mode over Wi-Fi or LAN. Passwords, JWTs and shares would not be protected
in transit.

### Accounts and implemented API

The server reads these required settings from `server/.env`:

- `SSS_JWT_SECRET` — JWT signing secret, at least 32 characters;
- `SSS_SEED_PASSWORD` — initial password for all demo accounts;
- `SSS_JWT_EXPIRE_MINUTES` — JWT lifetime, `60` by default;
- `SSS_HOST` and `SSS_PORT` — listen address and port.

`POST /auth/login` returns a JWT. Every protected endpoint expects it in the
`Authorization: Bearer <token>` header and returns `401` when it is missing, invalid or
expired.

Implemented so far:

- login, `GET /me` and `GET /users`;
- proposing groups and handling invitations;
- reading signing requests;
- rejecting or cancelling signing requests;
- downloading an existing signature.

Creating the group key and operations that transmit shares still return
`501 Not Implemented`.

### Database changes

Tables are currently created without migrations. After changing models in
`server/app/models/`, remove the local development database before starting the server:

```sh
rm server/server.db
```

Do this only for the disposable development database.

### Server tests

```sh
python3 -m pytest server/tests -q
```

The tests use a temporary database and do not require `server/.env`.

## Desktop application details

```sh
python3 -m client.app
```

The login window asks for the server address (`host:port`), username and password. The
address is remembered between runs.

Server login is not integrated yet. Any credentials open the application in demo mode with
sample groups, shares and signing requests. The REST and WebSocket clients in
`client/app/api/` are currently placeholders.
