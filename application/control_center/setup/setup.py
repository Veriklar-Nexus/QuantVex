"""Prepare QuantVex application and optional developer environments."""

from __future__ import annotations

import os
from pathlib import Path

import cli_experience as experience
from cli import (
    cleanup_first_run_launchers,
    discover_base_python,
    ensure_environment,
    ensure_layout_directories,
    platform_key,
    python_details,
    run,
    tool_executable_path,
    venv_python_path,
    verify_application,
    write_runtime_registry,
)
from installation.context import load_installation_context
from installation.manifest import (
    build_manifest,
    manifest_path,
    read_manifest,
    write_manifest,
)


def run_setup(layout: dict[str, Path]) -> int:
    """Prepare every environment applicable to this installation profile."""
    installation_file = manifest_path(layout)
    context = load_installation_context(layout)
    installation_manifest = (
        read_manifest(layout)
        if installation_file.exists()
        else build_manifest(
            layout,
            installation_type=context.installation_type,
            channel=context.channel,
            commit_id=context.commit_id,
            version=context.version,
        )
    )
    development = context.is_developer
    if development and not layout["dev_root"].is_dir():
        raise RuntimeError("This developer installation is missing its dev/ workspace.")
    ensure_layout_directories(layout, development=development)

    experience.section("Preparing QuantVex")
    experience.progress("Checking system requirements...")

    base_python = discover_base_python(layout["python_root"])
    if base_python is None:
        raise RuntimeError(
            "Sorry, QuantVex couldn't find its bundled Python runtime. "
            "Please run 'quantvex doctor' to inspect the installation."
        )
    if not layout["uv"].is_file():
        raise RuntimeError(
            "A required setup tool is missing. Please run 'quantvex doctor' "
            "to identify the issue."
        )

    experience.success(f"Python {python_details(base_python)['version']} detected.")
    experience.success("Required tools are available.")

    experience.progress("Preparing the QuantVex environment...")
    ensure_environment(layout["uv"], base_python, layout["application_venv"])

    if development:
        ensure_environment(layout["uv"], base_python, layout["dev_venv"])
        dev_lock = layout["dev_root"] / "requirements-dev.lock"
        if not dev_lock.is_file():
            raise RuntimeError(
                "The development dependency lock is missing. "
                "Please restore dev/requirements-dev.lock and run setup again."
            )

        dev_python = venv_python_path(layout["dev_venv"])
        cache_dir = layout["dev_root"] / "tmp" / "uv-cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        command_env = os.environ.copy()
        command_env["UV_CACHE_DIR"] = str(cache_dir)
        result = run(
            [
                str(layout["uv"]),
                "pip",
                "sync",
                "--python",
                str(dev_python),
                str(dev_lock),
            ],
            check=False,
            env=command_env,
        )
        if result.returncode:
            raise RuntimeError(
                "Sorry, the development tools couldn't be prepared. "
                "Please check the setup output and try again."
            )

        git_metadata = layout["root"] / ".git"
        pre_commit = tool_executable_path(
            layout["dev_venv"]
            / ("Scripts" if platform_key()[0] == "windows" else "bin"),
            "pre-commit",
        )
        hook_config = layout["dev_root"] / ".pre-commit-config.yaml"
        if git_metadata.exists() and pre_commit.is_file() and hook_config.is_file():
            hook_cache = layout["dev_root"] / "tmp" / "pre-commit-cache"
            hook_cache.mkdir(parents=True, exist_ok=True)
            hook_env = os.environ.copy()
            hook_env["PRE_COMMIT_HOME"] = str(hook_cache)
            result = run(
                [
                    str(pre_commit),
                    "install",
                    "--config",
                    str(hook_config),
                    "--install-hooks",
                ],
                check=False,
                env=hook_env,
                cwd=layout["root"],
            )
            if result.returncode:
                raise RuntimeError(
                    "Development checks couldn't be prepared. "
                    "Please review the setup output and try again."
                )

    write_runtime_registry(layout, base_python, development=development)
    experience.success("QuantVex environment prepared.")
    if development:
        experience.success("Development capabilities are ready.")

    experience.progress("Verifying your setup...")
    if verify_application(layout, show_output=False) != 0:
        raise RuntimeError(
            "QuantVex setup needs attention. Please run 'quantvex doctor' "
            "to see which check needs attention."
        )

    installation_manifest = build_manifest(
        layout,
        installation_type=context.installation_type,
        channel=context.channel,
        commit_id=context.commit_id,
        version=context.version,
    )
    write_manifest(layout, installation_manifest)

    # Root launchers are disposable bootstrap files; this permanent setup
    # implementation remains under application/control_center/setup/.
    cleanup_first_run_launchers(layout)
    experience.success("All setup checks passed.")
    experience.section("You're all set!")
    experience.message("QuantVex is ready to use.")
    experience.message(
        "Whenever you're ready, run 'quantvex start' "
        "to interact with the QuantVex Mind."
    )
    return 0
