# Return 0 when sync is needed, 1 when synchronized, 2 on validation error.
qv_dependencies_need_sync() {
uv_path=$1 venv_python=$2 lock_path=$3
output=$("$uv_path" pip sync --dry-run --python "$venv_python" "$lock_path" 2>&1) || { printf '%s\n' "$output" >&2; return 2; }
case "$output" in *"Would make no changes"*) return 1 ;; *) return 0 ;; esac
}
