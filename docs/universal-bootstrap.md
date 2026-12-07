# Universal QuantVex Bootstrap

## Problem

QuantVex needs one bootstrap entry point that lets contributors test and users later launch the project without relying on an arbitrary global Python installation or globally installed packages.

The bootstrap should:

- Run from a cloned repository or downloaded archive
- Work when the project directory or drive is moved
- Locate the bundled runtime under `application/environment/python/`
- Detect the supported operating system and CPU architecture
- Launch the QuantVex CLI through the bundled runtime
- Report missing runtimes or unsupported platforms clearly

## Current state

A Windows-focused implementation exists in `setup.cmd`. The root-level bootstrap is a hybrid CMD/POSIX script:

- Windows Command Prompt runs the CMD section
- Windows PowerShell can invoke the same file with an explicit path
- Linux and macOS can pass the file to `sh`

The current bundled runtime and application dependencies primarily target Windows. Linux and macOS support remains an implementation and testing challenge rather than a completed feature.

## Architecture choices to discuss

Please contribute evidence and experience around one of these approaches:

1. **One hybrid bootstrap** — retain `setup.cmd` with platform-specific sections
2. **Platform-specific wrappers** — add launch scripts for Windows, Linux, and macOS
3. **Python bootstrap** — use a separately distributed or bundled interpreter entry point
4. **Native launcher** — compile or generate a platform-specific launcher

For any approach, explain portability, build complexity, relocation behavior, signature and packaging concerns, and testability.

## First implementation spike

A useful first contribution would print and validate the following without changing or installing dependencies:

- Detected operating system
- Detected CPU architecture
- Resolved project directory
- Expected runtime directory
- Resolved runtime executable
- Resolved CLI entry point
- A clear success or failure result

The spike should not assume that the repository is located in a fixed path, such as a user home directory or a particular drive.

## Acceptance criteria

- Works in a fresh clone or downloaded archive
- Works after the project directory is relocated
- Does not require a globally installed Python interpreter
- Does not require globally installed packages
- Uses the bundled runtime from `application/environment/python/`
- Handles unsupported architecture or missing runtime files clearly
- Does not move project files or the `.git` directory
- Includes tests or documented manual test evidence

## Contribution suggestions

Small useful contributions include:

- Runtime layout documentation
- Windows path detection tests
- Linux runtime investigation
- macOS runtime investigation
- Architecture detection utilities
- Failure diagnostics
- Cross-platform CI design
- Test matrix documentation

## Collaboration

This document describes a technical area of the project; it is not an open call for unsolicited changes. If you have relevant experience and would like to explore contributing, contact us through the email address listed on the QuantVex GitHub profile. Any implementation task, access and scope must be agreed with the project team before work begins.
