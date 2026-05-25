#!/usr/bin/env python3
"""Toggle Cursor Voice CLI on/off via its Unix socket (GNOME extension helper)."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

RUNTIME = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
SOCK = Path(RUNTIME) / "cursor-voice-cli.sock"
LAUNCH = os.environ.get("CURSOR_VOICE_CLI", "cursor-voice-cli")


def _resolve_launch() -> str:
    if os.path.isabs(LAUNCH) and os.access(LAUNCH, os.X_OK):
        return LAUNCH
    local = Path.home() / ".local" / "bin" / LAUNCH
    if local.is_file() and os.access(local, os.X_OK):
        return str(local)
    found = shutil.which(LAUNCH)
    if found:
        return found
    return LAUNCH


def _send(command: str) -> str:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(2.0)
        client.connect(str(SOCK))
        client.sendall(f"{command}\n".encode())
        return client.recv(64).decode(errors="replace").strip().lower()


def main() -> int:
    if SOCK.exists():
        try:
            if _send("quit") == "ok":
                return 0
        except OSError:
            pass

    try:
        subprocess.Popen(
            [_resolve_launch()],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as exc:
        print(f"Could not start {LAUNCH}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
