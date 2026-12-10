"""Polish labels of statuses and formatting of values shown in the views."""

from datetime import datetime

from client.app.models import GroupStatus, InvitationStatus, ShareStatus, SignRequestStatus

GROUP_STATUS_LABELS = {
    GroupStatus.PROPOSED: "Czeka na akceptację",
    GroupStatus.DECLINED: "Odrzucona",
    GroupStatus.READY: "Gotowa do utworzenia klucza",
    GroupStatus.GENERATING: "Tworzenie klucza",
    GroupStatus.ACTIVE: "Aktywna",
    GroupStatus.FAILED: "Tworzenie klucza nieudane",
}
INVITATION_STATUS_LABELS = {
    InvitationStatus.PENDING: "Zaproszenie czeka",
    InvitationStatus.ACCEPTED: "Zaproszenie przyjęte",
    InvitationStatus.DECLINED: "Zaproszenie odrzucone",
}
SHARE_STATUS_LABELS = {
    ShareStatus.AWAITING: "Udział niezapisany",
    ShareStatus.SAVED: "Udział zapisany",
}
SIGN_REQUEST_STATUS_LABELS = {
    SignRequestStatus.PENDING: "Oczekuje",
    SignRequestStatus.COMPLETED: "Podpisana",
    SignRequestStatus.FAILED: "Nieudana",
    SignRequestStatus.CANCELLED: "Anulowana",
    SignRequestStatus.EXPIRED: "Wygasła",
}
_MONTHS = ("sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru")


def format_datetime(value: datetime) -> str:
    """Format in the computer's time zone; the server sends UTC."""
    local = value.astimezone()
    return f"{local.day} {_MONTHS[local.month - 1]} {local.year}, {local.hour}:{local.minute:02}"


def group_hex(value: str, size: int = 8) -> str:
    """Split a long hexadecimal value into blocks, so that a label can wrap it."""
    return " ".join(value[start:start + size] for start in range(0, len(value), size))


def short_hex(value: str | None, length: int = 16) -> str:
    """Shorten key IDs and hashes for tables; full values are shown in details."""
    if not value:
        return "—"
    return value if len(value) <= length else f"{value[:length]}…"
