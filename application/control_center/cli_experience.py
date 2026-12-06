"""Shared, human-readable presentation for the QuantVex CLI."""

from __future__ import annotations

import os
import sys
import traceback
from typing import TextIO


def developer_mode() -> bool:
    """Enable additional diagnostics without changing the communication tone."""
    return os.environ.get("QUANTVEX_CLI_VERBOSE", "").strip().casefold() in {
        "1",
        "true",
        "yes",
        "on",
    }


def message(text: str, *, stream: TextIO | None = None) -> None:
    print(text, file=stream if stream is not None else sys.stdout)


def section(title: str) -> None:
    message(f"\n{title}\n")


def progress(text: str) -> None:
    message(f"  {text}")


def success(text: str) -> None:
    message(f"[OK] {text}")


def warning(text: str, *, next_step: str | None = None) -> None:
    message(f"!  {text}", stream=sys.stderr)
    if next_step:
        message(f"   What you can do: {next_step}", stream=sys.stderr)


def error(
    text: str,
    *,
    next_step: str | None = None,
    exc: BaseException | None = None,
) -> None:
    message(f"[ERROR] {text}", stream=sys.stderr)
    if next_step:
        message(f"   What you can do: {next_step}", stream=sys.stderr)
    if exc is not None and developer_mode():
        message(f"\nTechnical details: {type(exc).__name__}: {exc}", stream=sys.stderr)
        traceback.print_exception(exc, file=sys.stderr)


def status(label: str, value: str, *, good: bool | None = None) -> None:
    marker = "[OK]" if good is True else "[!]" if good is False else "[ ]"
    message(f"{marker} {label}: {value}")


def diagnostic(text: str) -> None:
    if developer_mode():
        message(f"   {text}")
