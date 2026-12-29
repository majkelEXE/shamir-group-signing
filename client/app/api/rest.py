"""REST client with one method per server endpoint.

The first line of every method docstring names its endpoint. Requests go over
HTTPS to the address from the login window, and every call except ``login``
sends the JWT in the ``Authorization: Bearer`` header. Documents and signatures
travel as base64, shares in the JSON format of ``serialize_share``.
"""

import base64
import hashlib
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from common.crypto.serialization import deserialize_share, serialize_share
from common.crypto.sss import Share
from client.app.models import (
    Decision,
    GroupDetail,
    GroupMember,
    GroupStatus,
    GroupSummary,
    InvitationStatus,
    ShareStatus,
    SignRequestDetail,
    SignRequestRole,
    SignRequestStatus,
    SignRequestSummary,
    SignResponse,
    User,
)

DEFAULT_CERTIFICATE_PATH = Path(__file__).resolve().parents[3] / "server" / "certs" / "server.crt"


class ApiError(Exception):
    """Failed request; ``status_code`` is None when the server could not be reached."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def _extract_error_message(raw_body: bytes, fallback: str) -> str:
    """Read FastAPI's JSON 'detail' field when available, otherwise use the fallback."""
    if not raw_body:
        return fallback
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return fallback

    if isinstance(payload, dict) and "detail" in payload:
        detail = payload["detail"]
        if isinstance(detail, str):
            return detail
        return str(detail)
    return fallback


def _parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _parse_user(data: dict[str, Any]) -> User:
    return User(
        id=int(data["id"]),
        username=str(data["username"]),
        online=bool(data["online"]),
    )


def _parse_group_member(data: dict[str, Any]) -> GroupMember:
    return GroupMember(
        user_id=int(data["user_id"]),
        username=str(data["username"]),
        invitation_status=InvitationStatus(data["invitation_status"]),
        share_status=ShareStatus(data["share_status"]),
    )


def _parse_group_summary(data: dict[str, Any]) -> GroupSummary:
    return GroupSummary(
        id=int(data["id"]),
        name=str(data["name"]),
        threshold=int(data["threshold"]),
        member_count=int(data["member_count"]),
        status=GroupStatus(data["status"]),
        created_by=int(data["created_by"]),
        created_by_username=str(data["created_by_username"]),
        my_invitation_status=InvitationStatus(data["my_invitation_status"]),
        my_share_status=ShareStatus(data["my_share_status"]),
        created_at=_parse_datetime(data["created_at"]),
    )


def _parse_group_detail(data: dict[str, Any]) -> GroupDetail:
    members: list[GroupMember] = []
    for item in data["members"]:
        members.append(_parse_group_member(item))

    return GroupDetail(
        id=int(data["id"]),
        name=str(data["name"]),
        threshold=int(data["threshold"]),
        member_count=int(data["member_count"]),
        status=GroupStatus(data["status"]),
        created_by=int(data["created_by"]),
        created_by_username=str(data["created_by_username"]),
        my_invitation_status=InvitationStatus(data["my_invitation_status"]),
        my_share_status=ShareStatus(data["my_share_status"]),
        created_at=_parse_datetime(data["created_at"]),
        public_key_pem=data["public_key_pem"],
        key_id=data["key_id"],
        members=tuple(members),
    )


def _parse_sign_response(data: dict[str, Any]) -> SignResponse:
    return SignResponse(
        user_id=int(data["user_id"]),
        username=str(data["username"]),
        decision=Decision(data["decision"]),
        reason=data["reason"],
        created_at=_parse_datetime(data["created_at"]),
    )


def _parse_sign_request_summary(data: dict[str, Any]) -> SignRequestSummary:
    raw_decision = data.get("my_decision")
    my_decision = Decision(raw_decision) if raw_decision is not None else None
    return SignRequestSummary(
        id=int(data["id"]),
        group_id=int(data["group_id"]),
        group_name=str(data["group_name"]),
        initiator_id=int(data["initiator_id"]),
        initiator_username=str(data["initiator_username"]),
        doc_name=str(data["doc_name"]),
        doc_sha256=str(data["doc_sha256"]),
        status=SignRequestStatus(data["status"]),
        threshold=int(data["threshold"]),
        approvals=int(data["approvals"]),
        rejections=int(data["rejections"]),
        my_decision=my_decision,
        created_at=_parse_datetime(data["created_at"]),
    )


def _parse_sign_request_detail(data: dict[str, Any]) -> SignRequestDetail:
    raw_decision = data.get("my_decision")
    my_decision = Decision(raw_decision) if raw_decision is not None else None

    responses: list[SignResponse] = []
    for item in data["responses"]:
        responses.append(_parse_sign_response(item))

    return SignRequestDetail(
        id=int(data["id"]),
        group_id=int(data["group_id"]),
        group_name=str(data["group_name"]),
        initiator_id=int(data["initiator_id"]),
        initiator_username=str(data["initiator_username"]),
        doc_name=str(data["doc_name"]),
        doc_sha256=str(data["doc_sha256"]),
        status=SignRequestStatus(data["status"]),
        threshold=int(data["threshold"]),
        approvals=int(data["approvals"]),
        rejections=int(data["rejections"]),
        my_decision=my_decision,
        created_at=_parse_datetime(data["created_at"]),
        doc_content=base64.b64decode(data["doc_content"], validate=True),
        responses=tuple(responses),
    )


class ApiClient:
    def __init__(
        self,
        server_address: str,
        access_token: str | None = None,
        certificate_path: str | Path | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.base_url = f"https://{server_address}"
        self.access_token = access_token
        if certificate_path is None:
            self.certificate_path = DEFAULT_CERTIFICATE_PATH
        else:
            self.certificate_path = Path(certificate_path)
        self.timeout = timeout

    def _build_ssl_context(self) -> ssl.SSLContext:
        if not self.certificate_path.is_file():
            raise ApiError(
                f"Server certificate not found: {self.certificate_path}",
                status_code=None,
            )
        try:
            context = ssl.create_default_context(cafile=str(self.certificate_path))
            context.verify_flags |= ssl.VERIFY_X509_STRICT
        except (OSError, ssl.SSLError) as exc:
            raise ApiError(f"Invalid server certificate: {exc}", status_code=None) from None
        return context

    def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        authenticated: bool = True,
    ) -> bytes:
        url = f"{self.base_url}{path}"
        headers = {"Accept": "application/json"}
        if authenticated and self.access_token is not None:
            headers["Authorization"] = f"Bearer {self.access_token}"

        data: bytes | None = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif method == "POST":
            data = b""

        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=self._build_ssl_context()),
        )

        try:
            with opener.open(request, timeout=self.timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            raw_error = exc.read()
            fallback = exc.reason or f"HTTP {exc.code}"
            message = _extract_error_message(raw_error, fallback)
            raise ApiError(message, status_code=exc.code) from None
        except (urllib.error.URLError, ssl.SSLError, TimeoutError, OSError) as exc:
            raise ApiError(str(exc), status_code=None) from None

    def _request_json(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        authenticated: bool = True,
    ) -> Any:
        raw = self._request(method, path, body=body, authenticated=authenticated)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(f"Invalid JSON response from server: {exc}", status_code=None) from None

    def login(self, username: str, password: str) -> str:
        """POST /auth/login

        Return the JWT and keep it for the following requests.
        """
        data = self._request_json(
            "POST",
            "/auth/login",
            body={"username": username, "password": password},
            authenticated=False,
        )
        try:
            token = str(data["access_token"])
        except (KeyError, TypeError) as exc:
            raise ApiError(f"Unexpected login response: {exc}", status_code=None) from None
        self.access_token = token
        return token

    def me(self) -> User:
        """GET /me"""
        data = self._request_json("GET", "/me")
        try:
            return _parse_user(data)
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(f"Unexpected user response: {exc}", status_code=None) from None

    def list_users(self) -> list[User]:
        """GET /users

        All accounts, including their online state, for inviting to a group.
        """
        data = self._request_json("GET", "/users")
        try:
            users: list[User] = []
            for item in data:
                users.append(_parse_user(item))
            return users
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(f"Unexpected users response: {exc}", status_code=None) from None

    def create_group(self, name: str, threshold: int, invitee_ids: list[int]) -> GroupDetail:
        """POST /groups"""
        data = self._request_json(
            "POST",
            "/groups",
            body={"name": name, "threshold": threshold, "invitee_ids": invitee_ids},
        )
        try:
            return _parse_group_detail(data)
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(f"Unexpected group response: {exc}", status_code=None) from None

    def list_groups(self) -> list[GroupSummary]:
        """GET /groups"""
        data = self._request_json("GET", "/groups")
        try:
            groups: list[GroupSummary] = []
            for item in data:
                groups.append(_parse_group_summary(item))
            return groups
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(f"Unexpected groups response: {exc}", status_code=None) from None

    def get_group(self, group_id: int) -> GroupDetail:
        """GET /groups/{group_id}"""
        data = self._request_json("GET", f"/groups/{group_id}")
        try:
            return _parse_group_detail(data)
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(f"Unexpected group response: {exc}", status_code=None) from None

    def accept_invitation(self, group_id: int) -> None:
        """POST /groups/{group_id}/accept"""
        self._request("POST", f"/groups/{group_id}/accept")

    def decline_invitation(self, group_id: int) -> None:
        """POST /groups/{group_id}/decline"""
        self._request("POST", f"/groups/{group_id}/decline")

    def generate_key(self, group_id: int) -> None:
        """POST /groups/{group_id}/generate

        Only starts key creation; members learn about their shares from ``share_ready``.
        """
        self._request("POST", f"/groups/{group_id}/generate")

    def get_my_share(self, group_id: int) -> Share:
        """GET /groups/{group_id}/my-share"""
        raw = self._request("GET", f"/groups/{group_id}/my-share")
        try:
            return deserialize_share(raw)
        except (TypeError, ValueError) as exc:
            raise ApiError(f"Invalid share received from server: {exc}", status_code=None) from None

    def acknowledge_share(self, group_id: int) -> None:
        """POST /groups/{group_id}/shares/ack

        Call only after the encrypted share file has been saved.
        """
        self._request("POST", f"/groups/{group_id}/shares/ack")

    def create_sign_request(
        self, group_id: int, doc_name: str, document: bytes, share: Share
    ) -> SignRequestDetail:
        """POST /sign-requests

        The SHA-256 of ``document`` is computed here and sent with it.
        """
        share_payload = json.loads(serialize_share(share).decode("utf-8"))
        data = self._request_json(
            "POST",
            "/sign-requests",
            body={
                "group_id": group_id,
                "doc_name": doc_name,
                "doc_sha256": hashlib.sha256(document).hexdigest(),
                "doc_content": base64.b64encode(document).decode("ascii"),
                "share": share_payload,
            },
        )
        try:
            return _parse_sign_request_detail(data)
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(f"Unexpected sign request response: {exc}", status_code=None) from None

    def list_sign_requests(self, role: SignRequestRole) -> list[SignRequestSummary]:
        """GET /sign-requests"""
        query = urllib.parse.urlencode({"role": role.value})
        data = self._request_json("GET", f"/sign-requests?{query}")
        try:
            items: list[SignRequestSummary] = []
            for item in data:
                items.append(_parse_sign_request_summary(item))
            return items
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(f"Unexpected sign requests response: {exc}", status_code=None) from None

    def get_sign_request(self, request_id: int) -> SignRequestDetail:
        """GET /sign-requests/{request_id}"""
        data = self._request_json("GET", f"/sign-requests/{request_id}")
        try:
            return _parse_sign_request_detail(data)
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(f"Unexpected sign request response: {exc}", status_code=None) from None

    def approve(self, request_id: int, share: Share) -> None:
        """POST /sign-requests/{request_id}/approve"""
        share_payload = json.loads(serialize_share(share).decode("utf-8"))
        self._request("POST", f"/sign-requests/{request_id}/approve", body={"share": share_payload})

    def reject(self, request_id: int, reason: str | None = None) -> None:
        """POST /sign-requests/{request_id}/reject"""
        self._request("POST", f"/sign-requests/{request_id}/reject", body={"reason": reason})

    def cancel(self, request_id: int) -> None:
        """POST /sign-requests/{request_id}/cancel"""
        self._request("POST", f"/sign-requests/{request_id}/cancel")

    def get_signature(self, request_id: int) -> bytes:
        """GET /sign-requests/{request_id}/signature

        Return the DER signature bytes.
        """
        data = self._request_json("GET", f"/sign-requests/{request_id}/signature")
        try:
            return base64.b64decode(data["signature"], validate=True)
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError(f"Unexpected signature response: {exc}", status_code=None) from None
