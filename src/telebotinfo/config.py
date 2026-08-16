"""Configuration helpers: bot token from env var or --token flag."""

from __future__ import annotations

import os

import typer

ENV_TOKEN = "TELEGRAM_BOT_TOKEN"

TOKEN_HINT = (
    "Provide a bot token via --token or the TELEGRAM_BOT_TOKEN environment "
    "variable. Never paste a token in interactive shells."
)


def resolve_token(flag: str | None) -> str:
    """Return token from flag or env. Raise a clear error if neither set."""
    token = flag or os.environ.get(ENV_TOKEN)
    if not token:
        raise typer.BadParameter(TOKEN_HINT)
    if not token.split(":")[0].isdigit():
        raise typer.BadParameter("Malformed token: expected '<bot_id>:<auth_hash>'")
    return token
