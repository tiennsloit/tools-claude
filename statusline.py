#!/usr/bin/env python3
"""Claude Code status line: shows model, cwd, and current token usage.

Claude Code invokes this with a JSON payload on stdin and renders whatever
this script prints to stdout on the status line above the input prompt.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

# Approximate context window for percentage display.
CONTEXT_WINDOW_TOKENS = 200_000

# ANSI color codes. Claude Code renders these on the status line.
RESET = "\033[0m"
DIM = "\033[2m"
BOLD = "\033[1m"
CYAN = "\033[36m"
BLUE = "\033[34m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
MAGENTA = "\033[35m"


def colorize(text: str, *codes: str) -> str:
    return f"{''.join(codes)}{text}{RESET}"


def usage_color(pct: float) -> str:
    if pct >= 85:
        return RED
    if pct >= 60:
        return YELLOW
    return GREEN


def read_payload() -> dict[str, Any]:
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except (json.JSONDecodeError, ValueError):
        return {}


def latest_context_tokens(transcript_path: str | None) -> int | None:
    """Return tokens held in the current context (from the latest usage entry).

    The transcript is JSONL; assistant messages carry a `message.usage` block.
    The most recent one reflects what is currently loaded in the context window.
    """
    if not transcript_path:
        return None

    path = Path(transcript_path)
    if not path.is_file():
        return None

    last_usage: dict[str, Any] | None = None
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue
                usage = entry.get("message", {}).get("usage")
                if isinstance(usage, dict):
                    last_usage = usage
    except OSError:
        return None

    if not last_usage:
        return None

    return (
        int(last_usage.get("input_tokens", 0) or 0)
        + int(last_usage.get("cache_creation_input_tokens", 0) or 0)
        + int(last_usage.get("cache_read_input_tokens", 0) or 0)
        + int(last_usage.get("output_tokens", 0) or 0)
    )


def humanize_tokens(tokens: int) -> str:
    if tokens >= 1_000_000:
        return f"{tokens / 1_000_000:.1f}M"
    if tokens >= 1_000:
        return f"{tokens / 1_000:.1f}k"
    return str(tokens)


def shorten_dir(current_dir: str | None) -> str:
    if not current_dir:
        return "?"
    home = os.path.expanduser("~")
    if current_dir.startswith(home):
        current_dir = "~" + current_dir[len(home):]
    return os.path.basename(current_dir.rstrip("/")) or current_dir


def main() -> None:
    payload = read_payload()

    model = payload.get("model", {}).get("display_name") or "claude"
    workspace = payload.get("workspace", {})
    cwd = workspace.get("current_dir") or payload.get("cwd")
    cost = payload.get("cost", {})

    tokens = latest_context_tokens(payload.get("transcript_path"))

    parts = [
        colorize(model, BOLD, CYAN),
        colorize(shorten_dir(cwd), BLUE),
    ]

    if tokens is not None:
        pct = (tokens / CONTEXT_WINDOW_TOKENS) * 100
        color = usage_color(pct)
        token_str = colorize(f"{humanize_tokens(tokens)} tok ({pct:.0f}%)", color)
        if payload.get("exceeds_200k_tokens"):
            token_str += colorize(" !", BOLD, RED)
        parts.append(token_str)

    total_cost = cost.get("total_cost_usd")
    if isinstance(total_cost, (int, float)) and total_cost > 0:
        parts.append(colorize(f"${total_cost:.4f}", MAGENTA))

    separator = colorize(" | ", DIM)
    print(separator.join(parts))


if __name__ == "__main__":
    main()
