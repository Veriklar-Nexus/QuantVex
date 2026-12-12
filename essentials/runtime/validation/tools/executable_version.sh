qv_test_uv_version() {
uv_path=$1 expected_version=$2
[ -x "$uv_path" ] || return 1
actual=$("$uv_path" --version 2>/dev/null) || return 1
case "$actual" in "uv $expected_version"*) return 0 ;; *) return 1 ;; esac
}
