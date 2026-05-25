#!/usr/bin/env bash
# Install Cursor Voice CLI GNOME Shell extension (user scope).
set -euo pipefail

UUID="cursor-voice-cli-toggle@local"
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="${HOME}/.local/share/gnome-shell/extensions/${UUID}"
SCHEMAS_DIR="${HOME}/.local/share/glib-2.0/schemas"

echo "Installing ${UUID}"

rm -rf "${DEST}"
mkdir -p "${DEST}/bin" "${SCHEMAS_DIR}"

cp "${SRC}/extension.js" "${SRC}/metadata.json" "${DEST}/"
[[ -f "${SRC}/prefs.js" ]] && cp "${SRC}/prefs.js" "${DEST}/"
cp "${SRC}/bin/toggle-voice-assistant.py" "${DEST}/bin/"
chmod +x "${DEST}/bin/toggle-voice-assistant.py"

cp "${SRC}/schemas/"*.xml "${SCHEMAS_DIR}/"
glib-compile-schemas "${SCHEMAS_DIR}"

echo "Files copied to: ${DEST}"
installed_version="$(grep -o '"version": *[0-9]*' "${DEST}/metadata.json" | grep -o '[0-9]*')"
echo "Installed extension version: ${installed_version}"

if ! command -v gnome-extensions >/dev/null 2>&1; then
  echo "Install gnome-extensions (package gnome-shell) to enable from CLI."
  exit 0
fi

# The running shell only sees new extensions after logout (Wayland) or Alt+F2 r (X11).
if gnome-extensions list 2>/dev/null | grep -Fxq "${UUID}"; then
  gnome-extensions disable "${UUID}" 2>/dev/null || true
  gnome-extensions enable "${UUID}" 2>/dev/null || true
  echo ""
  gnome-extensions info "${UUID}" 2>/dev/null || true
  reported_version="$(gnome-extensions info "${UUID}" 2>/dev/null | sed -n 's/.*Versione: *//p' | tr -d ' ')"
  state="$(gnome-extensions info "${UUID}" 2>/dev/null | sed -n 's/.*Stato: *//p' | tr -d ' ')"
  if [[ "${reported_version}" != "${installed_version}" ]] || [[ "${state}" == *ERROR* ]]; then
    echo ""
    echo "GNOME Shell is still using old cached extension code (reports v${reported_version:-?}, disk v${installed_version})."
    echo "Run:  ./reload-extension.sh"
    echo "If that fails: log out and back in, then:  gnome-extensions enable ${UUID}"
  else
    echo ""
    echo "Extension is active in this session."
  fi
else
  echo ""
  echo "Install completed, but GNOME Shell has not loaded the extension yet."
  echo "This is normal — the message «${UUID} non esiste» only means the"
  echo "running session has not rescanned extensions."
  echo ""
  echo "Next steps:"
  echo "  1. Log out and log back in (recommended on Wayland)"
  echo "  2. Then run:  gnome-extensions enable ${UUID}"
  echo "     Or open:    Extension Manager → Cursor Voice CLI → ON"
  echo ""
  echo "Check after login:  gnome-extensions list | grep cursor-voice"
fi
