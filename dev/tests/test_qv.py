"""Tests for the basic QV prompt receiver."""

import pytest

from quantvex_mind.qv import receive_prompt


@pytest.mark.parametrize(
    "prompt",
    [
        "Hello, QuantVex.",
        "Please research this topic.",
        "A prompt with numbers 123 and symbols !?",
        "",
    ],
)
def test_receive_prompt_returns_only_hi(prompt: str) -> None:
    assert receive_prompt(prompt) == "hi"
