"""Typer CLI — read-only audit/intelligence commands for Telegram bots.

Only bot-owner/authorized auditing. No destructive actions.
"""

from __future__ import annotations

import json as _json
import time as _time
from pathlib import Path
from typing import Annotated, Any, Optional

import typer

from telebotinfo.client import TelegramClient, TelegramError
from telebotinfo.config import resolve_token
from telebotinfo.output import emit
from telebotinfo.poller import Poller

app = typer.Typer(
    name="telebotinfo",
    help="Read-only audit/intelligence tool for Telegram bots.",
    no_args_is_help=True,
    add_completion=False,
)

_TokenArg = Annotated[
    Optional[str],
    typer.Option("--token", envvar="TELEGRAM_BOT_TOKEN", help="Bot token. Also read from TELEGRAM_BOT_TOKEN env var."),
]
_JsonFlag = Annotated[
    bool,
    typer.Option("--json", help="Emit raw JSON instead of pretty tables."),
]
_TimeoutArg = Annotated[
    float,
    typer.Option("--timeout", help="HTTP timeout in seconds."),
]


def _client(token: str | None, timeout: float = 60.0) -> TelegramClient:
    return TelegramClient(resolve_token(token), timeout=timeout)


@app.callback()
def main_callback() -> None:
    """Warnings shown on first interactive use."""
    pass


@app.command()
def getme(
    token: _TokenArg = None,
    json: _JsonFlag = False,
    timeout: _TimeoutArg = 60.0,
) -> None:
    """Show bot identity (getMe)."""
    with _client(token, timeout) as c:
        emit(c.get_me(), json, title="Bot (getMe)")


@app.command()
def chat(
    chat_id: Annotated[str, typer.Argument(help="Chat id or @username")],
    token: _TokenArg = None,
    json: _JsonFlag = False,
    timeout: _TimeoutArg = 60.0,
) -> None:
    """Show chat info (getChat)."""
    with _client(token, timeout) as c:
        emit(c.get_chat(chat_id), json, title=f"Chat {chat_id}")


@app.command()
def admins(
    chat_id: Annotated[str, typer.Argument(help="Chat id or @username")],
    token: _TokenArg = None,
    json: _JsonFlag = False,
    timeout: _TimeoutArg = 60.0,
) -> None:
    """List chat administrators (getChatAdministrators)."""
    with _client(token, timeout) as c:
        data = c.get_chat_admins(chat_id)
        emit(data, json, title=f"Administrators of {chat_id}")


@app.command()
def member(
    chat_id: Annotated[str, typer.Argument(help="Chat id or @username")],
    user_id: Annotated[int, typer.Argument(help="User id")],
    token: _TokenArg = None,
    json: _JsonFlag = False,
    timeout: _TimeoutArg = 60.0,
) -> None:
    """Show one member's status (getChatMember)."""
    with _client(token, timeout) as c:
        emit(c.get_chat_member(chat_id, user_id), json, title=f"Member {user_id} in {chat_id}")


@app.command()
def membercount(
    chat_id: Annotated[str, typer.Argument(help="Chat id or @username")],
    token: _TokenArg = None,
    json: _JsonFlag = False,
    timeout: _TimeoutArg = 60.0,
) -> None:
    """Show member count (getChatMemberCount)."""
    with _client(token, timeout) as c:
        emit({"chat": chat_id, "member_count": c.get_chat_member_count(chat_id)}, json)


@app.command()
def profile(
    user_id: Annotated[int, typer.Argument(help="User id")],
    token: _TokenArg = None,
    json: _JsonFlag = False,
    timeout: _TimeoutArg = 60.0,
) -> None:
    """Show user profile photos (getUserProfilePhotos)."""
    with _client(token, timeout) as c:
        emit(c.get_user_profile_photos(user_id), json, title=f"Profile photos of {user_id}")


@app.command()
def webhook(
    token: _TokenArg = None,
    json: _JsonFlag = False,
    timeout: _TimeoutArg = 60.0,
) -> None:
    """Show webhook config (getWebhookInfo). Blocks getUpdates if set."""
    with _client(token, timeout) as c:
        emit(c.get_webhook_info(), json, title="Webhook info")


@app.command()
def diag(
    token: _TokenArg = None,
    json: _JsonFlag = False,
    timeout: _TimeoutArg = 60.0,
) -> None:
    """Run all health checks: identity, scope, webhook, reachability, latency."""
    rows: list[dict[str, str]] = []

    def add(check: str, status: str, detail: str) -> None:
        rows.append({"check": check, "status": status, "detail": detail})

    with _client(token, timeout) as c:
        # 1. Identity / token validity
        try:
            t0 = _time.monotonic()
            me = c.get_me()
            latency_ms = int((_time.monotonic() - t0) * 1000)
            flags = ", ".join(k for k in ("is_bot", "can_join_groups", "can_read_all_group_messages") if me.get(k))
            add(
                "Token/identity",
                "PASS",
                f"@{me.get('username')} id={me.get('id')} {flags} (latency {latency_ms}ms)",
            )
        except TelegramError as e:
            add("Token/identity", "FAIL", str(e))
            emit(rows, json, title="Diagnostics")
            return

        # 2. Token scope
        try:
            rights = c.get_my_default_administrator_rights()
            if not rights:
                add("Token scope", "WARN", "no custom default admin rights (bot defaults)")
            else:
                perms = ", ".join(k for k, v in rights.items() if v is True) or "none"
                add("Token scope", "PASS", f"custom rights: {perms}")
        except TelegramError as e:
            add("Token scope", "FAIL", str(e))

        # 3. Webhook
        try:
            wh = c.get_webhook_info()
            if wh.get("url"):
                pending = wh.get("pending_update_count", 0)
                detail = f"url={wh['url']} pending={pending}"
                if wh.get("last_error_message"):
                    detail += f" | last_error={wh['last_error_message']}"
                add("Webhook", "WARN", detail)
            else:
                add("Webhook", "PASS", "none set (uses polling)")
        except TelegramError as e:
            add("Webhook", "FAIL", str(e))

        # 4. Reachability (getUpdates) — skipped when a webhook is set (409 conflict)
        try:
            t0 = _time.monotonic()
            updates = c.get_updates(limit=1, timeout=1)
            latency_ms = int((_time.monotonic() - t0) * 1000)
            if updates:
                add("Reachability", "PASS", f"endpoint responds, {len(updates)} queued (latency {latency_ms}ms)")
            else:
                add("Reachability", "PASS", f"endpoint responds, no queued updates (latency {latency_ms}ms)")
        except TelegramError as e:
            if e.error_code == 409:
                add("Reachability", "SKIP", "webhook set — polling unavailable by design")
            else:
                add("Reachability", "FAIL", str(e))

    emit(rows, json, title="Diagnostics")


@app.command()
def poll(
    out: Annotated[str, typer.Option(help="Output JSONL file (append).")] = "updates.jsonl",
    state: Annotated[str, typer.Option(help="State file with last processed offset.")] = ".telebotinfo_state.json",
    limit: Annotated[int, typer.Option(help="Max updates per request.")] = 100,
    timeout: Annotated[int, typer.Option(help="Long-poll timeout seconds.")] = 50,
    loops: Annotated[int, typer.Option(help="Max poll iterations (-1 = forever).")] = -1,
    chat_id: Annotated[Optional[str], typer.Option(help="Filter dump to a single chat id/@username.")] = None,
    token: _TokenArg = None,
) -> None:
    """Long-poll getUpdates, append to JSONL, persist offset (Ctrl+C to stop)."""
    with _client(token) as c:
        allowed = None
        if chat_id:
            allowed = ["message", "edited_message", "channel_post", "edited_channel_post"]
        poller = Poller(c, state_file=state)
        total = poller.poll(
            out=out, limit=limit, timeout=timeout, max_loops=loops, allowed_updates=allowed
        )
    typer.echo(f"Wrote {total} update(s) to {out}")


@app.command()
def file(
    file_id: Annotated[str, typer.Argument(help="Telegram file_id")],
    out: Annotated[str, typer.Option("--out", help="Destination path. Default: remote filename.")] = "",
    token: _TokenArg = None,
    timeout: _TimeoutArg = 60.0,
) -> None:
    """Resolve a file_id and download its bytes (getFile + download)."""
    with _client(token, timeout) as c:
        info = c.get_file(file_id)
        path = out or info["file_path"].rsplit("/", 1)[-1]
        data = c.get_file_bytes(info["file_path"])
        Path(path).write_bytes(data)
    emit({"file_path": info["file_path"], "saved_to": path, "bytes": len(data)}, False, title="File")


@app.command("call")
def call_method(
    method: Annotated[str, typer.Argument(help="Any Bot API method, e.g. getChatMemberCount")],
    params: Annotated[Optional[str], typer.Option(help="JSON object of parameters.")] = None,
    token: _TokenArg = None,
    json: _JsonFlag = False,
    timeout: _TimeoutArg = 60.0,
) -> None:
    """Generic escape hatch: call ANY Bot API method (read-only use at your own discretion)."""
    with _client(token, timeout) as c:
        kwargs = _json.loads(params) if params else {}
        result = c.call(method, **kwargs)
        emit(result, json, title=method)


if __name__ == "__main__":
    app()
