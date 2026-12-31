from __future__ import annotations


class ChatServiceError(Exception):
    """A service-level failure translated to HTTP by the API boundary."""

    def __init__(self, detail: str, *, status_code: int) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
