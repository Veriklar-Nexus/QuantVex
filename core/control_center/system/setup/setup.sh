#!/bin/sh
# QuantVex Setup Orchestrator — POSIX native entry point.
# Reuse saved system information only when valid for the current host.
set -eu
IDENTITY_ONLY=0
if [ "${1:-}" = "--identity-only" ]; then IDENTITY_ONLY=1; shift; fi

SCRIPT_DIR="$(CDPATH= cd -P "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(CDPATH= cd -P "$SCRIPT_DIR/../../../.." && pwd)"
LOG_DIR="$PROJECT_ROOT/data/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/setup-$(date +%Y%m%d-%H%M%S)-$$.log"
printf 'Timestamp: %s\nComponent: core/control_center/system/setup/setup.sh\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$LOG_FILE"
exec 2>>"$LOG_FILE"
qv_setup_exit() {
  status=$?
  trap - EXIT
  if [ "$status" -ne 0 ]; then
    printf '%s\n' "Sorry, there was an issue in core/control_center/system/setup/setup.sh." "Detailed error information has been saved to the QuantVex setup log." >&1
  else
    rm -f "$LOG_FILE"
  fi
}
trap qv_setup_exit EXIT
REGISTRATION_DIR="$PROJECT_ROOT/data/registration"
SYSTEM_INFO_PATH="$REGISTRATION_DIR/system_info.json"

# Identify the host family for cache validation in the required order.
get_current_os() {
  kernel=$(uname -s 2>/dev/null || true)
  case "$kernel" in
    Darwin) printf macos ;;
    Linux) printf linux ;;
    MINGW*|MSYS*|CYGWIN*)
      printf '%s\n' 'POSIX setup supports Linux and macOS only. Windows compatibility shells are not supported; use the native Windows launcher.' >&2
      return 1
      ;;
    *) return 1 ;;
  esac
}

VALIDATORS="$SCRIPT_DIR/../validation/validators.sh"
[ -f "$VALIDATORS" ] || { echo '[ERROR] QuantVex system validation module is missing.' >&2; exit 2; }
. "$VALIDATORS"

get_current_architecture() {
  machine=$(uname -m 2>/dev/null || true)
  case "$machine" in
    x86_64|amd64|x64) printf x86_64 ;;
    aarch64|arm64) printf arm64 ;;
    *) return 1 ;;
  esac
}

get_current_os_version() {
  expected_os=$1
  case "$expected_os" in
    macos)
      if command -v sw_vers >/dev/null 2>&1; then
        sw_vers -productVersion 2>/dev/null || uname -r
      else
        uname -r
      fi
      ;;
    linux) uname -r ;;
    *) printf unknown ;;
  esac
}

get_current_execution_environment() {
  expected_os=$1
  case "$expected_os" in
    linux)
      if [ -n "${WSL_INTEROP:-}" ] || grep -qiE 'microsoft|wsl' /proc/version 2>/dev/null; then
        printf wsl
      else
        printf native
      fi
      ;;
    *) printf native ;;
  esac
}

current_os=$(get_current_os 2>&1) || {
  case "$current_os" in
    POSIX\ setup*) printf '%s\n' "$current_os" ;;
    *) printf '%s\n' 'Unable to identify a supported operating system.' ;;
  esac
  exit 2
}
current_architecture=$(get_current_architecture) || {
  printf '%s\n' 'Unable to identify a supported system architecture.' >&2
  exit 2
}
current_os_version=$(get_current_os_version "$current_os")
current_execution_environment=$(get_current_execution_environment "$current_os")

system_info_changed=0
if qv_validate_system_info "$SYSTEM_INFO_PATH" "$current_os" "$current_architecture" "$current_os_version" "$current_execution_environment"; then
  os=$current_os
  architecture=$current_architecture
  os_version=$current_os_version
  execution_environment=$current_execution_environment
  platform="$os-$architecture"
else
  system_info_changed=1

  MODULE="$SCRIPT_DIR/system_detection/system_detection.sh"
  [ -f "$MODULE" ] || {
    echo 'QuantVex system detection module is missing.' >&2
    exit 2
  }

  . "$MODULE"
  result=$(qv_detect_system "setup")
  case "$result" in
    *'"status":"success"'*) ;;
    *)
      echo '[ERROR] System identification failed.'
      printf '%s\n' "$result"
      exit 2
      ;;
  esac

  extract_result_field() {
    field=$1
    printf '%s\n' "$result" | sed -n "s/.*\"$field\"[[:space:]]*:[[:space:]]*\"\\([^\"]*\\)\".*/\\1/p"
  }

  os=$(extract_result_field os)
  architecture=$(extract_result_field architecture)
  os_version=$(extract_result_field os_version)
  execution_environment=$(extract_result_field execution_environment)
  platform=$(extract_result_field platform)

  [ "$os" = "$current_os" ] && [ -n "$architecture" ] && [ -n "$os_version" ] &&
  [ -n "$execution_environment" ] && [ -n "$platform" ] || {
    echo '[ERROR] System detection returned an incomplete or inconsistent result.' >&2
    exit 2
  }

  mkdir -p "$REGISTRATION_DIR"
  TEMP_PATH="$SYSTEM_INFO_PATH.tmp"
  if ! printf '%s\n' "$result" > "$TEMP_PATH"; then
    echo '[ERROR] Could not write system information.' >&2
    rm -f "$TEMP_PATH"
    exit 3
  fi
  if ! mv -f "$TEMP_PATH" "$SYSTEM_INFO_PATH"; then
    echo '[ERROR] Could not save system information.' >&2
    rm -f "$TEMP_PATH"
    exit 3
  fi
fi

PROJECT_REGISTRATION_MODULE="$SCRIPT_DIR/project_detection/project_registration.sh"
[ -f "$PROJECT_REGISTRATION_MODULE" ] || {
  echo '[ERROR] QuantVex project registration module is missing.' >&2
  exit 3
}
. "$PROJECT_REGISTRATION_MODULE"

PROJECT_REGISTRATION_RESULT=$(qv_register_project "$PROJECT_ROOT" "$REGISTRATION_DIR/registration.json") || {
  printf '%s\n' '[ERROR] Project registration failed.' >&2
  printf '%s\n' "$PROJECT_REGISTRATION_RESULT" >&2
  exit 3
}
case "$PROJECT_REGISTRATION_RESULT" in
  *'"status":"success"'*) ;;
  *)
    printf '%s\n' '[ERROR] Project registration returned an invalid result.' >&2
    exit 3
    ;;
esac
if ! qv_validate_project_registration "$REGISTRATION_DIR/registration.json" "$PROJECT_ROOT"; then
  printf '%s\n' '[ERROR] Project registration failed its read-only validation.' >&2
  exit 3
fi

project_registration_action=$(qv_json_string_field "$PROJECT_REGISTRATION_RESULT" action)
project_registration_changed=0
[ "$project_registration_action" = reused ] || project_registration_changed=1
if [ "$IDENTITY_ONLY" -eq 1 ]; then exit 0; fi

if [ "$system_info_changed" -eq 1 ] || [ "$project_registration_changed" -eq 1 ]; then
  printf "Let's get QuantVex ready...\n"
  [ "$system_info_changed" -eq 0 ] || printf '%s\n' '✓ System identified'
  [ "$project_registration_changed" -eq 0 ] || printf '%s\n' '✓ Project registered'
fi
exit 0