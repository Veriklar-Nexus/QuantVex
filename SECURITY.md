# Security Policy

## Project status

QuantVex is an early-stage development project. It is not yet a production-ready application, and its current tests do not constitute a security certification. Security-sensitive components and controls are still being developed and independently verified.

## Reporting a vulnerability

Please do not disclose suspected vulnerabilities, exploit instructions, credentials, or private user data in a public issue or discussion.

Use GitHub's private vulnerability reporting feature for this repository if it is enabled. If private reporting is unavailable, contact the repository owner privately through GitHub before sharing technical details. Include the affected component, the impact you observed, and a minimal reproduction where safe. Do not include real secrets or another person's data.

Please allow the maintainer reasonable time to investigate and coordinate a fix before public disclosure. This is a request for responsible coordination, not a promise of a specific response time or service level.

## Supported versions

There are currently no stable or supported release versions. The repository's development branch is provided for evaluation and ongoing development only.

## Current security boundaries

The project is being designed around the following requirements; these are design goals and must not be mistaken for completed controls:

- Keep credentials, tokens, private user data, local databases, runtime registration, backups, generated outputs, and internal planning documents out of source control.
- Keep all QuantVex-managed files inside the selected project or installation root.
- Separate release-controlled application files from persistent user-owned data.
- Verify release authenticity and integrity before installation or recovery.
- Preserve user settings, credentials, profiles, generated files, and outputs during updates, repair, and rollback.
- Run as a standard user without requiring Administrator privileges.
- Fail safely when security-critical storage or verification requirements cannot be met; do not silently fall back to plaintext secrets or unverified packages.

## Current limitations

The Knowledge Store has an initial encrypted-storage implementation, but production hardening remains incomplete. Outstanding work includes Windows credential-vault integration verification, filesystem ACL review, database path and reparse-point protection, migration and recovery design, key lifecycle management, and broader failure-handling tests. Do not store sensitive production data in this development build.

## Dependency and source review

Review dependency changes, bundled runtime components, and third-party code before adoption. Confirm license compatibility and attribution obligations before public release. Do not add secrets to source files, examples, test fixtures, logs, issue reports, or commit history.
