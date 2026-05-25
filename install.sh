#!/usr/bin/env bash
# One-click install for Cursor Voice CLI (Arch Linux)
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_PYTHON="${PROJECT_DIR}/.venv/bin/python"
DESKTOP_ID="cursor-voice-cli.desktop"
DESKTOP_TARGET="${HOME}/.local/share/applications/${DESKTOP_ID}"
LAUNCHER="${HOME}/.local/bin/cursor-voice-cli"
TRIGGER="${HOME}/.local/bin/cursor-voice-cli-trigger"

echo "=============================================="
echo "  Cursor Voice CLI — Install"
echo "  ${PROJECT_DIR}"
echo "=============================================="
echo

# --- System dependencies (Arch) ---
echo "[1/5] Installing system packages (may ask for sudo)…"
if command -v pacman >/dev/null 2>&1; then
  sudo pacman -S --needed --noconfirm portaudio ffmpeg python python-pip tmux
else
  echo "Warning: pacman not found. Install manually: portaudio, ffmpeg, python"
fi

# --- Python venv ---
echo "[2/5] Creating Python virtual environment…"
RECREATE_VENV=0
if [[ -d "${PROJECT_DIR}/.venv" ]]; then
  # Fix venv moved from ~/Documents → ~/Documenti (broken pip shebangs)
  if [[ -f "${PROJECT_DIR}/.venv/bin/pip" ]] && head -1 "${PROJECT_DIR}/.venv/bin/pip" | grep -q "Documents/cursor-voice-cli"; then
    echo "  Detected stale .venv from old path — recreating…"
    RECREATE_VENV=1
  fi
fi
if [[ ! -d "${PROJECT_DIR}/.venv" ]] || [[ "${RECREATE_VENV}" -eq 1 ]]; then
  rm -rf "${PROJECT_DIR}/.venv"
  python -m venv "${PROJECT_DIR}/.venv"
fi
"${VENV_PYTHON}" -m pip install -U pip wheel -q
"${VENV_PYTHON}" -m pip install -r "${PROJECT_DIR}/requirements.txt" -q

# --- Launcher script ---
echo "[3/5] Installing command launcher…"
mkdir -p "${HOME}/.local/bin"
cat > "${LAUNCHER}" <<EOF
#!/usr/bin/env bash
cd "${PROJECT_DIR}"
# Session bus + display for terminal emulators launched from Rofi/Wofi
if [[ -z "\${DBUS_SESSION_BUS_ADDRESS:-}" && -n "\${XDG_RUNTIME_DIR:-}" && -S "\${XDG_RUNTIME_DIR}/bus" ]]; then
  export DBUS_SESSION_BUS_ADDRESS="unix:path=\${XDG_RUNTIME_DIR}/bus"
fi
exec "${VENV_PYTHON}" "${PROJECT_DIR}/main.py" "\$@"
EOF
chmod +x "${LAUNCHER}"

# --- Compositor trigger (Wayland: Super+Space etc.) ---
echo "[3b/5] Installing Wayland compositor trigger…"
cat > "${TRIGGER}" <<EOF
#!/usr/bin/env bash
# Called from Hyprland/Sway/etc. while cursor-voice-cli is running
exec "${VENV_PYTHON}" "${PROJECT_DIR}/main.py" --trigger
EOF
chmod +x "${TRIGGER}"

# --- Desktop entry ---
echo "[4/5] Registering desktop application…"
mkdir -p "${HOME}/.local/share/applications"
cat > "${DESKTOP_TARGET}" <<EOF
[Desktop Entry]
Type=Application
Name=Cursor Voice CLI
Comment=Voice overlay for the Cursor Agent CLI
Exec=${LAUNCHER}
Path=${PROJECT_DIR}
Icon=audio-input-microphone
Terminal=false
Categories=Utility;Audio;
StartupWMClass=cursor-voice-cli
Keywords=cursor;voice;agent;overlay;
EOF

# Install script entry (re-run installer from app menu)
cat > "${PROJECT_DIR}/${DESKTOP_ID}" <<EOF
[Desktop Entry]
Type=Application
Name=Install Cursor Voice CLI
Comment=One-click setup for Cursor Voice CLI
Exec=bash -lc 'cd "${PROJECT_DIR}" && ./install.sh'
Path=${PROJECT_DIR}
Icon=system-software-install
Terminal=true
Categories=Utility;
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "${HOME}/.local/share/applications" 2>/dev/null || true
fi

chmod +x "${PROJECT_DIR}/main.py" "${PROJECT_DIR}/install.sh"

# --- Cursor agent check ---
echo "[5/5] Checking Cursor Agent CLI…"
if command -v agent >/dev/null 2>&1; then
  echo "  Found: $(command -v agent)"
  if ! agent status >/dev/null 2>&1; then
    echo "  Note: run 'agent login' if you are not authenticated yet."
  fi
else
  echo "  Warning: 'agent' not on PATH. Install Cursor CLI, then: agent login"
fi

echo
echo "=============================================="
echo "  Install complete"
echo "=============================================="
echo
echo "  Launch:  cursor-voice-cli"
echo "           (or find 'Cursor Voice CLI' in Rofi/Wofi)"
echo
echo "  Settings: right-click the overlay → Settings…"
echo "  Hotkey X11:     Super+V (in-app, if pynput works)"
echo "  Hotkey Wayland: bind Super+Space → cursor-voice-cli-trigger"
echo "                  (see ~/.config/cursor-voice-cli/wayland-hotkey.txt after first run)"
echo
read -r -p "Start Cursor Voice CLI now? [Y/n] " REPLY
if [[ ! "${REPLY}" =~ ^[Nn]$ ]]; then
  exec "${LAUNCHER}"
fi
