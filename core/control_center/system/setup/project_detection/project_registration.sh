#!/bin/sh
# QuantVex project registration stage.
# Reuses a Project ID only when the saved absolute location matches exactly.

qv_registration_json_escape() {
  printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g; s/	/\\t/g'
}

qv_registration_result() {
  qv_result_status=$1
  qv_result_project_id=$2
  qv_result_location=$3
  qv_result_action=$4
  qv_result_error=$5

  qv_escaped_id=$(qv_registration_json_escape "$qv_result_project_id")
  qv_escaped_location=$(qv_registration_json_escape "$qv_result_location")
  qv_escaped_action=$(qv_registration_json_escape "$qv_result_action")
  qv_escaped_error=$(qv_registration_json_escape "$qv_result_error")

  if [ "$qv_result_status" = success ]; then
    printf '{"schema_version":1,"status":"success","stage":"project_registration","data":{"project_id":"%s","project_location":"%s","action":"%s"},"errors":[]}\n' \
      "$qv_escaped_id" "$qv_escaped_location" "$qv_escaped_action"
  else
    printf '{"schema_version":1,"status":"error","stage":"project_registration","data":{},"errors":["%s"]}\n' "$qv_escaped_error"
  fi
}

# Extract a JSON string property without requiring jq or Python.
qv_json_string_field() {
  qv_json_input=$1
  qv_json_key=$2
  printf '%s\n' "$qv_json_input" | awk -v wanted="$qv_json_key" '
    { source = source $0 "\n" }
    END {
      total = length(source)
      i = 1
      while (i <= total) {
        if (substr(source, i, 1) != "\"") { i++; continue }
        i++
        key = ""
        while (i <= total) {
          ch = substr(source, i, 1)
          if (ch == "\\") {
            key = key ch substr(source, i + 1, 1)
            i += 2
          } else if (ch == "\"") {
            i++
            break
          } else {
            key = key ch
            i++
          }
        }
        if (key != wanted) continue
        while (i <= total && substr(source, i, 1) ~ /[[:space:]]/) i++
        if (substr(source, i, 1) != ":") continue
        i++
        while (i <= total && substr(source, i, 1) ~ /[[:space:]]/) i++
        if (substr(source, i, 1) != "\"") continue
        i++
        value = ""
        while (i <= total) {
          ch = substr(source, i, 1)
          if (ch == "\\") {
            nextch = substr(source, i + 1, 1)
            if (nextch == "n") value = value "\n"
            else if (nextch == "r") value = value "\r"
            else if (nextch == "t") value = value "\t"
            else if (nextch == "b") value = value sprintf("%c", 8)
            else if (nextch == "f") value = value sprintf("%c", 12)
            else value = value nextch
            i += 2
          } else if (ch == "\"") {
            print value
            exit
          } else {
            value = value ch
            i++
          }
        }
        exit
      }
    }
  '
}

qv_register_project() {
  qv_reg_project_root=$1
  qv_reg_registration_path=$2

  if [ -z "$qv_reg_project_root" ] || [ -z "$qv_reg_registration_path" ]; then
    qv_registration_result error "" "" "" "Project root and registration path are required."
    return 2
  fi

  qv_reg_project_location=$(CDPATH= cd -P "$qv_reg_project_root" 2>/dev/null && pwd -P) || {
    qv_registration_result error "" "" "" "Project root does not exist or cannot be resolved."
    return 2
  }

  case "$qv_reg_project_location" in
    *'
'*)
      qv_registration_result error "" "" "" "Project paths containing newline characters are not supported."
      return 2
      ;;
  esac

  qv_reg_saved_id=""
  qv_reg_saved_location=""
  qv_reg_existing_valid=0

  if [ -f "$qv_reg_registration_path" ]; then
    qv_reg_existing_json=$(cat "$qv_reg_registration_path" 2>/dev/null || true)
    qv_reg_saved_id=$(qv_json_string_field "$qv_reg_existing_json" project_id)
    qv_reg_saved_location=$(qv_json_string_field "$qv_reg_existing_json" project_location)

    if grep -Eq '"schema_version"[[:space:]]*:[[:space:]]*1([,[:space:]]|$)' "$qv_reg_registration_path" &&
       printf '%s\n' "$qv_reg_saved_id" | grep -Eiq '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' &&
       [ -n "$qv_reg_saved_location" ]; then
      qv_reg_existing_valid=1
    fi
  fi

  # POSIX string equality is byte- and case-sensitive.
  if [ "$qv_reg_existing_valid" -eq 1 ] &&
     [ "$qv_reg_saved_location" = "$qv_reg_project_location" ]; then
    qv_registration_result success "$qv_reg_saved_id" "$qv_reg_project_location" reused ""
    return 0
  fi

  if command -v uuidgen >/dev/null 2>&1; then
    qv_reg_project_id=$(uuidgen 2>/dev/null | tr '[:upper:]' '[:lower:]')
  elif [ -r /proc/sys/kernel/random/uuid ]; then
    qv_reg_project_id=$(cat /proc/sys/kernel/random/uuid | tr '[:upper:]' '[:lower:]')
  else
    qv_registration_result error "" "$qv_reg_project_location" "" "No supported UUID generator is available."
    return 2
  fi

  printf '%s\n' "$qv_reg_project_id" |
    grep -Eiq '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' || {
      qv_registration_result error "" "$qv_reg_project_location" "" "UUID generation failed."
      return 2
    }

  qv_reg_directory=$(dirname "$qv_reg_registration_path")
  mkdir -p "$qv_reg_directory" || {
    qv_registration_result error "" "$qv_reg_project_location" "" "Could not create the registration directory."
    return 3
  }

  qv_reg_escaped_location=$(qv_registration_json_escape "$qv_reg_project_location")
  qv_reg_temporary_path="$qv_reg_registration_path.$$".tmp
  if ! printf '{\n  "schema_version": 1,\n  "project_id": "%s",\n  "project_location": "%s"\n}\n' \
      "$qv_reg_project_id" "$qv_reg_escaped_location" > "$qv_reg_temporary_path"; then
    rm -f "$qv_reg_temporary_path"
    qv_registration_result error "" "$qv_reg_project_location" "" "Could not write project registration."
    return 3
  fi

  if ! mv -f "$qv_reg_temporary_path" "$qv_reg_registration_path"; then
    rm -f "$qv_reg_temporary_path"
    qv_registration_result error "" "$qv_reg_project_location" "" "Could not save project registration."
    return 3
  fi

  qv_registration_result success "$qv_reg_project_id" "$qv_reg_project_location" created ""
  return 0
}
