"""Basic QuantVex prompt receiver and Intent Advisor handoff."""

from quantvex_mind.intent_advisor import receive_prompt as receive_intent_advisor_prompt


def receive_prompt(prompt: str) -> str:
    """Forward the original user prompt to the Intent Advisor."""
    return receive_intent_advisor_prompt(prompt)
