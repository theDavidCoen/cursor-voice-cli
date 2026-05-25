#!/usr/bin/env bash
# Non-destructive pre-install checks (no sudo, no install)
set -u
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${PROJECT_DIR}"
FAIL=0

pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; FAIL=1; }

echo "Cursor Voice CLI — verify (read-only)"
echo "Project: ${PROJECT_DIR}"
echo

if [[ ! -x .venv/bin/python ]]; then
  fail "Missing .venv — run ./install.sh first or: python -m venv .venv"
else
  pass ".venv exists"
  if [[ -f .venv/bin/pip ]] && head -1 .venv/bin/pip | grep -q "Documents/cursor-voice-cli"; then
    fail "Stale .venv (old Documents path) — install.sh will recreate it"
  else
    pass ".venv path looks OK"
  fi
  if .venv/bin/python -m py_compile main.py config.py gui.py settings_ui.py 2>/dev/null; then
    pass "Python syntax"
  else
    fail "Python syntax errors"
  fi
  if .venv/bin/python -c "import pydub" 2>/dev/null; then
    pass "pydub import"
  else
    fail "pydub (needs audioop-lts on Python 3.13+) — fixed by install.sh"
  fi
fi

for pkg in portaudio ffmpeg python; do
  pacman -Q "${pkg}" &>/dev/null && pass "pacman: ${pkg}" || fail "pacman: ${pkg} missing"
done

command -v agent &>/dev/null && pass "agent CLI: $(command -v agent)" || fail "agent CLI not found"
agent status &>/dev/null && pass "agent login" || fail "agent not logged in (run: agent login)"

[[ -f "${HOME}/.local/bin/cursor-voice-cli" ]] && pass "launcher installed" || echo "INFO: launcher not installed yet (normal before install)"

bash -n install.sh && pass "install.sh syntax" || fail "install.sh syntax"

echo
if [[ "${FAIL}" -eq 0 ]]; then
  echo "All checks passed. Safe to run: ./install.sh"
else
  echo "Some checks failed. Run ./install.sh to fix venv/deps, or fix items above."
fi
exit "${FAIL}"
