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
THEME_FILE="$ROOT/core/control_center/cli/terminal_theme.json"
SECONDARY_RGB=$(awk '/"secondary"[[:space:]]*:/ { found=1 } found && /"rgb"[[:space:]]*:/ { line=$0; sub(/^.*\[/,"",line); sub(/\].*$/,"",line); gsub(/[[:space:]]/,"",line); gsub(/,/,";",line); print line; exit }' "$THEME_FILE" 2>/dev/null || true)
[ -n "$SECONDARY_RGB" ] || SECONDARY_RGB="28;124;79"
. "$ROOT/core/launcher/posix/encoding.sh"
LOG_DIR="$ROOT/data/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/setup-$(date +%Y%m%d-%H%M%S)-$$.log"
printf 'Timestamp: %s\nComponent: \\essentials\\runtime\\bootstrap.sh\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$LOG_FILE"
exec 2>>"$LOG_FILE"
qv_bootstrap_exit() {
  status=$?
  trap - EXIT
  if [ -n "${STAGE:-}" ]; then rm -rf "$STAGE" "${PART:-}"; fi
  if [ "$status" -ne 0 ]; then
    printf '%s\n' "Sorry, there was an issue in \\essentials\\runtime\\bootstrap.sh." "Detailed error information has been saved to the QuantVex setup log." >&1
  else
    rm -f "$LOG_FILE"
  fi
}
trap qv_bootstrap_exit EXIT
ENV_ROOT="$ROOT/essentials/runtime"
VALIDATION_ROOT="$ENV_ROOT/validation"
SYSTEM_VALIDATORS="$ROOT/core/control_center/system/validation/validators.sh"
for validator in \
  "$VALIDATION_ROOT/tools/executable_version.sh" \
  "$VALIDATION_ROOT/python/python_runtime.sh" \
  "$VALIDATION_ROOT/python/virtual_environment.sh" \
  "$VALIDATION_ROOT/environment/environment_state.sh" \
  "$VALIDATION_ROOT/environment/dependency_sync.sh"; do
  [ -f "$validator" ] || { echo "[ERROR] Required runtime validator is missing: $validator" >&2; exit 2; }
  . "$validator"
done
[ -f "$SYSTEM_VALIDATORS" ] || { echo '[ERROR] QuantVex system validation module is missing.' >&2; exit 2; }
. "$SYSTEM_VALIDATORS"
MANIFEST="$ENV_ROOT/manifests/bootstrap_manifest.json"
[ -f "$MANIFEST" ] || { echo "Environment manifest is missing: $MANIFEST" >&2; exit 2; }
REGISTRATION="$ROOT/data/registration/registration.json"
[ -f "$REGISTRATION" ] || { echo 'Project registration is missing after the setup registration stage.' >&2; exit 2; }
PROJECT_ID=$(sed -n 's/.*"project_id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$REGISTRATION" | head -n 1)
PROJECT_LOCATION=$(sed -n 's/.*"project_location"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$REGISTRATION" | head -n 1)
if ! qv_validate_project_registration "$REGISTRATION" "$ROOT"; then
  echo 'Project registration is invalid or belongs to a different project location.' >&2
  exit 2
fi

# Select the pinned runtime from the system information produced by setup.
SYSTEM_INFO="$ROOT/data/registration/system_info.json"
[ -f "$SYSTEM_INFO" ] || { echo "System information is missing. Run QuantVex setup first: $SYSTEM_INFO" >&2; exit 2; }


# Validate the setup-generated host record through the shared read-only validator.
case "$HOST_OS" in
  macos) HOST_OS_VERSION=$(sw_vers -productVersion 2>/dev/null || uname -r) ;;
  linux) HOST_OS_VERSION=$(uname -r) ;;
esac
HOST_EXECUTION_ENVIRONMENT=native
if [ "$HOST_OS" = linux ] && { [ -n "$(printenv WSL_INTEROP 2>/dev/null || true)" ] || grep -qiE 'microsoft|wsl' /proc/version 2>/dev/null; }; then
  HOST_EXECUTION_ENVIRONMENT=wsl
fi
if ! qv_validate_system_info "$SYSTEM_INFO" "$HOST_OS" "$HOST_ARCH" "$HOST_OS_VERSION" "$HOST_EXECUTION_ENVIRONMENT"; then
  echo "Saved system information does not match the current POSIX host. Run QuantVex setup to refresh it." >&2
  exit 2
fi
OS=$(qv_validation_extract_field os "$SYSTEM_INFO")
ARCH=$(qv_validation_extract_field architecture "$SYSTEM_INFO")
KEY=$(qv_validation_extract_field platform "$SYSTEM_INFO")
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
VENV="$ENV_ROOT/environment/.venv"
STATE="$ENV_ROOT/state"
XDG="$ENV_ROOT/xdg"
mkdir -p "$TOOLS" "$PYTHON_ROOT" "$CACHE" "$PYTHON_CACHE" "$DOWNLOADS" "$TEMP" "$STATE" "$XDG/config" "$XDG/data"

# Keep Python child-process output UTF-8 in POSIX terminals.
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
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
    printf '\033[38;2;%sm\033[2K\r│  %s %s' "$SECONDARY_RGB" "$glyph" "$running_label"
    frame=$((frame + 1))
    sleep 0.12
  done
  if wait "$command_pid"; then
    if [ "${QV_BOOTSTRAP_BASE_ONLY:-0}" != 1 ]; then printf '\033[38;2;%sm\033[2K\r  ✓ %s\n\033[0m' "$SECONDARY_RGB" "$success_label"; fi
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
if [ "${QV_BOOTSTRAP_BASE_ONLY:-0}" != 1 ]; then printf '%s\n' 'Checking runtime tools...'; fi
if ! qv_test_uv_version "$UV_PATH" "$UV_VERSION"; then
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
    qv_run_with_spinner "Downloading runtime tools..." "Runtime tools downloaded" \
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
if [ "${QV_BOOTSTRAP_BASE_ONLY:-0}" != 1 ]; then printf '%s\n' '    ✓ Runtime tools are ready'; fi

PY_EXE=""
printf '\033[38;2;%smChecking Python %s...\033[0m\n' "$SECONDARY_RGB" "$PY_VERSION"
CANDIDATE_PY=$("$UV_PATH" python find "$PY_VERSION" 2>/dev/null || true)
if [ -n "$CANDIDATE_PY" ] && qv_test_python_runtime "$CANDIDATE_PY" "$PY_VERSION"; then
  PY_EXE=$CANDIDATE_PY
  printf '\033[38;2;%sm  ✓ Python %s is ready\033[0m\n' "$SECONDARY_RGB" "$PY_VERSION"
else
  qv_run_with_spinner "Installing Python $PY_VERSION..." "Python $PY_VERSION is ready" "$UV_PATH" python install "$PY_VERSION"
  PY_EXE=$("$UV_PATH" python find "$PY_VERSION")
  qv_test_python_runtime "$PY_EXE" "$PY_VERSION" || { echo "Managed Python runtime validation failed for version $PY_VERSION." >&2; exit 2; }
  if [ "${QV_BOOTSTRAP_BASE_ONLY:-0}" = 1 ]; then printf '\033[38;2;%sm  ✓ Python %s is ready\033[0m\n' "$SECONDARY_RGB" "$PY_VERSION"; fi
fi

# Launcher recovery mode provisions only the pinned base interpreter. The
# Python control CLI then owns venv creation, dependency sync, and state.
if [ "${QV_BOOTSTRAP_BASE_ONLY:-0}" = 1 ]; then
  [ -x "$PY_EXE" ] || { echo "Managed Python is not executable: $PY_EXE" >&2; exit 2; }
  "$PY_EXE" -I -S -c 'import platform,sys; assert platform.python_version() == sys.argv[1]' "$PY_VERSION" || {
    echo "Managed base Python failed its pinned-version startup probe." >&2
    exit 2
  }
  exit 0
fi

LOCK="$ENV_ROOT/$LOCK_REL"
[ -f "$LOCK" ] || { echo "Dependency lockfile is missing: $LOCK" >&2; exit 2; }
VENV_PY="$VENV/bin/python"
STATE_FILE="$STATE/environment.json"
if qv_test_environment_state_identity "$STATE_FILE" "$PROJECT_ID" "$ROOT" "$KEY" &&
   qv_test_virtual_environment "$VENV_PY" "$PY_VERSION" "$PYTHON_ROOT"; then
  VENV_VALID=1
else
  VENV_VALID=0
fi
QV_FORCE_REBUILD=$(printenv QV_FORCE_REBUILD_VENV 2>/dev/null || printf 0)
if [ "$QV_FORCE_REBUILD" = 1 ]; then VENV_VALID=0; fi
if [ "$VENV_VALID" -ne 1 ]; then
  case "$VENV" in "$ENV_ROOT"/environment/.venv) ;; *) echo "Refusing to remove path outside project venv: $VENV" >&2; exit 2 ;; esac
  if [ -e "$VENV" ]; then rm -rf "$VENV"; fi
  qv_run_with_spinner "Creating virtual environment..." "Virtual environment created" "$UV_PATH" venv --python "$PY_EXE" "$VENV"
else
  printf '%s\n' '✓ Virtual environment already ready'
fi
qv_test_virtual_environment "$VENV_PY" "$PY_VERSION" "$PYTHON_ROOT" || { echo "Virtual environment validation failed." >&2; exit 2; }
if qv_dependencies_need_sync "$UV_PATH" "$VENV_PY" "$LOCK"; then
  qv_run_with_spinner "Installing dependencies..." "Dependencies installed" "$UV_PATH" pip sync --python "$VENV_PY" "$LOCK"
else
  sync_status=$?
  [ "$sync_status" -eq 1 ] || { echo "Dependency validation failed." >&2; exit 2; }
  printf '%s\n' '✓ Dependencies already synchronized'
fi

LOCK_SIZE=$(wc -c < "$LOCK" | tr -d ' ')
LOCK_MTIME=$(stat -c %Y "$LOCK" 2>/dev/null || stat -f %m "$LOCK")
PRODUCT_VERSION=$(sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$ROOT/core/control_center/app/version.json" | head -n 1)
printf '{\n  "schema_version": 2,\n  "project_id": "%s",\n  "product_version": "%s",\n  "lockfile_size": %s,\n  "lockfile_mtime": %s,\n  "project_root": "%s",\n  "platform": "%s",\n  "python_version": "%s",\n  "uv_version": "%s",\n  "venv": "essentials/runtime/environment/.venv",\n  "lockfile": "essentials/runtime/%s",\n  "verified_at_utc": "%s"\n}\n' "$PROJECT_ID" "$PRODUCT_VERSION" "$LOCK_SIZE" "$LOCK_MTIME" "$ROOT" "$KEY" "$PY_VERSION" "$UV_VERSION" "$LOCK_REL" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$STATE/environment.json.tmp"
mv "$STATE/environment.json.tmp" "$STATE/environment.json"
qv_test_environment_state "$STATE/environment.json" "$PROJECT_ID" "$ROOT" "$KEY" "$PRODUCT_VERSION" "$PY_VERSION" "$UV_VERSION" "$LOCK" "essentials/runtime/environment/.venv" "essentials/runtime/$LOCK_REL" "$PY_EXE" || {
  echo "The completed environment verification record did not pass validation." >&2
  exit 2
}
