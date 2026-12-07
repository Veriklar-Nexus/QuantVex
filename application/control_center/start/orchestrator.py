"""Pre-launch orchestration for QuantVex.

Detailed checkers are added here as their requirements are implemented. Start
must not update or overwrite existing components; only explicitly permitted
missing-item restoration may run automatically.
"""

from __future__ import annotations

from pathlib import Path

from installation.context import InstallationContext, load_installation_context


def run_start(layout: dict[str, Path]) -> int:
    """Resolve installation identity and hand off to the launch workflow."""
    context = load_installation_context(layout)
    return start_with_context(context)


def start_with_context(context: InstallationContext) -> int:
    """Run current readiness gates and launch QuantVex."""
    from cli import (
        environment_ready_from_report,
        experience,
        inspect,
        report_environment_not_ready,
    )

    layout = context.layout
    if not environment_ready_from_report(inspect(layout)):
        report_environment_not_ready()
        return 2

    import sys

    root = str(context.root)
    if root not in sys.path:
        sys.path.insert(0, root)

    try:
        from quantvex_mind.quantvex import receive_prompt
    except ImportError as exc:
        experience.error(
            "QuantVex could not start.",
            next_step=(
                "Something is not working as expected. "
                "Please diagnose the issue by running: quantvex doctor"
            ),
            exc=exc,
        )
        return 1

    experience.section("QuantVex Mind")
    experience.message("Great! You are connected to the QuantVex Mind.")
    experience.message("Type /exit or /quit whenever you are ready to finish.\n")
    while True:
        try:
            prompt = input("You: ")
        except (EOFError, KeyboardInterrupt):
            experience.message("\nYour QuantVex session has ended.")
            return 0
        if prompt.strip().casefold() in {"/exit", "/quit"}:
            experience.message("Your QuantVex session has ended.")
            return 0
        if not prompt.strip():
            continue
        response = receive_prompt(prompt)
        experience.message(f"Intent Advisor: {response}\n")
