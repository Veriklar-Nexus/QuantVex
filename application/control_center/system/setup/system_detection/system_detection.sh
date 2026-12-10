#!/bin/sh
# QuantVex POSIX system detection module.
# Common result contract: schema_version, status, stage, data, errors.

qv_json_escape() {
  printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g; s/	/\\t/g'
}

qv_result() {
  result_status=$1; result_stage=$2; result_key=$3; result_value=$4; result_error=$5
  escaped_stage=$(qv_json_escape "$result_stage")
  escaped_key=$(qv_json_escape "$result_key")
  escaped_value=$(qv_json_escape "$result_value")
  escaped_error=$(qv_json_escape "$result_error")
  if [ "$result_status" = "success" ]; then
    printf '{"schema_version":1,"status":"success","stage":"%s","data":{"%s":"%s"},"errors":[]}\n' "$escaped_stage" "$escaped_key" "$escaped_value"
  else
    printf '{"schema_version":1,"status":"error","stage":"%s","data":{},"errors":["%s"]}\n' "$escaped_stage" "$escaped_error"
  fi
}

qv_extract_named_value() {
  printf '%s\n' "$1" | sed -n "s/.*\"$2\":\"\\([^\"]*\\)\".*/\\1/p"
}

qv_detect_operating_system() {
  context=$1
  kernel=$(uname -s 2>/dev/null || true)
  # Ordered checks: macOS, Linux, Windows. Stop at first successful match.
  case "$kernel" in
    Darwin) qv_result success system_detection.operating_system os macos "" ;;
    Linux) qv_result success system_detection.operating_system os linux "" ;;
    MINGW*|MSYS*|CYGWIN*) qv_result success system_detection.operating_system os windows "" ;;
    *) qv_result error system_detection.operating_system "" "" "Unsupported operating system: $kernel" ;;
  esac
}

qv_detect_architecture() {
  context=$1
  machine=$(uname -m 2>/dev/null || true)
  case "$machine" in
    x86_64|amd64|x64) qv_result success system_detection.architecture architecture x86_64 "" ;;
    aarch64|arm64) qv_result success system_detection.architecture architecture arm64 "" ;;
    *) qv_result error system_detection.architecture "" "" "Unsupported architecture: $machine" ;;
  esac
}

qv_detect_os_version() {
  os=$1
  case "$os" in
    macos)
      if command -v sw_vers >/dev/null 2>&1; then version=$(sw_vers -productVersion 2>/dev/null || uname -r); else version=$(uname -r 2>/dev/null || printf unknown); fi
      ;;
    windows) version=unknown ;;
    *) version=$(uname -r 2>/dev/null || printf unknown) ;;
  esac
  qv_result success system_detection.os_version os_version "$version" ""
}

qv_detect_execution_environment() {
  os=$1
  environment=native
  if [ "$os" = linux ]; then
    if [ -n "${WSL_INTEROP:-}" ] || grep -qiE 'microsoft|wsl' /proc/version 2>/dev/null; then environment=wsl; fi
  elif [ "$os" = windows ]; then
    environment=compatibility
  fi
  qv_result success system_detection.execution_environment execution_environment "$environment" ""
}

qv_detect_system() {
  context=$1
  os_result=$(qv_detect_operating_system "$context")
  case "$os_result" in *'"status":"success"'*) ;; *) printf '%s\n' "$os_result"; return 2 ;; esac
  os=$(qv_extract_named_value "$os_result" os)

  architecture_result=$(qv_detect_architecture "$context")
  case "$architecture_result" in *'"status":"success"'*) ;; *) printf '%s\n' "$architecture_result"; return 2 ;; esac
  architecture=$(qv_extract_named_value "$architecture_result" architecture)

  version_result=$(qv_detect_os_version "$os")
  case "$version_result" in *'"status":"success"'*) ;; *) printf '%s\n' "$version_result"; return 2 ;; esac
  os_version=$(qv_extract_named_value "$version_result" os_version)

  execution_result=$(qv_detect_execution_environment "$os")
  case "$execution_result" in *'"status":"success"'*) ;; *) printf '%s\n' "$execution_result"; return 2 ;; esac
  execution_environment=$(qv_extract_named_value "$execution_result" execution_environment)

  platform="$os-$architecture"
  case "$platform" in
    macos-x86_64|macos-arm64|linux-x86_64|linux-arm64|windows-x86_64|windows-arm64) ;;
    *) qv_result error system_detection "" "" "Unsupported platform: $platform"; return 2 ;;
  esac

  printf '{"schema_version":1,"status":"success","stage":"system_detection","data":{"os":"%s","architecture":"%s","os_version":"%s","execution_environment":"%s","platform":"%s"},"errors":[]}\n' \
    "$(qv_json_escape "$os")" "$(qv_json_escape "$architecture")" "$(qv_json_escape "$os_version")" \
    "$(qv_json_escape "$execution_environment")" "$(qv_json_escape "$platform")"
}
