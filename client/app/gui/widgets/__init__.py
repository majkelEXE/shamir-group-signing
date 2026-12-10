"""Widgets, labels and formatting shared by the main window tabs."""

from client.app.gui.widgets.avatar import Avatar
from client.app.gui.widgets.button import Button, ButtonVariant
from client.app.gui.widgets.dialogs import show_not_implemented
from client.app.gui.widgets.file_field import FileField
from client.app.gui.widgets.labels import (
    GROUP_STATUS_LABELS,
    INVITATION_STATUS_LABELS,
    SHARE_STATUS_LABELS,
    SIGN_REQUEST_STATUS_LABELS,
    format_datetime,
    group_hex,
    short_hex,
)
from client.app.gui.widgets.share_curve import ShareCurve
from client.app.gui.widgets.status_label import Status, StatusLabel
from client.app.gui.widgets.table import Table

__all__ = [
    "GROUP_STATUS_LABELS",
    "INVITATION_STATUS_LABELS",
    "SHARE_STATUS_LABELS",
    "SIGN_REQUEST_STATUS_LABELS",
    "Avatar",
    "Button",
    "ButtonVariant",
    "FileField",
    "ShareCurve",
    "Status",
    "StatusLabel",
    "Table",
    "format_datetime",
    "group_hex",
    "short_hex",
    "show_not_implemented",
]
