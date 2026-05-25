#!/usr/bin/env bash
# Install only the Wayland compositor trigger (no sudo). Run after updating the app.
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRIGGER="${HOME}/.local/bin/cursor-voice-cli-trigger"
mkdir -p "${HOME}/.local/bin"
cat > "${TRIGGER}" <<EOF
#!/usr/bin/env bash
exec "${PROJECT_DIR}/.venv/bin/python" "${PROJECT_DIR}/main.py" --trigger
EOF
chmod +x "${TRIGGER}"
echo "Installed: ${TRIGGER}"
echo "Hyprland: bind = SUPER, SPACE, exec, cursor-voice-cli-trigger"
