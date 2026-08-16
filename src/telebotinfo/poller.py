"""Long polling of getUpdates with persistent offset and JSONL dump.

Bot API returns only *new* updates (within a ~24h window). A persistent
offset file guarantees we never reprocess or skip updates across runs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

DEFAULT_STATE = ".telebotinfo_state.json"
DEFAULT_OUT = "updates.jsonl"


class UpdateSource(Protocol):
    """Duck-typed subset of TelegramClient needed by Poller."""

    def get_updates(
        self,
        *,
        offset: int | None = None,
        limit: int = 100,
        timeout: int = 50,
        allowed_updates: list[str] | None = None,
    ) -> list[dict[str, Any]]: ...


class Poller:
    def __init__(
        self,
        client: UpdateSource,
        *,
        state_file: str | Path = DEFAULT_STATE,
    ) -> None:
        self.client = client
        self.state_file = Path(state_file)

    def _load_offset(self) -> int | None:
        if not self.state_file.exists():
            return None
        try:
            return json.loads(self.state_file.read_text())["offset"]
        except (json.JSONDecodeError, KeyError):
            return None

    def _save_offset(self, offset: int) -> None:
        self.state_file.write_text(json.dumps({"offset": offset}))

    def poll(
        self,
        *,
        limit: int = 100,
        timeout: int = 50,
        out: str | Path = DEFAULT_OUT,
        allowed_updates: list[str] | None = None,
        max_loops: int = -1,
        quiet: bool = False,
    ) -> int:
        """Poll getUpdates, append updates to ``out`` JSONL, persist offset.

        Returns total number of updates written. ``max_loops=-1`` loops until
        Ctrl+C.
        """
        offset = self._load_offset()
        out_path = Path(out)
        total = 0
        loops = 0

        while max_loops < 0 or loops < max_loops:
            loops += 1
            updates = self.client.get_updates(
                offset=offset, limit=limit, timeout=timeout, allowed_updates=allowed_updates
            )
            if not updates:
                continue
            with out_path.open("a", encoding="utf-8") as fh:
                for upd in updates:
                    fh.write(json.dumps(upd, ensure_ascii=False) + "\n")
                    total += 1
            offset = updates[-1]["update_id"] + 1
            self._save_offset(offset)
            if not quiet:
                print(
                    f"\r[telebotinfo] {total} updates | last_id={offset - 1} | "
                    f"file={out_path.name}    ",
                    end="",
                    flush=True,
                )
        if not quiet:
            print()
        return total

    @staticmethod
    def describe_update(update: dict[str, Any]) -> str:
        """Short human summary of one update."""
        for kind in ("message", "edited_message", "channel_post", "edited_channel_post"):
            msg = update.get(kind)
            if msg:
                from_user = (msg.get("from") or {}).get("username") or (msg.get("from") or {}).get(
                    "id"
                )
                chat = (msg.get("chat") or {}).get("title") or (msg.get("chat") or {}).get("id")
                text = (msg.get("text") or msg.get("caption") or "")[:60]
                return f"{kind}: chat={chat} user={from_user} text={text!r}"
        for kind in ("callback_query", "inline_query", "chosen_inline_result", "my_chat_member"):
            if kind in update:
                return f"{kind}: id={update[kind].get('id')}"
        return f"update_id={update.get('update_id')}"
