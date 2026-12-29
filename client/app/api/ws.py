"""WebSocket notifications re-emitted as Qt signals.

The connection only signals that something changed. After a notification
the GUI downloads the current state over REST, so a lost message loses no data.
"""

import json
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import (
    QNetworkProxy,
    QNetworkRequest,
    QSslCertificate,
    QSslConfiguration,
    QSslSocket,
)
from PySide6.QtWebSockets import QWebSocket

from client.app.api.rest import DEFAULT_CERTIFICATE_PATH
from client.app.models import Notification, NotificationType


class NotificationClient(QObject):
    """Connection to WSS /ws authenticated with the JWT in the Authorization header.

    ``notification_received`` carries a ``client.app.models.Notification``.
    """

    notification_received = Signal(object)
    connected = Signal()
    disconnected = Signal()

    def __init__(
        self,
        parent: QObject | None = None,
        certificate_path: str | Path | None = None,
    ) -> None:
        super().__init__(parent)
        if certificate_path is None:
            self.certificate_path = DEFAULT_CERTIFICATE_PATH
        else:
            self.certificate_path = Path(certificate_path)

        self._socket = QWebSocket(parent=self)
        self._socket.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self._socket.connected.connect(self.connected)
        self._socket.disconnected.connect(self.disconnected)
        self._socket.textMessageReceived.connect(self._on_text_message)

    def _build_ssl_configuration(self) -> QSslConfiguration:
        if not self.certificate_path.is_file():
            raise FileNotFoundError(f"Server certificate not found: {self.certificate_path}")

        certificates = QSslCertificate.fromPath(str(self.certificate_path))
        if len(certificates) == 0:
            raise ValueError(f"No valid certificates found in: {self.certificate_path}")

        ssl_config = QSslConfiguration.defaultConfiguration()
        ssl_config.setCaCertificates(certificates)
        ssl_config.setPeerVerifyMode(QSslSocket.PeerVerifyMode.VerifyPeer)
        return ssl_config

    def _on_text_message(self, message: str) -> None:
        try:
            payload = json.loads(message)
            if not isinstance(payload, dict):
                return
            notification = Notification(
                type=NotificationType(payload["type"]),
                group_id=payload.get("group_id"),
                request_id=payload.get("request_id"),
                user_id=payload.get("user_id"),
            )
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            return

        self.notification_received.emit(notification)

    def open(self, server_address: str, access_token: str) -> None:
        """Connect to wss://<server_address>/ws."""
        ssl_config = self._build_ssl_configuration()
        self._socket.setSslConfiguration(ssl_config)

        request = QNetworkRequest(QUrl(f"wss://{server_address}/ws"))
        request.setSslConfiguration(ssl_config)
        request.setRawHeader(b"Authorization", f"Bearer {access_token}".encode("utf-8"))
        self._socket.open(request)

    def close(self) -> None:
        self._socket.close()
