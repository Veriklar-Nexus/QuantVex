qv_test_python_runtime() {
python_path=$1 expected_version=$2
[ -x "$python_path" ] || return 1
actual=$("$python_path" -B -c 'import platform; print(platform.python_version())' 2>/dev/null) || return 1
[ "$actual" = "$expected_version" ]
}
