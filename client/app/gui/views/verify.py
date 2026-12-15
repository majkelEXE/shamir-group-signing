"""Offline verification of a detached signature with a group public key."""

from dataclasses import dataclass

from cryptography.exceptions import UnsupportedAlgorithm
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout

from client.app.gui.widgets import (
    Button,
    ButtonVariant,
    DropZone,
    Page,
    Status,
    make_label,
    set_style_property,
)
from client.app.storage.documents import read_document
from client.app.storage.keys import import_public_key
from client.app.storage.signatures import read_signature
from common.crypto.signatures import verify


@dataclass(frozen=True)
class Verdict:
    status: Status
    headline: str
    explanation: str


def check_signature(document_path: str, signature_path: str, public_key_path: str) -> Verdict:
    """Verify the files; a malformed signature counts as an invalid one."""
    try:
        document = read_document(document_path)
        try:
            public_key = import_public_key(public_key_path)
        except (TypeError, ValueError, UnsupportedAlgorithm):
            return Verdict(
                Status.ERROR,
                "To nie jest klucz publiczny grupy",
                "Wybierz plik .pem z kluczem publicznym ECDSA P-256.",
            )
        try:
            is_valid = verify(public_key, document, read_signature(signature_path))
        except ValueError:
            is_valid = False
    except OSError as error:
        return Verdict(
            Status.ERROR, "Nie można odczytać pliku", f"{error.filename}: {error.strerror}"
        )
    if is_valid:
        return Verdict(
            Status.SUCCESS,
            "Podpis jest poprawny",
            "Dokument podpisano kluczem tej grupy i od tego czasu nikt go nie zmienił.",
        )
    return Verdict(
        Status.ERROR,
        "Podpis jest niepoprawny",
        "Dokument zmieniono po podpisaniu albo podpis pochodzi z innego klucza.",
    )


class _Result(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("verificationResult")
        self.headline = make_label("", "headline")
        self.explanation = make_label("")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 22)
        layout.setSpacing(4)
        layout.addWidget(self.headline)
        layout.addWidget(self.explanation)
        self.hide()

    def show_verdict(self, verdict: Verdict) -> None:
        self.headline.setText(verdict.headline)
        self.explanation.setText(verdict.explanation)
        set_style_property(self, "status", verdict.status.value)
        self.show()


class VerifyView(Page):
    def __init__(self) -> None:
        super().__init__()
        prompt = "Przeciągnij lub wybierz"
        self._document = DropZone("Dokument", prompt)
        self._signature = DropZone(
            "Podpis (.sig)", prompt, "Podpis (*.sig);;Wszystkie pliki (*)"
        )
        self._public_key = DropZone(
            "Klucz publiczny (.pem)", prompt, "Klucz publiczny (*.pem);;Wszystkie pliki (*)"
        )
        self._files = (self._document, self._signature, self._public_key)
        files = QHBoxLayout()
        files.setSpacing(14)
        for zone in self._files:
            zone.path_changed.connect(self._update_form)
            files.addWidget(zone)

        self._verify = Button("Sprawdź podpis", ButtonVariant.PRIMARY)
        self._verify.clicked.connect(self._check_signature)
        self._result = _Result()

        self.add_intro(
            "Sprawdź podpis dokumentu",
            "Sprawdzenie odbywa się na tym komputerze, bez konta i bez udziałów.",
        )
        self.body.addLayout(files)
        self.body.addSpacing(4)
        self.body.addWidget(self._verify, alignment=Qt.AlignmentFlag.AlignLeft)
        self.body.addSpacing(4)
        self.body.addWidget(self._result)
        self._update_form()

    def _update_form(self) -> None:
        self._result.hide()
        self._verify.setEnabled(all(zone.path() for zone in self._files))

    def _check_signature(self) -> None:
        self._result.show_verdict(check_signature(*(zone.path() for zone in self._files)))
