"""Landscape voice overlay — ChatGPT / Gemini inspired UI with system-tray support."""

from __future__ import annotations

import logging
import math
from enum import Enum, auto

logger = logging.getLogger(__name__)

from PyQt6.QtCore import QPoint, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from audio_handler import AudioLevelMonitor
from config import AppConfig
from i18n import ui_strings
from ipc import is_wayland


def landscape_metrics(app_config: AppConfig) -> tuple[int, int, int]:
    """Return (width, height, orb_diameter) sized for landscape bar."""
    orb = max(56, min(app_config.overlay_size, 100))
    height = max(app_config.overlay_height, orb + 44)
    width = max(app_config.overlay_width, 440)
    return width, height, orb


class OverlayState(Enum):
    IDLE = auto()
    LISTENING = auto()
    PROCESSING = auto()
    SPEAKING = auto()


def _state_key(state: OverlayState) -> str:
    if isinstance(state, OverlayState):
        return state.name.lower()
    return str(state).lower().split(".")[-1]


STATE_THEME = {
    "idle": {
        "accent": QColor(99, 102, 241),
        "accent2": QColor(139, 92, 246),
        "glow": QColor(99, 102, 241, 90),
        "label": "Idle",
    },
    "listening": {
        "accent": QColor(59, 130, 246),
        "accent2": QColor(34, 211, 238),
        "glow": QColor(59, 130, 246, 110),
        "label": "Listening",
    },
    "processing": {
        "accent": QColor(245, 158, 11),
        "accent2": QColor(251, 191, 36),
        "glow": QColor(245, 158, 11, 100),
        "label": "Thinking",
    },
    "speaking": {
        "accent": QColor(16, 185, 129),
        "accent2": QColor(52, 211, 153),
        "glow": QColor(16, 185, 129, 100),
        "label": "Speaking",
    },
}


def _ipx(value: float) -> int:
    return int(round(value))


def make_tray_icon(size: int = 32) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QRadialGradient(size / 2, size / 2, size / 2)
    g.setColorAt(0, QColor(99, 102, 241))
    g.setColorAt(1, QColor(59, 130, 246))
    p.setBrush(g)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(2, 2, size - 4, size - 4)
    p.setPen(QPen(QColor(255, 255, 255, 200), 1.5))
    p.drawArc(8, 10, size - 16, size - 14, 30 * 16, 120 * 16)
    p.end()
    return QIcon(pm)


class VoiceOrbWidget(QWidget):
    """Animated voice orb (landscape layout, left side)."""

    def __init__(self, diameter: int, level_monitor: AudioLevelMonitor) -> None:
        super().__init__()
        self._diameter = diameter
        self.level_monitor = level_monitor
        self._state_key = "idle"
        self._phase = 0.0
        self.setFixedSize(diameter + 8, diameter + 8)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def set_state(self, state) -> None:
        self._state_key = _state_key(state)
        self.update()

    def _tick(self) -> None:
        self._phase += 0.11
        if self._state_key == "idle":
            self.level_monitor.decay(0.9)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = STATE_THEME.get(self._state_key, STATE_THEME["idle"])
        cx, cy = self.width() / 2, self.height() / 2
        r = self._diameter / 2

        glow = QRadialGradient(cx, cy, r + 14)
        glow.setColorAt(0, theme["glow"])
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(glow)
        p.setPen(Qt.PenStyle.NoPen)
        glow_r = r + 12
        p.drawEllipse(
            _ipx(cx - glow_r),
            _ipx(cy - glow_r),
            _ipx(glow_r * 2),
            _ipx(glow_r * 2),
        )

        orb = QRadialGradient(cx - r * 0.2, cy - r * 0.25, r * 1.2)
        orb.setColorAt(0, theme["accent2"])
        orb.setColorAt(0.55, theme["accent"])
        orb.setColorAt(1, QColor(20, 20, 28))
        p.setBrush(orb)
        p.drawEllipse(_ipx(cx - r), _ipx(cy - r), _ipx(r * 2), _ipx(r * 2))

        level = self.level_monitor.level
        if self._state_key == "idle" and level < 0.05:
            level = 0.1 + 0.05 * math.sin(self._phase)

        bar_n = 24
        inner = r * 0.38
        outer = r * 0.88
        p.setPen(QPen(QColor(255, 255, 255, 210), 2.0))
        for i in range(bar_n):
            ang = (2 * math.pi * i / bar_n) + self._phase * 0.2
            jitter = 0.4 + 0.6 * abs(math.sin(ang * 2.5 + self._phase))
            bl = level * jitter
            if self._state_key == "processing":
                bl = 0.3 + 0.4 * abs(math.sin(self._phase + i * 0.25))
            length = inner + (outer - inner) * min(1.0, bl + 0.08)
            x1, y1 = cx + inner * math.cos(ang), cy + inner * math.sin(ang)
            x2, y2 = cx + length * math.cos(ang), cy + length * math.sin(ang)
            p.drawLine(int(x1), int(y1), int(x2), int(y2))
        p.end()


class LandscapePanel(QWidget):
    """Rounded glass card background for the landscape bar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state_key = "idle"
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )

    def set_state(self, state) -> None:
        self._state_key = _state_key(state)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        radius = 22.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        bg = QLinearGradient(0, 0, self.width(), self.height())
        bg.setColorAt(0, QColor(22, 22, 30, 242))
        bg.setColorAt(1, QColor(14, 14, 20, 248))
        p.fillPath(path, bg)

        theme = STATE_THEME.get(self._state_key, STATE_THEME["idle"])
        border = QLinearGradient(0, 0, self.width(), 0)
        c1, c2 = theme["accent"], theme["accent2"]
        border.setColorAt(0, QColor(c1.red(), c1.green(), c1.blue(), 120))
        border.setColorAt(0.5, QColor(c2.red(), c2.green(), c2.blue(), 180))
        border.setColorAt(1, QColor(c1.red(), c1.green(), c1.blue(), 80))
        p.setPen(QPen(border, 1.2))
        p.drawPath(path)
        p.end()


def _icon_button(text: str, tooltip: str) -> QPushButton:
    btn = QPushButton(text)
    btn.setFixedSize(36, 36)
    btn.setToolTip(tooltip)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setStyleSheet(
        "QPushButton {"
        "  background: rgba(255,255,255,0.06);"
        "  color: rgba(255,255,255,0.9);"
        "  border: 1px solid rgba(255,255,255,0.1);"
        "  border-radius: 18px;"
        "  font-size: 15px;"
        "  font-weight: 600;"
        "}"
        "QPushButton:hover { background: rgba(255,255,255,0.12); }"
        "QPushButton:pressed { background: rgba(255,255,255,0.18); }"
    )
    return btn


class VoiceOverlayBase(QWidget):
    """Shared signals and hooks for all overlay layouts."""

    activated = pyqtSignal()
    open_settings = pyqtSignal()
    open_terminal = pyqtSignal()
    quit_app = pyqtSignal()
    hide_to_tray_requested = pyqtSignal()
    stop_session_requested = pyqtSignal()
    mic_mute_toggled = pyqtSignal(bool)

    def set_mic_muted(self, muted: bool) -> None:
        """Update mute affordance (override in subclasses)."""


class VoiceOverlayCompact(VoiceOverlayBase):
    """Interface 1 — landscape always-on-top voice bar; drag to move, tray to hide."""

    def __init__(
        self,
        app_config: AppConfig,
        level_monitor: AudioLevelMonitor,
        locale: str = "it",
    ) -> None:
        super().__init__()
        self.app_config = app_config
        self.level_monitor = level_monitor
        self._locale = locale
        self._strings = ui_strings(locale)
        self._state = OverlayState.IDLE
        self._hotkey_hint = "Super+V"
        self._drag_pos: QPoint | None = None
        self._user_positioned = False
        self._in_tray = False

        w, h, orb = landscape_metrics(app_config)

        self.setFixedSize(w, h)
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        # Tool windows are often invisible on Wayland; use a normal window there.
        if is_wayland():
            flags |= Qt.WindowType.Window
        else:
            flags |= Qt.WindowType.Tool
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowOpacity(1.0)
        if app_config.always_on_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._panel = LandscapePanel(self)
        self._panel.setMinimumSize(w, h)
        panel_layout = QHBoxLayout(self._panel)
        panel_layout.setContentsMargins(16, 14, 14, 14)
        panel_layout.setSpacing(14)

        self.waveform = VoiceOrbWidget(orb, level_monitor)
        panel_layout.addWidget(self.waveform, alignment=Qt.AlignmentFlag.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.title_label = QLabel("Cursor Voice")
        self.title_label.setStyleSheet(
            "color: rgba(255,255,255,0.95); font-size: 15px; font-weight: 600;"
        )
        title_font = QFont()
        title_font.setPointSize(13)
        title_font.setWeight(QFont.Weight.DemiBold)
        self.title_label.setFont(title_font)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            "color: rgba(255,255,255,0.55); font-size: 12px; font-weight: 400;"
        )
        self.status_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )

        self.hint_label = QLabel("")
        self.hint_label.setStyleSheet(
            "color: rgba(255,255,255,0.35); font-size: 10px;"
        )
        text_col.addWidget(self.title_label)
        text_col.addWidget(self.status_label)
        text_col.addWidget(self.hint_label)
        text_col.addStretch(1)
        panel_layout.addLayout(text_col, stretch=1)

        btn_col = QHBoxLayout()
        btn_col.setSpacing(6)
        self.btn_tray = _icon_button("−", self._strings.get("tooltip_tray", "Hide to tray"))
        self.btn_mic = _icon_button("●", self._strings.get("tooltip_listen", "Listen"))
        self.btn_terminal = _icon_button("▢", self._strings.get("menu_terminal", "Terminal"))
        self.btn_settings = _icon_button("⚙", self._strings.get("menu_settings", "Settings"))
        btn_col.addWidget(self.btn_tray)
        btn_col.addWidget(self.btn_mic)
        btn_col.addWidget(self.btn_terminal)
        btn_col.addWidget(self.btn_settings)
        btn_wrap = QWidget()
        btn_wrap.setLayout(btn_col)
        panel_layout.addWidget(btn_wrap, alignment=Qt.AlignmentFlag.AlignVCenter)

        outer.addWidget(self._panel, stretch=1)

        self.btn_tray.clicked.connect(self._on_tray_clicked)
        self.btn_mic.clicked.connect(self.activated.emit)
        self.btn_terminal.clicked.connect(self.open_terminal.emit)
        self.btn_settings.clicked.connect(self.open_settings.emit)

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        self.set_overlay_state(self._state)

    def _on_tray_clicked(self) -> None:
        self.hide_to_tray_requested.emit()

    def hide_to_tray(self) -> None:
        self._in_tray = True
        self.hide()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._place_if_default()

    def present(self) -> None:
        """Show and focus the overlay (call after the Qt event loop is running)."""
        self._in_tray = False
        self.setWindowOpacity(1.0)
        self._place_if_default()
        self.show()
        self.raise_()
        self.activateWindow()
        self.repaint()
        if not self._user_positioned:
            QTimer.singleShot(50, self._place_if_default)
        logger.info(
            "Overlay shown (%dx%d) at %d,%d",
            self.width(),
            self.height(),
            self.x(),
            self.y(),
        )

    def show_from_tray(self) -> None:
        self.present()

    def update_hotkey_hint(self, hotkey: str) -> None:
        display = hotkey.replace("<super>", "Super+").replace("<", "").replace(">", "")
        self._hotkey_hint = display
        if _state_key(self._state) == "idle":
            self.hint_label.setText(self._strings["idle"].format(hotkey=display))

    def resize_overlay(self, size: int) -> None:
        """Resize orb; scales bar height slightly."""
        self.app_config.overlay_size = size
        w, h, orb = landscape_metrics(self.app_config)
        self.setFixedSize(w, h)
        self._panel.setMinimumSize(w, h)
        self.waveform.setFixedSize(orb + 8, orb + 8)
        self.waveform._diameter = orb
        self.update()

    def set_locale(self, locale: str) -> None:
        self._locale = locale
        self._strings = ui_strings(locale)
        self.btn_tray.setToolTip(self._strings.get("tooltip_tray", "Hide to tray"))
        self.btn_mic.setToolTip(self._strings.get("tooltip_listen", "Listen"))
        self.btn_terminal.setToolTip(self._strings.get("menu_terminal", "Terminal"))
        self.btn_settings.setToolTip(self._strings.get("menu_settings", "Settings"))
        self.set_overlay_state(self._state)

    def set_overlay_state(self, state, message: str | None = None) -> None:
        self._state = state
        key = _state_key(state)
        self._panel.set_state(state)
        self.waveform.set_state(state)

        hint = getattr(self, "_hotkey_hint", "Super+V")
        titles = {
            "idle": self._strings.get("state_idle", "Ready"),
            "listening": self._strings.get("state_listening", "Listening"),
            "processing": self._strings.get("state_thinking", "Thinking"),
            "speaking": self._strings.get("state_speaking", "Speaking"),
        }
        labels = {
            "idle": self._strings["idle"].format(hotkey=hint),
            "listening": self._strings["listening"],
            "processing": self._strings["thinking"],
            "speaking": self._strings["speaking"],
        }
        subtitle = message or labels.get(key, "")
        self.title_label.setText(titles.get(key, titles["idle"]))
        self.status_label.setText(subtitle)

        if key == "idle":
            self.hint_label.setText(self._strings.get("wake_word_idle", "")[:60])
        elif key == "listening":
            self.hint_label.setText(self._strings.get("armed_listening", ""))
        else:
            self.hint_label.setText("")

        self.setWindowTitle(f"Cursor Voice — {subtitle[:40]}")

    def _show_context_menu(self, pos) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #1a1a24; color: #eee; border: 1px solid #333; padding: 4px; }"
            "QMenu::item:selected { background: #3d5afe; }"
        )
        menu.addAction(self._strings["menu_listen"], self.activated.emit)
        menu.addAction(self._strings.get("menu_tray", "Hide to tray"), self._on_tray_clicked)
        menu.addAction(self._strings.get("menu_terminal", "Open terminal"), self.open_terminal.emit)
        menu.addAction(self._strings["menu_settings"], self.open_settings.emit)
        menu.addSeparator()
        menu.addAction(self._strings["menu_quit"], self.quit_app.emit)
        menu.exec(self.mapToGlobal(pos))

    def _place_if_default(self) -> None:
        if self._user_positioned:
            return
        self._place_bottom_center()

    def _place_bottom_center(self) -> None:
        screens = QApplication.screens()
        screen = QApplication.primaryScreen()
        if screen is None and screens:
            screen = screens[0]
        if screen is None:
            self.move(120, 720)
            return
        geo = screen.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + geo.height() - self.height() - 72
        self.move(max(geo.x(), x), max(geo.y(), y))

    def _can_drag_at(self, pos: QPoint) -> bool:
        child = self.childAt(pos)
        w = child
        while w is not None and w is not self:
            if isinstance(w, QPushButton):
                return False
            w = w.parentWidget()
        return True

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._can_drag_at(
            event.position().toPoint()
        ):
            handle = self.windowHandle()
            if handle is not None and handle.startSystemMove():
                self._user_positioned = True
                event.accept()
                return
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            self._user_positioned = True
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()
        super().mouseDoubleClickEvent(event)

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide_to_tray_requested.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide_to_tray_requested.emit()
        elif event.key() == Qt.Key.Key_Space:
            self.activated.emit()
        super().keyPressEvent(event)

    def set_mic_muted(self, muted: bool) -> None:
        pass  # Interface 1 has no mute control


def create_voice_overlay(
    app_config: AppConfig,
    level_monitor: AudioLevelMonitor,
    locale: str = "it",
) -> VoiceOverlayBase:
    """Build overlay widget for the configured UI (1=compact, 2=studio)."""
    ui = str(app_config.overlay_ui).strip().lower()
    if ui in ("2", "studio", "interface_2", "interface2"):
        from gui_studio import VoiceOverlayStudio

        return VoiceOverlayStudio(app_config, level_monitor, locale)
    return VoiceOverlayCompact(app_config, level_monitor, locale)


# Backward compatibility
VoiceOverlay = VoiceOverlayCompact
