"""Tests for the basic QuantVex-to-Intent-Advisor prompt handoff."""

import pytest

from quantvex_mind.intent_advisor import receive_prompt as receive_intent_advisor_prompt
from quantvex_mind.quantvex import receive_prompt


@pytest.mark.parametrize(
    "prompt",
    [
        "Hello, QuantVex.",
        "Please research this topic.",
        "A prompt with numbers 123 and symbols !?",
        "",
    ],
)
def test_quantvex_forwards_prompt_and_returns_intent_advisor_acknowledgement(
    prompt: str,
) -> None:
    assert receive_prompt(prompt) == "I will guide you"


@pytest.mark.parametrize(
    "prompt",
    [
        "Hello, QuantVex.",
        "Please research this topic.",
        "",
    ],
)
def test_intent_advisor_acknowledges_prompt_without_processing(prompt: str) -> None:
    assert receive_intent_advisor_prompt(prompt) == "I will guide you"
