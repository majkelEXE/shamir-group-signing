"""In-memory store for temporary SSS shares during group key generation and signing."""

import threading

from common.crypto.sss import Share


class ShareStore:
    """Keep shares in RAM only while a group key is being created or a document is being signed."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._group_shares: dict[int, dict[int, Share]] = {}
        self._request_shares: dict[int, dict[int, Share]] = {}

    def put_group_shares(self, group_id: int, shares: dict[int, Share]) -> None:
        """Store newly generated shares for a group in memory."""
        with self._lock:
            self._group_shares[group_id] = dict(shares)

    def get_group_share(self, group_id: int, user_id: int) -> Share | None:
        """Return a member's share without removing it, or None when unavailable."""
        with self._lock:
            if group_id not in self._group_shares:
                return None

            group_bucket = self._group_shares[group_id]
            if user_id not in group_bucket:
                return None

            return group_bucket[user_id]

    def remove_group_share(self, group_id: int, user_id: int) -> bool:
        """Remove one member's share after acknowledgment and drop the group bucket when empty."""
        with self._lock:
            if group_id not in self._group_shares:
                return False

            group_bucket = self._group_shares[group_id]
            if user_id not in group_bucket:
                return False

            del group_bucket[user_id]
            if len(group_bucket) == 0:
                del self._group_shares[group_id]

            return True

    def discard_group(self, group_id: int) -> None:
        """Delete all remaining shares for a group."""
        with self._lock:
            if group_id in self._group_shares:
                del self._group_shares[group_id]

    def has_group(self, group_id: int) -> bool:
        """Return True if any shares are still stored for the group."""
        with self._lock:
            if group_id in self._group_shares:
                return True
            return False

    def add_request_share(self, request_id: int, user_id: int, share: Share) -> list[Share]:
        """Add a member's share to a signing request and return all shares collected so far."""
        with self._lock:
            if request_id not in self._request_shares:
                self._request_shares[request_id] = {}

            self._request_shares[request_id][user_id] = share

            collected: list[Share] = []
            for saved_share in self._request_shares[request_id].values():
                collected.append(saved_share)
            return collected

    def get_request_shares(self, request_id: int) -> list[Share]:
        """Return all shares collected so far for a signing request."""
        with self._lock:
            if request_id not in self._request_shares:
                return []

            collected: list[Share] = []
            for saved_share in self._request_shares[request_id].values():
                collected.append(saved_share)
            return collected

    def discard_request(self, request_id: int) -> None:
        """Delete all shares collected for a signing request."""
        with self._lock:
            if request_id in self._request_shares:
                del self._request_shares[request_id]

    def clear(self) -> None:
        """Remove all stored group and signing request shares."""
        with self._lock:
            self._group_shares.clear()
            self._request_shares.clear()


store = ShareStore()
