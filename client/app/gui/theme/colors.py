"""Colors of the application."""

from enum import StrEnum


class Color(StrEnum):
    """Named colors; theme.qss refers to them as ${name} in lower case."""

    RAIL = "#1F1A2A"
    FIELD = "#241F30"
    PANEL = "#2A2438"
    BACKGROUND = "#352F44"
    CARD = "#403950"
    CARD_HOVER = "#4A425C"
    BUTTON = "#5C5470"
    BUTTON_HOVER = "#6C6383"
    TEXT = "#DBD8E3"
    TEXT_MUTED = "#A8A1BA"
    TEXT_STRONG = "#FFFFFF"
    SUCCESS = "#7FD1A0"
    WARNING = "#F0C36B"
    ERROR = "#F58A93"


AVATAR_COLORS = ("#9CC3E6", "#E8BC95", "#93D0C9", "#B9D39A", "#B7A6E0", "#E3A9C0")


def avatar_color(username: str) -> str:
    """Return the same color for a username on every computer."""
    return AVATAR_COLORS[sum(username.encode()) % len(AVATAR_COLORS)]
