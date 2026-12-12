qv_test_environment_state_identity() {
state_file=$1 project_id=$2 project_root=$3 platform_key=$4
[ -f "$state_file" ] || return 1
grep -Fq "\"project_id\": \"$project_id\"" "$state_file" &&
grep -Fq "\"project_root\": \"$project_root\"" "$state_file" &&
grep -Fq "\"platform\": \"$platform_key\"" "$state_file"
}
# Return 0 when all state metadata matches, 1 when stale or invalid.
qv_test_environment_state() {
state_file=$1 project_id=$2 project_root=$3 platform_key=$4 product_version=$5
python_version=$6 uv_version=$7 lock_path=$8 expected_venv=$9 expected_lockfile=${10} state_python=${11:-python3}
[ -f "$state_file" ] && [ -f "$lock_path" ] && [ -x "$state_python" ] || return 1
lock_size=$(wc -c < "$lock_path" | tr -d ' ')
lock_mtime=$(stat -c %Y "$lock_path" 2>/dev/null || stat -f %m "$lock_path") || return 1
STATE_FILE="$state_file" PROJECT_ID="$project_id" PROJECT_ROOT="$project_root" PLATFORM_KEY="$platform_key" PRODUCT_VERSION="$product_version" PYTHON_VERSION="$python_version" UV_VERSION="$uv_version" LOCK_SIZE="$lock_size" LOCK_MTIME="$lock_mtime" EXPECTED_VENV="$expected_venv" EXPECTED_LOCKFILE="$expected_lockfile" "$state_python" -B -c '
import json, os, sys
try:
 with open(os.environ["STATE_FILE"],encoding="utf-8-sig") as f: s=json.load(f)
 checks={"schema_version":2,"project_id":os.environ["PROJECT_ID"],"project_root":os.environ["PROJECT_ROOT"],"platform":os.environ["PLATFORM_KEY"],"product_version":os.environ["PRODUCT_VERSION"],"python_version":os.environ["PYTHON_VERSION"],"uv_version":os.environ["UV_VERSION"],"venv":os.environ["EXPECTED_VENV"],"lockfile":os.environ["EXPECTED_LOCKFILE"],"lockfile_size":int(os.environ["LOCK_SIZE"]),"lockfile_mtime":int(os.environ["LOCK_MTIME"])}
 sys.exit(0 if all(s.get(k)==v for k,v in checks.items()) else 1)
except Exception: sys.exit(1)
'
}
