"""Global hotkey listener (X11) + Wayland compositor guidance."""

from __future__ import annotations

import logging
import re
import threading

from PyQt6.QtCore import QObject, pyqtSignal

from ipc import compositor_bind_hint, is_wayland

logger = logging.getLogger(__name__)


def normalize_pynput_hotkey(hotkey: str) -> str:
    """
    Map config hotkeys to pynput's GlobalHotKeys format.
    pynput on Linux uses <cmd> for the Super/Windows key, not <super>.
    """
    combo = hotkey.strip().lower()
    combo = combo.replace("<super>", "<cmd>")
    combo = combo.replace("super+", "<cmd>+")
    # Normalize key names
    combo = re.sub(r"\s*\+\s*", "+", combo)
    combo = combo.replace("++", "+")
    return combo


def hotkey_display(hotkey: str) -> str:
    return (
        hotkey.replace("<super>", "Super")
        .replace("<cmd>", "Super")
        .replace("+", "+")
        .replace("<space>", "Space")
    )


class HotkeyListener(QObject):
    """Emits triggered when the configured global hotkey is pressed (X11)."""

    triggered = pyqtSignal()
    failed = pyqtSignal(str)
    wayland_mode = pyqtSignal(str)  # compositor bind instructions

    def __init__(self, hotkey: str) -> None:
        super().__init__()
        self.hotkey = hotkey
        self._listener = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> None:
        if is_wayland():
            hint = compositor_bind_hint(hotkey_display(self.hotkey))
            logger.info("Wayland session — compositor hotkey via cursor-voice-cli-trigger")
            self.wayland_mode.emit(hint)
            return

        self._thread = threading.Thread(target=self._run, name="hotkey-listener", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass

    def _run(self) -> None:
        try:
            from pynput import keyboard
        except ImportError:
            self.failed.emit("pynput is not installed.")
            return

        combo = normalize_pynput_hotkey(self.hotkey)
        logger.info("Registering global hotkey: %s → pynput %s", self.hotkey, combo)

        def on_activate() -> None:
            if not self._stop.is_set():
                logger.debug("Hotkey activated: %s", combo)
                self.triggered.emit()

        try:
            self._listener = keyboard.GlobalHotKeys({combo: on_activate})
            logger.info("Global hotkey registered: %s", combo)
            self._listener.run()
        except Exception as exc:
            hint = compositor_bind_hint(hotkey_display(self.hotkey))
            msg = (
                f"Could not register hotkey '{self.hotkey}' (pynput: {combo}).\n"
                f"Error: {exc}\n\n"
                f"{hint}\n\n"
                "Or double-click the overlay / press Space when it is focused."
            )
            logger.error(msg)
            self.failed.emit(msg)
