# QuantVex POSIX terminal encoding setup.
# Keep shell output UTF-8 on Linux and macOS without using Windows commands.
# Respect an already-active UTF-8 locale and any explicit LC_ALL override.
qv_configure_utf8_locale() {
  current_charmap=$(locale charmap 2>/dev/null || true)
  case "$current_charmap" in
    UTF-8|utf8|UTF8) return 0 ;;
  esac

  # LC_ALL has precedence over LC_CTYPE. Do not silently override an
  # explicit user-wide locale choice.
  if [ -n "${LC_ALL:-}" ]; then
    return 0
  fi

  for candidate in C.UTF-8 C.utf8 en_US.UTF-8; do
    candidate_charmap=$(LC_CTYPE="$candidate" locale charmap 2>/dev/null || true)
    case "$candidate_charmap" in
      UTF-8|utf8|UTF8)
        LC_CTYPE=$candidate
        export LC_CTYPE
        return 0
        ;;
    esac
  done
}

qv_configure_utf8_locale
unset -f qv_configure_utf8_locale 2>/dev/null || true
