#!/usr/bin/env bash
# Open Cursor Agent in GNOME Terminal (uses the app's dedicated tmux socket)
set -euo pipefail
SESSION="${1:-cursor-voice-cli}"
SOCK="${HOME}/.cache/cursor-voice-cli/tmux.sock"
if [[ -z "${DBUS_SESSION_BUS_ADDRESS:-}" && -n "${XDG_RUNTIME_DIR:-}" && -S "${XDG_RUNTIME_DIR}/bus" ]]; then
  export DBUS_SESSION_BUS_ADDRESS="unix:path=${XDG_RUNTIME_DIR}/bus"
fi
exec gnome-terminal --window -- bash -lc "TMUX= tmux -S '${SOCK}' attach -t '${SESSION}' || { echo session not found; bash -l; }"
