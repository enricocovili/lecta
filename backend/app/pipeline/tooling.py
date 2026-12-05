"""What every assistant's tools share: the result a tool returns, the error the model can fix, argument helpers.

Every tool takes JSON arguments and returns text for the model (`ToolResult`); a problem the model can fix (a bad path, a
text not found…) is a `ToolError`, sent back to it as an error result.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from typing import Any

MAX_RESULT_CHARS = 30_000
MAX_READ_LINES = 1200


class ToolError(Exception):
    """A problem the model can fix (bad path, text not found, …)."""


@dataclass
class ToolResult:
    text: str
    summary: str = ""
    ok: bool = True
    images: list[dict[str, Any]] = field(default_factory=list)  # [{blob, mime, width, height, label}]
    wrote: bool = False


def obj(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    """The JSON schema of a tool's arguments."""
    return {"type": "object", "properties": props, "required": required or []}


def clip(text: str, limit: int = MAX_RESULT_CHARS) -> str:
    return text if len(text) <= limit else text[:limit] + f"\n… (tagliato: {len(text) - limit} caratteri in più)"


def int_arg(args: dict[str, Any], key: str, default: int | None = None) -> int | None:
    v = args.get(key)
    if v is None or v == "":
        return default
    try:
        return int(v)
    except (TypeError, ValueError) as e:
        raise ToolError(f"{key} must be an integer") from e


def str_arg(args: dict[str, Any], key: str, required: bool = True) -> str:
    v = args.get(key)
    if v is None:
        if required:
            raise ToolError(f"missing argument: {key}")
        return ""
    if not isinstance(v, str):
        raise ToolError(f"{key} must be a string")
    return v


def nearest(text: str, search: str) -> str:
    """Where in `text` the first line of a `search` that wasn't found most likely is (a hint for the model), or ""."""
    first = next((ln.strip() for ln in search.split("\n") if ln.strip()), "")
    if not first:
        return ""
    lines = text.split("\n")
    best, best_i = 0.0, -1
    for i, ln in enumerate(lines):
        r = difflib.SequenceMatcher(None, first, ln.strip()).ratio()
        if r > best:
            best, best_i = r, i
    if best < 0.55:
        return ""
    a, b = max(0, best_i - 1), min(len(lines), best_i + 3)
    return f" Il testo più simile è alla riga {best_i + 1}:\n" + "\n".join(lines[a:b])
