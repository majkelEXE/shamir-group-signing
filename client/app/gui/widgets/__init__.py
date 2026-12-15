"""Widgets, labels and formatting shared by the windows, views and dialogs."""

from client.app.gui.widgets.avatar import Avatar
from client.app.gui.widgets.button import Button, ButtonVariant
from client.app.gui.widgets.card import Card, CardButton, ElidedLabel
from client.app.gui.widgets.document_preview import DocumentPreview, DocumentThumbnail
from client.app.gui.widgets.drop_zone import DropZone
from client.app.gui.widgets.labels import (
    INVITATION_STATUS_LABELS,
    SHARE_STATUS_LABELS,
    format_datetime,
    group_hex,
    short_hex,
)
from client.app.gui.widgets.page import Page
from client.app.gui.widgets.share_curve import ShareCurve
from client.app.gui.widgets.share_meter import ShareMeter, ShareTile
from client.app.gui.widgets.status_label import Status, StatusLabel, StatusTag
from client.app.gui.widgets.styling import clear_layout, make_label, set_style_property
from client.app.gui.widgets.toast import show_not_implemented

__all__ = [
    "INVITATION_STATUS_LABELS",
    "SHARE_STATUS_LABELS",
    "Avatar",
    "Button",
    "ButtonVariant",
    "Card",
    "CardButton",
    "DocumentPreview",
    "DocumentThumbnail",
    "DropZone",
    "ElidedLabel",
    "Page",
    "ShareCurve",
    "ShareMeter",
    "ShareTile",
    "Status",
    "StatusLabel",
    "StatusTag",
    "clear_layout",
    "format_datetime",
    "group_hex",
    "make_label",
    "set_style_property",
    "short_hex",
    "show_not_implemented",
]
