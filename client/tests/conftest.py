"""File-output fault injection, demo password prompts and Qt shared by the client tests."""

import os
from pathlib import Path

import pytest

from client import demo
from common.crypto import share_encryption


DEMO_PASSWORD = "demo-password"


@pytest.fixture(scope="session")
def qt_app():
    """Themed application that draws in memory, so the tests need no display."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication

    from client.app.gui.theme import apply_theme

    app = QApplication.instance() or QApplication([])
    apply_theme(app)
    yield app

    # Widgets that outlive the application crash the interpreter when it exits.
    for widget in app.topLevelWidgets():
        widget.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.shutdown()


@pytest.fixture
def demo_prompts(monkeypatch):
    """Answer every demo password prompt with DEMO_PASSWORD and record the prompts.

    Shares are encrypted with the cheapest accepted KDF parameters to keep the
    demo tests fast; the default parameters are covered by the crypto tests.
    """
    prompts = []

    def answer(prompt=""):
        prompts.append(prompt)
        return DEMO_PASSWORD

    monkeypatch.setattr(demo, "getpass", answer)
    monkeypatch.setattr(
        share_encryption, "DEFAULT_KDF_PARAMS",
        share_encryption.KdfParams(time_cost=1, memory_cost=19 * 1024, parallelism=1),
    )
    return prompts


@pytest.fixture
def failing_writer():
    class FailingWriter:
        def __init__(self, output, failure_stage):
            self.output = output
            self.failure_stage = failure_stage

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.output.close()
            if self.failure_stage == "close":
                raise OSError("Simulated close failure")

        def write(self, data):
            if self.failure_stage == "write":
                self.output.write(data[:10])
                raise OSError("Simulated write failure")
            return self.output.write(data)

    return FailingWriter


@pytest.fixture
def fail_exclusive_output(monkeypatch, failing_writer):
    real_open = Path.open

    def install(path, failure_stage="write"):
        def failing_open(destination, mode="r", *args, **kwargs):
            output = real_open(destination, mode, *args, **kwargs)
            if destination == path and mode == "xb":
                return failing_writer(output, failure_stage)
            return output

        monkeypatch.setattr(Path, "open", failing_open)

    return install
