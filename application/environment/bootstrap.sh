#!/bin/sh
# QuantVex environment bootstrap for Linux and macOS.
set -eu

command -v uname >/dev/null 2>&1 || { echo 'Required command is unavailable: uname' >&2; exit 2; }
HOST_KERNEL=$(uname -s 2>/dev/null || true)
case "$HOST_KERNEL" in
  Darwin) HOST_OS=macos ;;
  Linux) HOST_OS=linux ;;
  MINGW*|MSYS*|CYGWIN*)
    echo 'POSIX bootstrap supports Linux and macOS only. Use the native Windows launcher.' >&2
    exit 2
    ;;
  *) echo "Unsupported POSIX operating system: $HOST_KERNEL" >&2; exit 2 ;;
esac
HOST_MACHINE=$(uname -m 2>/dev/null || true)
case "$HOST_MACHINE" in
  x86_64|amd64|x64) HOST_ARCH=x86_64 ;;
  aarch64|arm64) HOST_ARCH=arm64 ;;
  *) echo "Unsupported POSIX architecture: $HOST_MACHINE" >&2; exit 2 ;;
esac

for tool in uname tr awk sed head cut mkdir curl tar find cp chmod mv rm date dirname sleep kill wc stat grep; do
  command -v "$tool" >/dev/null 2>&1 || { printf '%s\n' "Required command is unavailable: $tool" >&2; exit 2; }
done
SCRIPT_DIR=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
ROOT=$(CDPATH= cd -P "$SCRIPT_DIR/../.." && pwd)
LOG_DIR="$ROOT/data/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/setup-$(date +%Y%m%d-%H%M%S)-$$.log"
printf 'Timestamp: %s\nComponent: \\application\\environment\\bootstrap.sh\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$LOG_FILE"
exec 2>>"$LOG_FILE"
qv_bootstrap_exit() {
  status=$?
  trap - EXIT
  if [ -n "${STAGE:-}" ]; then rm -rf "$STAGE" "${PART:-}"; fi
  if [ "$status" -ne 0 ]; then
    printf '%s\n' "Sorry, there was an issue in \\application\\environment\\bootstrap.sh." "Detailed error information has been saved to the QuantVex setup log." >&1
  else
    rm -f "$LOG_FILE"
  fi
}
trap qv_bootstrap_exit EXIT
ENV_ROOT="$ROOT/application/environment"
MANIFEST="$ENV_ROOT/manifests/bootstrap_manifest.json"
[ -f "$MANIFEST" ] || { echo "Environment manifest is missing: $MANIFEST" >&2; exit 2; }
REGISTRATION="$ROOT/data/registration/registration.json"
[ -f "$REGISTRATION" ] || { echo 'Project registration is missing after the setup registration stage.' >&2; exit 2; }
PROJECT_ID=$(sed -n 's/.*"project_id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$REGISTRATION" | head -n 1)
PROJECT_LOCATION=$(sed -n 's/.*"project_location"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$REGISTRATION" | head -n 1)
case "$PROJECT_ID" in ????????-????-????-????-????????????) ;; *) echo 'Project registration UUID is invalid.' >&2; exit 2 ;; esac
[ "$PROJECT_LOCATION" = "$ROOT" ] || { echo 'Project registration does not match this QuantVex project location.' >&2; exit 2; }

# Select the pinned runtime from the system information produced by setup.
SYSTEM_INFO="$ROOT/data/registration/system_info.json"
[ -f "$SYSTEM_INFO" ] || { echo "System information is missing. Run QuantVex setup first: $SYSTEM_INFO" >&2; exit 2; }


# Read the simple string fields from the setup-generated JSON object.
system_info_field() {
  grep -m 1 "\"$1\"" "$SYSTEM_INFO" | awk -F '"' '{print $4}'
}

grep -Eq '"schema_version"[[:space:]]*:[[:space:]]*1([,[:space:]]|$)' "$SYSTEM_INFO" &&
grep -Eq '"status"[[:space:]]*:[[:space:]]*"success"' "$SYSTEM_INFO" &&
grep -Eq '"stage"[[:space:]]*:[[:space:]]*"system_detection"' "$SYSTEM_INFO" || {
  echo "System information is invalid or incomplete. Run QuantVex setup again." >&2
  exit 2
}

OS=$(system_info_field os)
ARCH=$(system_info_field architecture)
KEY=$(system_info_field platform)
[ "$OS" = "$HOST_OS" ] && [ "$ARCH" = "$HOST_ARCH" ] || {
  echo "Saved system information does not match the current POSIX host. Run QuantVex setup to refresh it." >&2
  exit 2
}
[ -n "$OS" ] && [ -n "$ARCH" ] && [ "$KEY" = "$OS-$ARCH" ] || {
  echo "System information contains an invalid platform definition." >&2
  exit 2
}
case "$KEY" in
  linux-x86_64|linux-arm64|macos-x86_64|macos-arm64) ;;
  *) echo "POSIX bootstrap cannot prepare the detected platform: $KEY" >&2; exit 2 ;;
esac

manifest_value() {
  awk -v key="\"$KEY\"" -v field="\"$1\"" '
    index($0,key) { inside=1 }
    inside && index($0,field) { line=$0; sub(/^.*:[[:space:]]*"/,"",line); sub(/".*$/,"",line); print line; exit }
    inside && /^[[:space:]]*}/ { inside=0 }
  ' "$MANIFEST"
}
UV_URL=$(manifest_value url)
UV_SHA=$(manifest_value sha256)
UV_ARCHIVE=$(manifest_value archive)
UV_EXE=$(manifest_value executable)
UV_VERSION=$(sed -n 's/.*"uv_version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$MANIFEST" | head -n 1)
PY_VERSION=$(sed -n 's/.*"python_version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$MANIFEST" | head -n 1)
LOCK_REL=$(sed -n 's/.*"dependency_lock"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$MANIFEST" | head -n 1)
[ -n "$UV_URL" ] && [ -n "$UV_SHA" ] && [ -n "$UV_ARCHIVE" ] && [ -n "$UV_EXE" ] || { echo "No pinned uv build for $KEY." >&2; exit 2; }

TOOLS="$ENV_ROOT/tools/uv"
PYTHON_ROOT="$ENV_ROOT/python"
CACHE="$ENV_ROOT/packages/cache"
PYTHON_CACHE="$ENV_ROOT/packages/python-cache"
DOWNLOADS="$ENV_ROOT/packages/downloads"
TEMP="$ENV_ROOT/temp"
VENV="$ENV_ROOT/.venv"
STATE="$ENV_ROOT/state"
XDG="$ENV_ROOT/xdg"
mkdir -p "$TOOLS" "$PYTHON_ROOT" "$CACHE" "$PYTHON_CACHE" "$DOWNLOADS" "$TEMP" "$STATE" "$XDG/config" "$XDG/data"

export UV_CACHE_DIR="$CACHE" UV_PYTHON_CACHE_DIR="$PYTHON_CACHE"
export UV_PYTHON_INSTALL_DIR="$PYTHON_ROOT" UV_PYTHON_BIN_DIR="$TOOLS/python-bin"
export UV_PYTHON_INSTALL_BIN=0 UV_PYTHON_INSTALL_REGISTRY=0 UV_PYTHON_NO_REGISTRY=1
export UV_PYTHON_PREFERENCE=only-managed UV_NO_CONFIG=1 UV_NO_SYSTEM_CONFIG=1 UV_NO_PROGRESS=1
export XDG_CACHE_HOME="$CACHE" XDG_CONFIG_HOME="$XDG/config" XDG_DATA_HOME="$XDG/data"
export TMPDIR="$TEMP" TMP="$TEMP" TEMP="$TEMP"

qv_run_with_spinner() {
  running_label=$1
  success_label=$2
  shift 2
  log="$TEMP/qv-progress-$$.log"
  "$@" >"$log" 2>&1 &
  command_pid=$!
  frames='|/-\\'
  frame=0
  while kill -0 "$command_pid" 2>/dev/null; do
    glyph=$(printf '%s' "$frames" | cut -c $((frame % 4 + 1)))
    printf '\033[2K\r│  %s %s' "$glyph" "$running_label"
    frame=$((frame + 1))
    sleep 0.12
  done
  if wait "$command_pid"; then
    printf '\033[2K\r✓ %s\n' "$success_label"
    rm -f "$log"
    return 0
  else
    command_status=$?
    printf '\033[2K\r✗ %s\n' "$running_label"
    cat "$log" >&2
    rm -f "$log"
    return "$command_status"
  fi
}

UV_PATH="$TOOLS/$UV_EXE"
if [ ! -x "$UV_PATH" ] || [ "$("$UV_PATH" --version 2>/dev/null || true)" != "uv $UV_VERSION" ]; then
  ARCHIVE="$DOWNLOADS/uv-$UV_VERSION-$KEY.$UV_ARCHIVE"
  PART="$ARCHIVE.partial"
  STAGE="$TEMP/uv-stage-$$"
  if command -v sha256sum >/dev/null 2>&1; then HASH_TOOL=sha256sum
  elif command -v shasum >/dev/null 2>&1; then HASH_TOOL=shasum
  else echo "A SHA-256 utility (sha256sum or shasum) is required." >&2; exit 2; fi
  hash_file() { if [ "$HASH_TOOL" = sha256sum ]; then sha256sum "$1" | awk '{print $1}'; else shasum -a 256 "$1" | awk '{print $1}'; fi; }
  if [ -f "$ARCHIVE" ]; then
    CACHED_HASH=$(hash_file "$ARCHIVE")
    if [ "$(printf '%s' "$CACHED_HASH" | tr '[:upper:]' '[:lower:]')" != "$(printf '%s' "$UV_SHA" | tr '[:upper:]' '[:lower:]')" ]; then mv "$ARCHIVE" "$ARCHIVE.invalid-$(date +%Y%m%d%H%M%S)"; fi
  fi
  if [ ! -f "$ARCHIVE" ]; then
    curl --fail --location --silent --show-error "$UV_URL" -o "$PART"
    ACTUAL=$(hash_file "$PART")
    [ "$(printf '%s' "$ACTUAL" | tr '[:upper:]' '[:lower:]')" = "$(printf '%s' "$UV_SHA" | tr '[:upper:]' '[:lower:]')" ] || { echo "uv SHA-256 verification failed." >&2; exit 2; }
    mv "$PART" "$ARCHIVE"
  fi
  mkdir -p "$STAGE"
  tar -xzf "$ARCHIVE" -C "$STAGE"
  CANDIDATE=$(find "$STAGE" -type f -name "$UV_EXE" -print -quit)
  [ -n "$CANDIDATE" ] || { echo "Verified archive did not contain $UV_EXE." >&2; exit 2; }
  cp "$CANDIDATE" "$UV_PATH.new"
  chmod 755 "$UV_PATH.new"
  case "$("$UV_PATH.new" --version 2>/dev/null || true)" in "uv $UV_VERSION"*) ;; *) echo "Staged uv version validation failed." >&2; exit 2 ;; esac
  if [ -e "$UV_PATH" ]; then mv "$UV_PATH" "$UV_PATH.invalid-$(date +%Y%m%d%H%M%S)"; fi
  mv "$UV_PATH.new" "$UV_PATH"
  rm -rf "$STAGE"
fi

qv_run_with_spinner "Installing Python $PY_VERSION..." "Python $PY_VERSION installed" "$UV_PATH" python install "$PY_VERSION"
PY_EXE=$("$UV_PATH" python find "$PY_VERSION")
[ -x "$PY_EXE" ] || { echo "Managed Python was not found: $PY_EXE" >&2; exit 2; }
ACTUAL_PY=$("$PY_EXE" -c 'import platform; print(platform.python_version())')
[ "$ACTUAL_PY" = "$PY_VERSION" ] || { echo "Python version mismatch: $ACTUAL_PY" >&2; exit 2; }

LOCK="$ENV_ROOT/$LOCK_REL"
[ -f "$LOCK" ] || { echo "Dependency lockfile is missing: $LOCK" >&2; exit 2; }
VENV_PY="$VENV/bin/python"
VENV_VALID=0
STATE_FILE="$STATE/environment.json"
STATE_MATCH=0
if [ -f "$STATE_FILE" ] && grep -Fq "\"project_id\": \"$PROJECT_ID\"" "$STATE_FILE" && grep -Fq "\"project_root\": \"$ROOT\"" "$STATE_FILE" && grep -Fq "\"platform\": \"$KEY\"" "$STATE_FILE"; then STATE_MATCH=1; fi
if [ "$STATE_MATCH" -eq 1 ] && [ -x "$VENV_PY" ]; then
  PROBE=$("$VENV_PY" -c 'import sys,platform; print(platform.python_version()); print(sys.base_prefix)' 2>/dev/null || true)
  PROBE_VERSION=$(printf '%s\n' "$PROBE" | sed -n '1p')
  PROBE_BASE=$(printf '%s\n' "$PROBE" | sed -n '2p')
  case "$PROBE_BASE" in "$PYTHON_ROOT"/*) if [ "$PROBE_VERSION" = "$PY_VERSION" ]; then VENV_VALID=1; fi ;; esac
fi
if [ "${QV_FORCE_REBUILD_VENV:-0}" = 1 ]; then VENV_VALID=0; fi
if [ "$VENV_VALID" -ne 1 ]; then
  case "$VENV" in "$ENV_ROOT"/.venv) ;; *) echo "Refusing to remove path outside project venv: $VENV" >&2; exit 2 ;; esac
  if [ -e "$VENV" ]; then rm -rf "$VENV"; fi
  qv_run_with_spinner "Creating virtual environment..." "Virtual environment created" "$UV_PATH" venv --python "$PY_EXE" "$VENV"
fi
[ -x "$VENV_PY" ] || { echo "Virtual environment validation failed." >&2; exit 2; }
qv_run_with_spinner "Installing dependencies..." "Dependencies installed" "$UV_PATH" pip sync --python "$VENV_PY" "$LOCK"

LOCK_SIZE=$(wc -c < "$LOCK" | tr -d ' ')
LOCK_MTIME=$(stat -c %Y "$LOCK" 2>/dev/null || stat -f %m "$LOCK")
PRODUCT_VERSION=$(sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$ROOT/application/control_center/app/version.json" | head -n 1)
printf '{\n  "schema_version": 2,\n  "project_id": "%s",\n  "product_version": "%s",\n  "lockfile_size": %s,\n  "lockfile_mtime": %s,\n  "project_root": "%s",\n  "platform": "%s",\n  "python_version": "%s",\n  "uv_version": "%s",\n  "venv": "application/environment/.venv",\n  "lockfile": "application/environment/%s",\n  "verified_at_utc": "%s"\n}\n' "$PROJECT_ID" "$PRODUCT_VERSION" "$LOCK_SIZE" "$LOCK_MTIME" "$ROOT" "$KEY" "$PY_VERSION" "$UV_VERSION" "$LOCK_REL" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$STATE/environment.json.tmp"
mv "$STATE/environment.json.tmp" "$STATE/environment.json"
