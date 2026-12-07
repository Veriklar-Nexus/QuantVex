"""Manifest-driven diagnostics orchestrator for users and developers."""

from __future__ import annotations

from pathlib import Path

import cli_experience as experience
from installation.context import load_installation_context
from installation.manifest import manifest_path, read_manifest


def _check_setup_prerequisites(layout: dict[str, Path]) -> list[str]:
    """Return only conditions that currently prevent Setup from proceeding."""
    from cli import discover_base_python

    context = load_installation_context(layout)
    issues: list[str] = []

    if discover_base_python(layout["python_root"]) is None:
        issues.append("Bundled Python runtime is missing.")

    if not layout["uv"].is_file():
        issues.append("Required setup tool 'uv' is missing.")

    if context.is_developer:
        if not layout["dev_root"].is_dir():
            issues.append("Developer workspace 'dev/' is missing.")
        elif not (layout["dev_root"] / "requirements-dev.lock").is_file():
            issues.append(
                "Development dependency lock 'dev/requirements-dev.lock' is missing."
            )

    return issues


def _run_pre_setup_doctor(layout: dict[str, Path]) -> int:
    """Diagnose Setup blockers without initializing or modifying the installation."""
    issues = _check_setup_prerequisites(layout)
    if issues:
        experience.section("QuantVex Doctor")
        experience.warning(
            "Setup cannot proceed because required items need attention."
        )
        for issue in issues:
            experience.message(f"  - {issue}")
        experience.message(
            "  What you can do: Resolve the issue(s) above, then run 'quantvex setup'."
        )
        return 1

    experience.warning("QuantVex environment is not ready.")
    experience.message(
        "  What you can do: Please run 'quantvex setup' to prepare the "
        "required environment, then try again."
    )
    return 1


def run_doctor(layout: dict[str, Path]) -> int:
    """Run pre-setup checks or initialized-environment diagnostics."""
    from cli import (
        environment_ready_from_report,
        inspect,
        run,
        venv_python_path,
        verify_application,
    )

    if not manifest_path(layout).is_file():
        return _run_pre_setup_doctor(layout)

    try:
        manifest = read_manifest(layout)
    except RuntimeError as exc:
        experience.error(
            "QuantVex installation information needs attention.",
            exc=exc,
        )
        return 1

    installation = manifest["installation"]
    capabilities = manifest.get("capabilities", {})
    profile = installation["type"]
    experience.section("QuantVex Doctor")
    experience.status("Installation profile", profile.upper())

    report = inspect(layout)
    if not environment_ready_from_report(report):
        experience.warning("The QuantVex environment is not ready.")
        experience.message(
            "  What you can do: Run 'quantvex setup', then run 'quantvex doctor' again."
        )
        return 1

    if verify_application(layout, show_output=False) != 0:
        experience.error("Some application components need attention.")
        return 1
    experience.success("Application installation checks passed.")

    if profile != "dev" or not capabilities.get("developer_diagnostics", False):
        experience.success("User diagnostics completed.")
        return 0

    dev_root = layout["dev_root"]
    dev_python = venv_python_path(layout["dev_venv"])
    failures = 0

    if capabilities.get("source_quality_checks", False):
        experience.progress("Checking source quality...")
        quality = run(
            [
                str(dev_python),
                "-m",
                "ruff",
                "check",
                "--config",
                str(dev_root / "pyproject.toml"),
                str(layout["control_center"]),
                str(layout["root"] / "quantvex_mind"),
                str(dev_root / "tests"),
            ],
            check=False,
            cwd=layout["root"],
        )
        experience.status(
            "Source quality",
            "Passed" if quality.returncode == 0 else "Needs attention",
            good=quality.returncode == 0,
        )
        failures += int(quality.returncode != 0)

    if capabilities.get("development_tests", False):
        experience.progress("Running development tests...")
        tests = run(
            [
                str(dev_python),
                "-m",
                "pytest",
                "-q",
                "--tb=no",
                str(dev_root / "tests"),
            ],
            check=False,
            cwd=layout["root"],
        )
        summary = next(
            (
                line.strip()
                for line in reversed(tests.stdout.splitlines())
                if " passed" in line or " failed" in line
            ),
            "No test summary was produced.",
        )
        experience.status(
            "Development tests",
            summary,
            good=tests.returncode == 0,
        )
        failures += int(tests.returncode != 0)

    if failures:
        experience.error("Developer diagnostics found issues that need attention.")
        return 1
    experience.success("All enabled diagnostics passed.")
    return 0
