"""Minimal Telegram Bot API client on top of httpx.

The core is ``call(method, **params)`` which can invoke ANY Bot API method,
making the tool fully generic and future-proof. Typed convenience methods
sit on top for the audit commands.
"""

from __future__ import annotations

import time
from typing import Any, BinaryIO, Callable

import httpx

API_BASE = "https://api.telegram.org/bot{token}"
DEFAULT_TIMEOUT = 60.0


class TelegramError(RuntimeError):
    """Error returned by the Telegram Bot API."""

    def __init__(self, error_code: int, description: str, parameters: dict | None = None):
        super().__init__(f"[{error_code}] {description}")
        self.error_code = error_code
        self.description = description
        self.parameters = parameters or {}


class TelegramClient:
    def __init__(
        self,
        token: str,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.token = token
        self.timeout = timeout
        self._http = httpx.Client(
            base_url=API_BASE.format(token=token),
            timeout=timeout,
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "TelegramClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def call(self, method: str, **params: Any) -> Any:
        """Invoke any Bot API method and return the parsed ``result``."""
        resp = self._http.post(method, json=params or None)
        self._raise_for_error(resp)
        return resp.json()["result"]

    def _raise_for_error(self, resp: httpx.Response) -> None:
        if resp.status_code >= 300:
            body = resp.json() if resp.content else {}
            error = body.get("error_code", resp.status_code)
            if error == 429:
                retry_after = (body.get("parameters") or {}).get("retry_after", 1)
                time.sleep(retry_after)
            raise TelegramError(error, body.get("description", resp.text), body.get("parameters"))

    # --- Typed convenience methods (all read-only) -------------------------

    def get_me(self) -> dict[str, Any]:
        return self.call("getMe")

    def get_chat(self, chat_id: str | int) -> dict[str, Any]:
        return self.call("getChat", chat_id=chat_id)

    def get_chat_admins(self, chat_id: str | int) -> list[dict[str, Any]]:
        return self.call("getChatAdministrators", chat_id=chat_id)

    def get_chat_member(self, chat_id: str | int, user_id: int) -> dict[str, Any]:
        return self.call("getChatMember", chat_id=chat_id, user_id=user_id)

    def get_chat_member_count(self, chat_id: str | int) -> int:
        return self.call("getChatMemberCount", chat_id=chat_id)

    def get_user_profile_photos(self, user_id: int, *, offset: int = 0, limit: int = 100) -> dict[str, Any]:
        return self.call(
            "getUserProfilePhotos", user_id=user_id, offset=offset, limit=limit
        )

    def get_webhook_info(self) -> dict[str, Any]:
        return self.call("getWebhookInfo")

    def get_file(self, file_id: str) -> dict[str, Any]:
        return self.call("getFile", file_id=file_id)

    def get_file_bytes(self, file_path: str) -> bytes:
        return self._http.get(
            f"https://api.telegram.org/file/bot{self.token}/{file_path}"
        ).content

    def get_updates(
        self,
        *,
        offset: int | None = None,
        limit: int = 100,
        timeout: int = 50,
        allowed_updates: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit, "timeout": timeout}
        if offset is not None:
            params["offset"] = offset
        if allowed_updates is not None:
            params["allowed_updates"] = allowed_updates
        return self.call("getUpdates", **params)
