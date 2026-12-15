"""CLI signing and verification enforce key bindings and output contracts."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import (
    decode_dss_signature,
    encode_dss_signature,
)

from client import demo
from common.crypto.keys import public_key_to_fingerprint
from client.app.storage.keys import export_public_key, import_public_key
from client.app.storage.shares import export_encrypted_share, export_share, read_encrypted_share
from client.tests.conftest import DEMO_PASSWORD


pytestmark = pytest.mark.usefixtures("demo_prompts")


@pytest.fixture
def signing_input(tmp_path, monkeypatch, demo_prompts):
    monkeypatch.chdir(tmp_path)
    keyset = tmp_path / "keyset"
    assert demo.main(["generate", str(keyset)]) == 0
    demo_prompts.clear()
    documents = tmp_path / "documents"
    documents.mkdir()
    document = documents / "annual report.pdf"
    document.write_bytes(b"\x00\xffSynthetic document\r\n")
    arguments = [
        "sign", str(document), str(keyset / "public.pem"),
        *(str(keyset / f"share-{index}.share") for index in (1, 3, 5)),
    ]
    return document, keyset / "public.pem", arguments


def test_generate_sign_verify_uses_working_directory(tmp_path, signing_input, demo_prompts):
    document, public_key, arguments = signing_input
    original_document = document.read_bytes()

    assert demo.main(arguments) == 0

    assert demo_prompts == [f"Password for {path}: " for path in arguments[3:]]

    signature = tmp_path / "annual report.pdf.sig"
    assert signature.is_file()
    assert document.read_bytes() == original_document
    assert not (document.parent / "annual report.pdf.sig").exists()
    assert demo.main(["verify", str(document), str(signature), str(public_key)]) == 0


def test_explicit_output_overrides_default_location(tmp_path, signing_input):
    document, public_key, arguments = signing_input
    output_directory = tmp_path / "signatures"
    output_directory.mkdir()

    assert demo.main([*arguments, "--output", "signatures/custom.sig"]) == 0

    signature = output_directory / "custom.sig"
    assert not (tmp_path / "annual report.pdf.sig").exists()
    assert not (document.parent / "annual report.pdf.sig").exists()
    assert demo.main(["verify", str(document), str(signature), str(public_key)]) == 0


def test_existing_default_signature_is_preserved(tmp_path, signing_input):
    document, _, arguments = signing_input
    signature = tmp_path / "annual report.pdf.sig"
    signature.write_bytes(b"Existing output")

    assert demo.main(arguments) == 2

    assert signature.read_bytes() == b"Existing output"
    assert not (document.parent / "annual report.pdf.sig").exists()


@pytest.mark.parametrize(
    "failure",
    ["insufficient", "duplicate", "wrong-password", "modified-file", "key-id", "reconstructed-key"],
)
def test_invalid_shares_do_not_produce_signature(
    tmp_path, signing_input, monkeypatch, capsys, failure
):
    document, public_key_path, arguments = signing_input
    if failure == "insufficient":
        arguments = arguments[:-1]
    elif failure == "duplicate":
        arguments = [*arguments[:-1], arguments[3]]
    elif failure == "wrong-password":
        monkeypatch.setattr(demo, "getpass", lambda prompt="": DEMO_PASSWORD + "!")
    elif failure == "modified-file":
        path = Path(arguments[3])
        payload = json.loads(path.read_bytes())
        payload["label"] = "Modified label"
        path.write_text(json.dumps(payload))
    else:
        wrong_scalar = 1
        expected = import_public_key(public_key_path)
        if ec.derive_private_key(1, expected.curve).public_key().public_numbers() == expected.public_numbers():
            wrong_scalar = 2
        unrelated_key_id = public_key_to_fingerprint(
            ec.derive_private_key(69, ec.SECP256R1()).public_key()
        )
        for filename in arguments[3:]:
            path = Path(filename)
            share = read_encrypted_share(path, DEMO_PASSWORD)
            if failure == "key-id":
                share = replace(share, key_id=unrelated_key_id)
            else:
                # A constant polynomial reconstructs a valid but unrelated key.
                share = replace(share, y=wrong_scalar)
            path.unlink()
            export_encrypted_share(path, share, DEMO_PASSWORD)
    capsys.readouterr()

    assert demo.main(arguments) == 2

    error = capsys.readouterr().err
    if failure in {"wrong-password", "modified-file"}:
        assert f"Incorrect password or damaged share file: {arguments[3]}" in error
    elif failure == "duplicate":
        assert "is given more than once" in error

    assert not (tmp_path / "annual report.pdf.sig").exists()
    assert not (document.parent / "annual report.pdf.sig").exists()


@pytest.mark.parametrize("failure", ["document", "signature", "public-key"])
def test_verification_rejects_modified_inputs(tmp_path, signing_input, key_pair, failure):
    document, public_key, arguments = signing_input
    assert demo.main(arguments) == 0
    signature = tmp_path / "annual report.pdf.sig"
    if failure == "document":
        document.write_bytes(document.read_bytes() + b"modified")
    elif failure == "signature":
        r, s = decode_dss_signature(signature.read_bytes())
        signature.write_bytes(encode_dss_signature(r, s + 1))
    else:
        unrelated = key_pair[1]
        if unrelated.public_numbers() == import_public_key(public_key).public_numbers():
            unrelated = ec.derive_private_key(69, ec.SECP256R1()).public_key()
        public_key = tmp_path / "unrelated.pem"
        export_public_key(public_key, unrelated)

    assert demo.main(["verify", str(document), str(signature), str(public_key)]) == 1


@pytest.mark.parametrize("content", [b"", b"\x30\x00", b"not a signature"])
def test_malformed_signature_file_is_reported_as_error(tmp_path, signing_input, capsys, content):
    document, public_key, _ = signing_input
    signature = tmp_path / "broken.sig"
    signature.write_bytes(content)
    capsys.readouterr()

    assert demo.main(["verify", str(document), str(signature), str(public_key)]) == 2

    output = capsys.readouterr()
    assert "not a valid DER-encoded ECDSA signature" in output.err
    assert output.out == ""


def test_unreadable_document_returns_file_error_without_signature(tmp_path, signing_input):
    _, _, arguments = signing_input
    arguments = [arguments[0], str(tmp_path / "missing.pdf"), *arguments[2:]]

    assert demo.main(arguments) == 2

    assert not list(tmp_path.glob("*.sig"))


@pytest.mark.parametrize("problem", ["missing", "plaintext", "duplicate", "not-json"])
def test_share_files_are_checked_before_any_password_prompt(
    tmp_path, signing_input, demo_prompts, capsys, share, problem
):
    _, _, arguments = signing_input
    last = Path(arguments[-1])
    if problem == "missing":
        last.unlink()
    elif problem == "plaintext":
        last.unlink()
        export_share(last, share)
    elif problem == "duplicate":
        arguments = [*arguments, arguments[3]]
    else:
        last.write_bytes(b"not a share")
    capsys.readouterr()

    assert demo.main(arguments) == 2

    assert demo_prompts == []
    error = capsys.readouterr().err
    if problem == "plaintext":
        assert "unencrypted share file" in error
    assert not (tmp_path / "annual report.pdf.sig").exists()


def test_interrupted_password_prompt_is_reported_without_traceback(
    tmp_path, signing_input, monkeypatch, capsys
):
    _, _, arguments = signing_input

    def interrupt(prompt=""):
        raise KeyboardInterrupt

    monkeypatch.setattr(demo, "getpass", interrupt)
    capsys.readouterr()

    assert demo.main(arguments) == 130

    assert capsys.readouterr().err == "\nCancelled.\n"
    assert not (tmp_path / "annual report.pdf.sig").exists()
