#!/bin/sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
PROJECT_ROOT=$(CDPATH= cd -P "$SCRIPT_DIR/../../../.." && pwd)
ENV_ROOT="$PROJECT_ROOT/application/environment"
PYTHON_ROOT="$ENV_ROOT/python"

remove_target() {
    target=$1
    if [ -e "$target" ] || [ -L "$target" ]; then
        rm -rf -- "$target"
        printf 'Removed %s\n' "${target#"$PROJECT_ROOT"}"
    fi
}

remove_target "$ENV_ROOT/.venv"
remove_target "$ENV_ROOT/packages"
remove_target "$ENV_ROOT/tools"
remove_target "$ENV_ROOT/temp"
remove_target "$ENV_ROOT/xdg"
remove_target "$ENV_ROOT/state"
remove_target "$PROJECT_ROOT/data/logs"
remove_target "$PROJECT_ROOT/data/registration/registration.json"
remove_target "$PROJECT_ROOT/data/registration/system_info.json"

if [ -d "$PYTHON_ROOT" ]; then
    find "$PYTHON_ROOT" -mindepth 1 -maxdepth 1 ! -name '.gitignore' -exec rm -rf -- {} +
    printf '%s\n' 'Cleared downloaded Python runtime; preserved python/.gitignore.'
fi

printf '%s\n' 'QuantVex setup data has been reset.'
