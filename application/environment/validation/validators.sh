#!/bin/sh
# Read-only validators for the managed QuantVex runtime and environment.

qv_test_uv_version() {
  uv_path=$1
  expected_version=$2
  [ -x "$uv_path" ] || return 1
  actual=$("$uv_path" --version 2>/dev/null) || return 1
  case "$actual" in "uv $expected_version"*) return 0 ;; *) return 1 ;; esac
}

qv_test_python_runtime() {
  python_path=$1
  expected_version=$2
  [ -x "$python_path" ] || return 1
  actual=$("$python_path" -B -c 'import platform; print(platform.python_version())' 2>/dev/null) || return 1
  [ "$actual" = "$expected_version" ]
}

qv_test_environment_state_identity() {
  state_file=$1
  project_id=$2
  project_root=$3
  platform_key=$4
  [ -f "$state_file" ] || return 1
  grep -Fq "\"project_id\": \"$project_id\"" "$state_file" &&
  grep -Fq "\"project_root\": \"$project_root\"" "$state_file" &&
  grep -Fq "\"platform\": \"$platform_key\"" "$state_file"
}

qv_test_virtual_environment() {
  venv_python=$1
  expected_version=$2
  managed_python_root=$3
  [ -x "$venv_python" ] || return 1
  probe=$("$venv_python" -B -c 'import sys,platform; print(platform.python_version()); print(sys.base_prefix)' 2>/dev/null) || return 1
  probe_version=$(printf '%s\n' "$probe" | sed -n '1p')
  probe_base=$(printf '%s\n' "$probe" | sed -n '2p')
  case "$probe_base" in "$managed_python_root"/*) ;; *) return 1 ;; esac
  [ "$probe_version" = "$expected_version" ]
}

# Return 0 when sync is needed, 1 when already synchronized, 2 on validation error.
qv_dependencies_need_sync() {
  uv_path=$1
  venv_python=$2
  lock_path=$3
  output=$("$uv_path" pip sync --dry-run --python "$venv_python" "$lock_path" 2>&1) || {
    printf '%s\n' "$output" >&2
    return 2
  }
  case "$output" in
    *"Would make no changes"*) return 1 ;;
    *) return 0 ;;
  esac
}
