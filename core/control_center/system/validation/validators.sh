#!/bin/sh
# Read-only POSIX validators shared by Setup, Doctor, and other CLI callers.

qv_validation_extract_field() {
  field=$1
  file=$2
  sed -n "s/.*\"$field\"[[:space:]]*:[[:space:]]*\"\\([^\"]*\\)\".*/\\1/p" "$file" | sed -n '1p'
}

qv_validate_system_info() {
  file=$1
  expected_os=$2
  expected_architecture=$3
  expected_os_version=$4
  expected_execution_environment=$5
  [ -f "$file" ] || return 1
  grep -Eq '"schema_version"[[:space:]]*:[[:space:]]*1([,[:space:]]|$)' "$file" || return 1
  grep -Eq '"status"[[:space:]]*:[[:space:]]*"success"' "$file" || return 1
  grep -Eq '"stage"[[:space:]]*:[[:space:]]*"system_detection"' "$file" || return 1

  saved_os=$(qv_validation_extract_field os "$file")
  saved_architecture=$(qv_validation_extract_field architecture "$file")
  saved_os_version=$(qv_validation_extract_field os_version "$file")
  saved_execution_environment=$(qv_validation_extract_field execution_environment "$file")
  saved_platform=$(qv_validation_extract_field platform "$file")

  [ "$saved_os" = "$expected_os" ] &&
  [ "$saved_architecture" = "$expected_architecture" ] &&
  [ "$saved_os_version" = "$expected_os_version" ] &&
  [ "$saved_execution_environment" = "$expected_execution_environment" ] &&
  [ -n "$saved_os_version" ] &&
  [ -n "$saved_execution_environment" ] &&
  [ "$saved_platform" = "$saved_os-$saved_architecture" ] || return 1

  case "$saved_platform" in
    macos-x86_64|macos-arm64|linux-x86_64|linux-arm64|windows-x86_64|windows-arm64) return 0 ;;
    *) return 1 ;;
  esac
}

qv_validate_project_registration() {
  file=$1
  expected_location=$2
  [ -f "$file" ] || return 1
  grep -Eq '"schema_version"[[:space:]]*:[[:space:]]*1([,[:space:]]|$)' "$file" || return 1
  saved_id=$(qv_validation_extract_field project_id "$file")
  saved_location=$(qv_validation_extract_field project_location "$file")
  printf '%s\n' "$saved_id" | grep -Eiq '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' || return 1
  [ "$saved_location" = "$expected_location" ]
}
