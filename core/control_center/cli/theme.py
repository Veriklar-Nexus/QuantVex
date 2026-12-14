"""Shared terminal theme loading and ANSI color helpers."""
from __future__ import annotations

import json
from pathlib import Path

THEME_FILE = Path(__file__).with_name("terminal_theme.json")
DEFAULT_PALETTE = {
    "primary": (16, 165, 188),
    "secondary": (28, 124, 79),
}


def load_terminal_palette() -> dict[str, tuple[int, int, int]]:
    """Load the project-wide default palette, falling back safely if invalid."""
    try:
        data = json.loads(THEME_FILE.read_text(encoding="utf-8"))
        colors = data["colors"]
        palette = {}
        for role, fallback in DEFAULT_PALETTE.items():
            rgb = colors[role]["rgb"]
            if (not isinstance(rgb, list) or len(rgb) != 3
                    or any(type(channel) is not int or not 0 <= channel <= 255 for channel in rgb)):
                raise ValueError(f"Invalid RGB value for {role}")
            palette[role] = tuple(rgb)
        return palette
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        return dict(DEFAULT_PALETTE)


def ansi_color(rgb: tuple[int, int, int]) -> str:
    """Return a 24-bit ANSI foreground color sequence."""
    return f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"
