"""Unix-socket IPC so compositors can trigger voice on Wayland."""

from __future__ import annotations

import logging
import os
import socket
import tempfile
import threading
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

logger = logging.getLogger(__name__)

ACTIVATE_CMD = "activate"
QUIT_CMD = "quit"


def socket_path() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    return Path(runtime) / "cursor-voice-cli.sock"


def is_wayland() -> bool:
    return bool(os.environ.get("WAYLAND_DISPLAY")) and os.environ.get("XDG_SESSION_TYPE") != "x11"


def compositor_name() -> str | None:
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    if os.environ.get("SWAYSOCK"):
        return "sway"
    if os.environ.get("XDG_CURRENT_DESKTOP", "").lower().find("kde") >= 0:
        return "kde"
    if os.environ.get("XDG_CURRENT_DESKTOP", "").lower().find("gnome") >= 0:
        return "gnome"
    return None


def compositor_bind_hint(hotkey_display: str = "Super+Space") -> str:
    """Return copy-paste bind examples for the user's compositor."""
    name = compositor_name()
    trigger = "cursor-voice-cli-trigger"
    if name == "hyprland":
        return (
            f"Hyprland (~/.config/hypr/hyprland.conf):\n"
            f"  bind = SUPER, SPACE, exec, {trigger}"
        )
    if name == "sway":
        return (
            f"Sway (~/.config/sway/config):\n"
            f"  bindsym $mod+space exec {trigger}"
        )
    return (
        f"Bind {hotkey_display} in your compositor to run:\n"
        f"  {trigger}\n"
        f"(while Cursor Voice CLI is running)"
    )


def _send_command(command: str, timeout: float = 2.0) -> bool:
    path = socket_path()
    if not path.exists():
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect(str(path))
            client.sendall(f"{command}\n".encode())
            reply = client.recv(64).decode(errors="replace").strip().lower()
        return reply == "ok"
    except OSError as exc:
        logger.debug("IPC %s failed: %s", command, exc)
        return False


def is_running() -> bool:
    return socket_path().exists()


def send_activate(timeout: float = 2.0) -> bool:
    """Tell a running app instance to start listening. Returns True if delivered."""
    return _send_command(ACTIVATE_CMD, timeout=timeout)


def send_quit(timeout: float = 2.0) -> bool:
    """Ask a running app instance to exit cleanly."""
    return _send_command(QUIT_CMD, timeout=timeout)


class ActivationServer(QObject):
    """Listens for `cursor-voice-cli-trigger` on a Unix socket."""

    activated = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._server: socket.socket | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._serve, name="ipc-server", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._server:
            try:
                self._server.close()
            except OSError:
                pass
        path = socket_path()
        if path.exists():
            try:
                path.unlink()
            except OSError:
                pass

    def _serve(self) -> None:
        path = socket_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            try:
                path.unlink()
            except OSError:
                pass

        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._server = server
        try:
            server.bind(str(path))
            server.listen(4)
            server.settimeout(0.5)
            logger.info("IPC listening on %s (use cursor-voice-cli-trigger)", path)
        except OSError as exc:
            logger.error("Could not bind IPC socket %s: %s", path, exc)
            return

        while not self._stop.is_set():
            try:
                conn, _ = server.accept()
            except OSError:
                if self._stop.is_set():
                    break
                continue
            threading.Thread(
                target=self._handle_client,
                args=(conn,),
                daemon=True,
            ).start()

        try:
            server.close()
        except OSError:
            pass

    def _handle_client(self, conn: socket.socket) -> None:
        try:
            with conn:
                conn.settimeout(2.0)
                data = conn.recv(256).decode(errors="replace").strip().lower()
                if data == ACTIVATE_CMD:
                    conn.sendall(b"ok\n")
                    if not self._stop.is_set():
                        self.activated.emit()
                elif data == QUIT_CMD:
                    conn.sendall(b"ok\n")
                    if not self._stop.is_set():
                        self.quit_requested.emit()
                else:
                    conn.sendall(b"err\n")
        except OSError:
            pass


def trigger_activate_or_launch() -> int:
    """CLI entry for compositor binds. Exit 0 on success."""
    if send_activate():
        return 0
    return 1
