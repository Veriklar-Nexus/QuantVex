#!/bin/sh
# Register the project command in a user-writable directory already on PATH.
qv_cli_json_escape() {
  printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g; s/	/\\t/g'
}

qv_register_cli() {
  qv_cli_root=$1
  qv_cli_registration=$2
  qv_cli_old_path=""
  qv_cli_old_root=""
  if [ -f "$qv_cli_registration" ]; then
    qv_cli_old_path=$(sed -n 's/^[[:space:]]*"integration_path"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$qv_cli_registration" | head -n 1)
    qv_cli_old_root=$(sed -n 's/^[[:space:]]*"project_root"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$qv_cli_registration" | head -n 1)
  fi

  qv_cli_target=""
  qv_cli_local_bin=""
  if [ -n "${HOME:-}" ]; then qv_cli_local_bin="$HOME/.local/bin"; fi
  old_ifs=$IFS
  IFS=:
  for qv_cli_dir in $PATH; do
    [ -n "$qv_cli_dir" ] || continue
    if [ -n "$qv_cli_local_bin" ] && [ "$qv_cli_dir" = "$qv_cli_local_bin" ] && [ ! -d "$qv_cli_dir" ]; then
      mkdir -p "$qv_cli_dir" || continue
    fi
    [ -d "$qv_cli_dir" ] && [ -w "$qv_cli_dir" ] || continue
    qv_cli_candidate="$qv_cli_dir/quantvex"
    if [ -e "$qv_cli_candidate" ] || [ -L "$qv_cli_candidate" ]; then
      if grep -q '^# QuantVex managed command shim$' "$qv_cli_candidate" 2>/dev/null; then
        qv_cli_target=$qv_cli_candidate
        break
      fi
      continue
    fi
    qv_cli_target=$qv_cli_candidate
    break
  done
  IFS=$old_ifs

  if [ -z "$qv_cli_target" ]; then
    if [ -n "$qv_cli_old_path" ] && [ "$qv_cli_old_root" != "$qv_cli_root" ] &&
       [ ! -d "$qv_cli_old_root" ] && [ -f "$qv_cli_old_path" ] &&
       grep -q '^# QuantVex managed command shim$' "$qv_cli_old_path" 2>/dev/null; then
      rm -f "$qv_cli_old_path"
    fi
    mkdir -p "$(dirname "$qv_cli_registration")" || return 3
    qv_cli_root_json=$(qv_cli_json_escape "$qv_cli_root")
    qv_cli_tmp="$qv_cli_registration.$$".tmp
    printf '{\n  "schema_version": 1,\n  "command": "quantvex",\n  "project_root": "%s",\n  "integration_type": "pending",\n  "integration_path": ""\n}\n' "$qv_cli_root_json" > "$qv_cli_tmp" || return 3
    mv -f "$qv_cli_tmp" "$qv_cli_registration" || { rm -f "$qv_cli_tmp"; return 3; }
    printf '%s\n' '[WARN] The bare quantvex command could not be registered.' 'No writable directory already present in PATH was found. No shell profile or PATH setting was changed.' >&2
    return 2
  fi

  if [ -n "$qv_cli_old_path" ] && [ "$qv_cli_old_path" != "$qv_cli_target" ] &&
     [ ! -d "$qv_cli_old_root" ] && [ -f "$qv_cli_old_path" ] &&
     grep -q '^# QuantVex managed command shim$' "$qv_cli_old_path" 2>/dev/null; then
    rm -f "$qv_cli_old_path"
  fi

  qv_cli_tmp="$qv_cli_target.$$".tmp
  qv_cli_quoted_root=$(printf "%s" "$qv_cli_root" | sed "s/'/'\\\\''/g")
  {
    printf '%s\n' '#!/bin/sh' '# QuantVex managed command shim'
    printf "exec sh '%s/quantvex' \"\$@\"\n" "$qv_cli_quoted_root"
  } > "$qv_cli_tmp" || return 3
  chmod 755 "$qv_cli_tmp" || { rm -f "$qv_cli_tmp"; return 3; }
  mv -f "$qv_cli_tmp" "$qv_cli_target" || { rm -f "$qv_cli_tmp"; return 3; }

  mkdir -p "$(dirname "$qv_cli_registration")" || return 3
  qv_cli_root_json=$(qv_cli_json_escape "$qv_cli_root")
  qv_cli_path_json=$(qv_cli_json_escape "$qv_cli_target")
  qv_cli_tmp="$qv_cli_registration.$$".tmp
  printf '{\n  "schema_version": 1,\n  "command": "quantvex",\n  "project_root": "%s",\n  "integration_type": "path_shim",\n  "integration_path": "%s"\n}\n' "$qv_cli_root_json" "$qv_cli_path_json" > "$qv_cli_tmp" || return 3
  mv -f "$qv_cli_tmp" "$qv_cli_registration" || { rm -f "$qv_cli_tmp"; return 3; }
  printf '%s\n' '✓ CLI command registered'
  return 0
}
