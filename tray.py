"""System tray integration — keep voice running while the overlay is hidden."""

from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from gui import VoiceOverlayBase, make_tray_icon


class AppTrayIcon(QObject):
    """Tray icon with menu; double-click restores the landscape overlay."""

    show_requested = pyqtSignal()
    listen_requested = pyqtSignal()
    settings_requested = pyqtSignal()
    terminal_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(
        self,
        overlay: VoiceOverlayBase,
        strings: dict[str, str],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._overlay = overlay
        self._strings = strings
        self._tray = QSystemTrayIcon(parent)
        self._tray.setIcon(make_tray_icon())
        self._tray.setToolTip("Cursor Voice CLI")

        menu = QMenu()
        menu.setStyleSheet(
            "QMenu { background: #1a1a24; color: #eee; border: 1px solid #333; padding: 4px; }"
            "QMenu::item { padding: 6px 20px; border-radius: 4px; }"
            "QMenu::item:selected { background: #3d5afe; }"
        )

        self._act_show = QAction(strings.get("menu_show", "Show window"), menu)
        self._act_listen = QAction(strings.get("menu_listen", "Start listening"), menu)
        self._act_terminal = QAction(strings.get("menu_terminal", "Open terminal"), menu)
        self._act_settings = QAction(strings.get("menu_settings", "Settings…"), menu)
        self._act_quit = QAction(strings.get("menu_quit", "Quit"), menu)

        self._act_show.triggered.connect(self.show_overlay)
        self._act_listen.triggered.connect(self.listen_requested.emit)
        self._act_terminal.triggered.connect(self.terminal_requested.emit)
        self._act_settings.triggered.connect(self.settings_requested.emit)
        self._act_quit.triggered.connect(self.quit_requested.emit)

        menu.addAction(self._act_show)
        menu.addAction(self._act_listen)
        menu.addSeparator()
        menu.addAction(self._act_terminal)
        menu.addAction(self._act_settings)
        menu.addSeparator()
        menu.addAction(self._act_quit)

        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._on_tray_activated)

    def is_available(self) -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def start(self) -> None:
        if self.is_available():
            self._tray.show()

    def stop(self) -> None:
        self._tray.hide()

    def set_strings(self, strings: dict[str, str]) -> None:
        self._strings = strings
        self._act_show.setText(strings.get("menu_show", "Show window"))
        self._act_listen.setText(strings.get("menu_listen", "Start listening"))
        self._act_terminal.setText(strings.get("menu_terminal", "Open terminal"))
        self._act_settings.setText(strings.get("menu_settings", "Settings…"))
        self._act_quit.setText(strings.get("menu_quit", "Quit"))

    def set_tooltip(self, text: str) -> None:
        self._tray.setToolTip(f"Cursor Voice — {text}")

    def show_overlay(self) -> None:
        self._overlay.show_from_tray()
        self.show_requested.emit()

    def hide_overlay(self) -> None:
        self._overlay.hide_to_tray()

    def set_overlay(self, overlay: VoiceOverlayBase) -> None:
        self._overlay = overlay

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self.show_overlay()
