# QuantVex Development Versioning

This subsystem is developer-only. It does not participate in normal application startup and never changes \`core/control_center/app/version.json\`.

## Responsibilities

- Import all commits currently available in the local Git repository.
- Record each future successful local commit through the \`post-commit\` hook.
- Record every push attempt and the commits included through the \`pre-push\` hook.
- Confirm push attempts only after the corresponding remote-tracking ref contains the pushed commit.
- Generate a local development build identifier such as \`0.0.1-alpha.1+dev.43\`.
- Preserve the complete local history; no automatic pruning.

The local \`version_history.json\` is intentionally Git-ignored. It is machine-local state, not product source or a shared release artifact. A fresh clone initializes its own history from the Git objects available in that clone.

## Initialize

From the QuantVex project root, after the project-local Python environment is ready:

\`\`\`powershell
.\essentials\runtime\environment\.venv\Scripts\python.exe -B .\dev\versioning\versioning.py initialize
.\essentials\runtime\environment\.venv\Scripts\python.exe -B .\dev\versioning\versioning.py install-hooks
\`\`\`

Initialization imports all locally available commits and records current remote-tracking refs as a baseline. It does not invent historical push events because Git refs do not retain reliable push-event boundaries.

## Commands

\`\`\`powershell
# Show current local development version/history status
.\essentials\runtime\environment\.venv\Scripts\python.exe -B .\dev\versioning\versioning.py status

# Reconcile pending pushes using already available remote-tracking refs
.\essentials\runtime\environment\.venv\Scripts\python.exe -B .\dev\versioning\versioning.py sync

# Fetch remotes, then reconcile pending pushes
.\essentials\runtime\environment\.venv\Scripts\python.exe -B .\dev\versioning\versioning.py sync --fetch

# Reinstall the QuantVex hooks if needed
.\essentials\runtime\environment\.venv\Scripts\python.exe -B .\dev\versioning\versioning.py install-hooks
\`\`\`

## Push confirmation

Git has a \`pre-push\` hook but no native successful \`post-push\` hook. Therefore each push is first recorded as \`pending_confirmation\`. A later \`sync --fetch\` can confirm it when the remote-tracking branch contains the pushed commit. Failed or rejected pushes remain pending until the remote state proves otherwise.

The hooks never block a commit or push if version-history recording fails. The versioning tool can recover missed commits during \`sync\`, but a push attempt that bypasses the hook cannot be reconstructed reliably.

## Version boundaries

- \`core/control_center/app/version.json\` is the product version shipped to users.
- \`development_version\` in local history is a developer-only build identifier.
- Commits and pushes do not create official releases or Git tags.
- Official versions remain tied to the project's release process.
