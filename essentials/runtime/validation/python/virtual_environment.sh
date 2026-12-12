qv_test_virtual_environment() {
venv_python=$1 expected_version=$2 managed_python_root=$3
[ -x "$venv_python" ] || return 1
probe=$("$venv_python" -B -c 'import sys,platform; print(platform.python_version()); print(sys.base_prefix)' 2>/dev/null) || return 1
probe_version=$(printf '%s\n' "$probe" | sed -n '1p')
probe_base=$(printf '%s\n' "$probe" | sed -n '2p')
case "$probe_base" in "$managed_python_root"/*) ;; *) return 1 ;; esac
[ "$probe_version" = "$expected_version" ]
}
