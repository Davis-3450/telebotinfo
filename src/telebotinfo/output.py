"""Output rendering: rich tables for humans, JSON for scripts."""

from __future__ import annotations

import json
from typing import Any

from rich.console import Console
from rich.table import Table

console = Console()


def emit(data: Any, as_json: bool, *, title: str | None = None) -> None:
    """Print ``data`` as JSON (--json) or as a pretty rich table."""
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return

    if isinstance(data, list):
        if not data:
            console.print("[dim]no data[/dim]")
            return
        rows = [dict(item) if isinstance(item, dict) else {"value": item} for item in data]
        _table_from_rows(rows, title=title)
    elif isinstance(data, dict):
        _table_from_dict(data, title=title)
    else:
        console.print(data)


def _table_from_dict(data: dict[str, Any], *, title: str | None = None) -> None:
    table = Table(title=title)
    table.add_column("Key", style="bold")
    table.add_column("Value")
    for key, value in data.items():
        table.add_row(str(key), _fmt(value))
    console.print(table)


def _table_from_rows(rows: list[dict[str, Any]], *, title: str | None = None) -> None:
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    table = Table(title=title)
    for col in columns:
        table.add_column(col, style="bold" if col == "id" else None)
    for row in rows:
        table.add_row(*[_fmt(row.get(col)) for col in columns])
    console.print(table)


def _fmt(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, default=str)
    if value is None:
        return "[dim]—[/dim]"
    return str(value)
