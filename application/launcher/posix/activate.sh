# QuantVex session activation for Linux and macOS (Bash/Zsh).
# Source this file to expose the project-local command in this shell only.
# It does not edit shell profiles, system PATH, or files outside the project.
if [ -n "${ZSH_VERSION:-}" ]; then
  _QV_ACTIVATE_SOURCE=${(%):-%x}
else
  _QV_ACTIVATE_SOURCE=${BASH_SOURCE:-$0}
fi
_QV_LAUNCHER_DIR=$(CDPATH= cd -P "$(dirname "$_QV_ACTIVATE_SOURCE")" && pwd)
case ":$PATH:" in
  *":$_QV_LAUNCHER_DIR:"*) ;;
  *) PATH="$_QV_LAUNCHER_DIR:$PATH" ;;
esac
export PATH
unset _QV_ACTIVATE_SOURCE _QV_LAUNCHER_DIR
