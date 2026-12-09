"""CLI generation encrypts shares, preserves existing files and cleans up failed exports."""

import json
import unicodedata
from hashlib import sha256
from pathlib import Path

import pytest

from client import demo
from client.app.storage.shares import read_encrypted_share, read_share_header
from client.tests.conftest import DEMO_PASSWORD


pytestmark = pytest.mark.usefixtures("demo_prompts")


@pytest.mark.parametrize("directory_state", ["new", "empty", "with_files"])
def test_generation_accepts_new_and_existing_directories(tmp_path, directory_state):
    directory = tmp_path / "keyset"
    if directory_state != "new":
        directory.mkdir()
    if directory_state == "with_files":
        (directory / "notes.txt").write_bytes(b"Existing unrelated file")

    assert demo.main(["generate", str(directory), "--threshold", "3", "--shares", "5"]) == 0

    expected = {"public.pem", *(f"share-{index}.share" for index in range(1, 6))}
    if directory_state == "with_files":
        expected.add("notes.txt")
        assert (directory / "notes.txt").read_bytes() == b"Existing unrelated file"
    assert {path.name for path in directory.iterdir()} == expected


@pytest.mark.parametrize("existing_name", ["public.pem", "share-3.share"])
def test_generation_preserves_colliding_and_unrelated_files(tmp_path, demo_prompts, existing_name):
    directory = tmp_path / "keyset"
    directory.mkdir()
    (directory / existing_name).write_bytes(b"Existing output")
    (directory / "notes.txt").write_bytes(b"Existing unrelated file")

    assert demo.main(["generate", str(directory)]) == 2

    # The collision is reported before any password is requested.
    assert demo_prompts == []

    assert {path.name for path in directory.iterdir()} == {existing_name, "notes.txt"}
    assert (directory / existing_name).read_bytes() == b"Existing output"
    assert (directory / "notes.txt").read_bytes() == b"Existing unrelated file"


def test_repeated_generation_preserves_existing_keyset(tmp_path):
    directory = tmp_path / "keyset"
    assert demo.main(["generate", str(directory)]) == 0
    original = {path.name: sha256(path.read_bytes()).digest() for path in directory.iterdir()}

    assert demo.main(["generate", str(directory)]) == 2

    current = {path.name: sha256(path.read_bytes()).digest() for path in directory.iterdir()}
    assert current == original


@pytest.mark.parametrize("directory_exists", [False, True])
def test_failed_public_key_export_cleans_only_new_outputs(
    tmp_path, fail_exclusive_output, directory_exists
):
    directory = tmp_path / "keyset"
    if directory_exists:
        directory.mkdir()
        (directory / "notes.txt").write_bytes(b"Existing unrelated file")
    fail_exclusive_output(directory / "public.pem")

    assert demo.main(["generate", str(directory)]) == 2

    if directory_exists:
        assert {path.name for path in directory.iterdir()} == {"notes.txt"}
        assert (directory / "notes.txt").read_bytes() == b"Existing unrelated file"
    else:
        assert not directory.exists()


@pytest.mark.parametrize("directory_exists", [False, True])
def test_failed_share_export_cleans_only_new_outputs(tmp_path, monkeypatch, directory_exists):
    directory = tmp_path / "keyset"
    if directory_exists:
        directory.mkdir()
        (directory / "notes.txt").write_bytes(b"Existing unrelated file")
    real_export_share = demo.export_encrypted_share

    def failing_export(path, share, password, label=""):
        if path.name == "share-2.share":
            raise OSError("Simulated share export failure")
        real_export_share(path, share, password, label)

    monkeypatch.setattr(demo, "export_encrypted_share", failing_export)

    assert demo.main(["generate", str(directory)]) == 2

    if directory_exists:
        assert {path.name for path in directory.iterdir()} == {"notes.txt"}
        assert (directory / "notes.txt").read_bytes() == b"Existing unrelated file"
    else:
        assert not directory.exists()


@pytest.mark.parametrize("threshold,shares", [(0, 5), (6, 5), (1, 0)])
def test_invalid_parameters_do_not_create_directory(tmp_path, threshold, shares):
    directory = tmp_path / "keyset"

    assert demo.main([
        "generate", str(directory), "--threshold", str(threshold), "--shares", str(shares),
    ]) == 2

    assert not directory.exists()


def test_generation_preserves_file_used_as_directory_path(tmp_path):
    path = tmp_path / "keyset"
    path.write_bytes(b"Existing file")

    assert demo.main(["generate", str(path)]) == 2

    assert path.read_bytes() == b"Existing file"


def test_failure_preserves_directory_created_by_another_process(tmp_path, monkeypatch):
    directory = tmp_path / "keyset"
    real_mkdir = Path.mkdir

    def concurrent_mkdir(path, *args, **kwargs):
        if path == directory:
            real_mkdir(path)
        return real_mkdir(path, *args, **kwargs)

    def failing_key_generation():
        raise OSError("Simulated key generation failure")

    monkeypatch.setattr(Path, "mkdir", concurrent_mkdir)
    monkeypatch.setattr(demo, "generate_key_pair", failing_key_generation)

    assert demo.main(["generate", str(directory)]) == 2

    assert directory.is_dir()
    assert list(directory.iterdir()) == []


def test_failure_removes_created_parent_directories(tmp_path, monkeypatch):
    parent = tmp_path / "new-parent"
    directory = parent / "nested" / "keyset"

    def failing_key_generation():
        raise OSError("Simulated key generation failure")

    monkeypatch.setattr(demo, "generate_key_pair", failing_key_generation)

    assert demo.main(["generate", str(directory)]) == 2

    assert not parent.exists()
    assert list(tmp_path.iterdir()) == []


def test_generation_creates_parent_directories_with_owner_only_access(tmp_path):
    parent = tmp_path / "new-parent"
    directory = parent / "keyset"

    assert demo.main(["generate", str(directory)]) == 0

    for path in (parent, directory):
        assert path.stat().st_mode & 0o077 == 0


def test_generated_shares_are_encrypted_with_entered_passwords(tmp_path, demo_prompts):
    directory = tmp_path / "keyset"

    assert demo.main(["generate", str(directory), "--threshold", "2", "--shares", "3"]) == 0

    assert demo_prompts == [
        prompt
        for index in range(1, 4)
        for prompt in (
            f"New password for share-{index}.share: ",
            f"Repeat the password for share-{index}.share: ",
        )
    ]
    for index in range(1, 4):
        path = directory / f"share-{index}.share"
        assert "y" not in json.loads(path.read_bytes())
        assert read_share_header(path).label == f"Demo share {index} of 3"
        assert read_encrypted_share(path, DEMO_PASSWORD).threshold == 2


@pytest.mark.parametrize(
    "answers",
    [
        ["short", "short"],
        # Fourteen code points, but seven characters once normalized to NFC.
        [unicodedata.normalize("NFD", "ąęółśżź")] * 2,
        [DEMO_PASSWORD, DEMO_PASSWORD + "!"],
    ],
    ids=["too-short", "too-short-after-nfc", "mismatch"],
)
def test_rejected_password_creates_no_files(tmp_path, monkeypatch, capsys, answers):
    directory = tmp_path / "keyset"
    replies = iter(answers)
    monkeypatch.setattr(demo, "getpass", lambda prompt="": next(replies))
    generated = []
    monkeypatch.setattr(demo, "generate_key_pair", lambda: generated.append(True))

    assert demo.main(["generate", str(directory)]) == 2

    assert not directory.exists()
    assert generated == []
    assert "Error: Password" in capsys.readouterr().err


def test_end_of_input_at_password_prompt_is_reported(tmp_path, monkeypatch, capsys):
    def no_input(prompt=""):
        raise EOFError

    monkeypatch.setattr(demo, "getpass", no_input)

    assert demo.main(["generate", str(tmp_path / "keyset")]) == 2

    assert "No password was entered" in capsys.readouterr().err
    assert not (tmp_path / "keyset").exists()


def test_interrupted_password_prompt_creates_no_files(tmp_path, monkeypatch, capsys):
    def interrupt(prompt=""):
        raise KeyboardInterrupt

    monkeypatch.setattr(demo, "getpass", interrupt)

    assert demo.main(["generate", str(tmp_path / "keyset")]) == 130

    assert capsys.readouterr().err == "\nCancelled.\n"
    assert not (tmp_path / "keyset").exists()
