"""Interface 2 — large voice studio window (ChatGPT / Gemini voice mode style)."""

from __future__ import annotations

import logging

from PyQt6.QtCore import QEvent, QObject, QPoint, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from audio_handler import AudioLevelMonitor
from config import AppConfig
from gui import (
    OverlayState,
    VoiceOrbWidget,
    VoiceOverlayBase,
    _state_key,
    is_wayland,
)
from i18n import ui_strings

logger = logging.getLogger(__name__)


class _TooltipBlocker(QObject):
    """Suppress Qt native tooltips (broken black boxes on Wayland/KDE)."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            return True
        return super().eventFilter(obj, event)


def _disable_tooltips(widget: QWidget) -> None:
    widget.setToolTip("")
    widget.installEventFilter(_TooltipBlocker(widget))


def studio_metrics(app_config: AppConfig) -> tuple[int, int, int]:
    w = max(680, app_config.studio_width)
    h = max(360, app_config.studio_height)
    orb = max(120, min(app_config.overlay_size + 72, 200))
    return w, h, orb


class StudioPanel(QWidget):
    """Full-window dark gradient background."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state_key = "idle"
        self._mic_muted = False

    def set_state(self, state) -> None:
        self._state_key = _state_key(state)
        self.update()

    def set_mic_muted(self, muted: bool) -> None:
        self._mic_muted = muted
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect()
        rect = QRectF(r.x() + 1, r.y() + 1, r.width() - 2, r.height() - 2)
        path = QPainterPath()
        path.addRoundedRect(rect, 20.0, 20.0)

        bg = QLinearGradient(0, 0, 0, self.height())
        bg.setColorAt(0, QColor(18, 22, 42))
        bg.setColorAt(0.45, QColor(10, 12, 24))
        bg.setColorAt(1, QColor(6, 8, 16))
        p.fillPath(path, bg)

        if self._mic_muted:
            p.fillPath(path, QColor(80, 20, 20, 35))

        center_glow = QLinearGradient(
            self.width() / 2 - 120,
            self.height() / 2 - 80,
            self.width() / 2 + 120,
            self.height() / 2 + 80,
        )
        center_glow.setColorAt(0, QColor(56, 120, 255, 28))
        center_glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillPath(path, center_glow)

        border = QPen(QColor(255, 255, 255, 22), 1.0)
        p.setPen(border)
        p.drawPath(path)
        p.end()


def _pill_button(icon: str, *, danger: bool = False) -> QPushButton:
    btn = QPushButton(icon)
    btn.setFixedSize(52, 52)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    base = (
        "QPushButton {"
        "  background: rgba(255,255,255,0.07);"
        "  color: rgba(255,255,255,0.92);"
        "  border: 1px solid rgba(255,255,255,0.14);"
        "  border-radius: 26px;"
        "  font-size: 20px;"
        "  font-weight: 600;"
        "}"
        "QPushButton:hover { background: rgba(255,255,255,0.14); }"
    )
    if danger:
        base += (
            "QPushButton {"
            "  background: rgba(220, 60, 60, 0.28);"
            "  border-color: rgba(239, 83, 80, 0.55);"
            "  color: #ffffff;"
            "}"
            "QPushButton:hover {"
            "  background: rgba(220, 60, 60, 0.45);"
            "  color: #ffffff;"
            "}"
        )
    btn.setStyleSheet(base)
    return btn


def _chrome_button(icon: str, *, danger: bool = False) -> QPushButton:
    """Small top-bar control (quit, tray, settings)."""
    btn = QPushButton(icon)
    btn.setFixedSize(32, 32)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    style = (
        "QPushButton {"
        "  background: rgba(255,255,255,0.06);"
        "  color: rgba(255,255,255,0.88);"
        "  border: 1px solid rgba(255,255,255,0.12);"
        "  border-radius: 16px;"
        "  font-size: 15px;"
        "  font-weight: 600;"
        "}"
        "QPushButton:hover { background: rgba(255,255,255,0.14); color: white; }"
        "QPushButton:pressed { background: rgba(255,255,255,0.2); }"
    )
    if danger:
        style += (
            "QPushButton {"
            "  background: rgba(220, 60, 60, 0.2);"
            "  border-color: rgba(239, 83, 80, 0.45);"
            "  color: #ffcdd2;"
            "}"
            "QPushButton:hover {"
            "  background: rgba(220, 60, 60, 0.38);"
            "  color: white;"
            "}"
        )
    btn.setStyleSheet(style)
    return btn


def _pill_control(
    icon: str,
    caption: str,
    *,
    danger: bool = False,
) -> tuple[QWidget, QPushButton, QLabel]:
    """Icon button with visible caption below (no tooltips — Wayland shows them as black boxes)."""
    wrap = QWidget()
    wrap.setObjectName("pillControl")
    wrap.setAutoFillBackground(False)
    wrap.setStyleSheet("background: transparent; border: none;")
    col = QVBoxLayout(wrap)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(6)
    btn = _pill_button(icon, danger=danger)
    label = QLabel(caption)
    label.setObjectName("pillCaption")
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    label.setStyleSheet(
        "QLabel#pillCaption {"
        "  color: rgba(255, 255, 255, 0.55);"
        "  font-size: 11px;"
        "  font-weight: 500;"
        "  background: transparent;"
        "  border: none;"
        "}"
    )
    col.addWidget(btn, alignment=Qt.AlignmentFlag.AlignHCenter)
    col.addWidget(label)
    return wrap, btn, label


class VoiceOverlayStudio(VoiceOverlayBase):
    """Interface 2 — large voice window with central orb and stop / mute controls."""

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
        self._mic_muted = False
        self._drag_pos: QPoint | None = None
        self._user_positioned = False

        w, h, orb = studio_metrics(app_config)
        self.setFixedSize(w, h)

        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        if is_wayland():
            flags |= Qt.WindowType.Window
        else:
            flags |= Qt.WindowType.Tool
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        if app_config.always_on_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._panel = StudioPanel(self)
        self._panel.setMinimumSize(w, h)
        root = QVBoxLayout(self._panel)
        root.setContentsMargins(20, 16, 20, 24)
        root.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.btn_quit = _chrome_button("✕", danger=True)
        self.btn_tray = _chrome_button("−")
        top.addWidget(self.btn_quit)
        top.addWidget(self.btn_tray)
        top.addStretch(1)
        self.btn_settings = _chrome_button("⚙")
        self.btn_settings.setStyleSheet(
            "QPushButton { background: transparent; color: rgba(255,255,255,0.55);"
            " border: none; font-size: 16px; }"
            "QPushButton:hover { color: white; background: rgba(255,255,255,0.08); }"
        )
        top.addWidget(self.btn_settings)
        root.addLayout(top)

        center = QVBoxLayout()
        center.setSpacing(12)
        center.addStretch(1)
        self.waveform = VoiceOrbWidget(orb, level_monitor)
        self._orb_fx = QGraphicsOpacityEffect(self.waveform)
        self.waveform.setGraphicsEffect(self._orb_fx)
        self._orb_fx.setOpacity(1.0)
        center.addWidget(self.waveform, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            "color: rgba(255,255,255,0.88); font-size: 17px; font-weight: 500;"
        )
        status_font = QFont()
        status_font.setPointSize(14)
        self.status_label.setFont(status_font)
        self.mute_banner = QLabel("")
        self.mute_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mute_banner.setStyleSheet(
            "color: #ff8a80; font-size: 12px; font-weight: 600;"
        )
        self.mute_banner.hide()
        center.addWidget(self.status_label)
        center.addWidget(self.mute_banner)
        center.addStretch(1)
        root.addLayout(center, stretch=1)

        pill = QWidget()
        pill.setObjectName("pillBar")
        pill.setStyleSheet(
            "QWidget#pillBar {"
            "  background: rgba(12, 14, 24, 0.92);"
            "  border: 1px solid rgba(255, 255, 255, 0.12);"
            "  border-radius: 32px;"
            "}"
            "QWidget#pillBar QWidget#pillControl {"
            "  background: transparent;"
            "  border: none;"
            "}"
        )
        pill_layout = QHBoxLayout(pill)
        pill_layout.setContentsMargins(14, 10, 14, 10)
        pill_layout.setSpacing(16)

        stop_wrap, self.btn_stop, self._stop_caption = _pill_control(
            "⏹",
            self._strings.get("label_stop", "Stop"),
            danger=True,
        )
        mute_wrap, self.btn_mute, self._mute_caption = _pill_control(
            "🎤",
            self._strings.get("label_mute", "Mute"),
        )
        pill_layout.addWidget(stop_wrap)
        pill_layout.addWidget(mute_wrap)
        root.addWidget(pill, alignment=Qt.AlignmentFlag.AlignHCenter)

        outer.addWidget(self._panel, stretch=1)

        self.btn_quit.clicked.connect(self.quit_app.emit)
        self.btn_tray.clicked.connect(self.hide_to_tray_requested.emit)
        self.btn_settings.clicked.connect(self.open_settings.emit)
        self.btn_stop.clicked.connect(self._on_stop_clicked)
        self.btn_mute.clicked.connect(self._toggle_mute)

        for btn in (
            self.btn_quit,
            self.btn_tray,
            self.btn_settings,
            self.btn_stop,
            self.btn_mute,
        ):
            _disable_tooltips(btn)

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.set_mic_muted(False)
        self.set_overlay_state(self._state)

    def _on_stop_clicked(self) -> None:
        logger.info("Stop control pressed")
        self.stop_session_requested.emit()

    def _toggle_mute(self) -> None:
        self.mic_mute_toggled.emit(not self._mic_muted)

    def set_mic_muted(self, muted: bool) -> None:
        self._mic_muted = muted
        self._panel.set_mic_muted(muted)
        self._orb_fx.setOpacity(0.42 if muted else 1.0)
        if muted:
            self.btn_mute.setText("🔇")
            self.btn_mute.setStyleSheet(
                "QPushButton {"
                "  background: rgba(198, 40, 40, 0.85);"
                "  color: white;"
                "  border: 2px solid #ff8a80;"
                "  border-radius: 26px;"
                "  font-size: 22px;"
                "}"
                "QPushButton:hover { background: rgba(229, 57, 53, 0.95); }"
            )
            self.mute_banner.setText(self._strings.get("mic_muted_label", "Microphone muted"))
            self.mute_banner.show()
            self._mute_caption.setText(self._strings.get("label_unmute", "Unmute"))
        else:
            self.btn_mute.setText("🎤")
            self._mute_caption.setText(self._strings.get("label_mute", "Mute"))
            self.btn_mute.setStyleSheet(
                "QPushButton {"
                "  background: rgba(255,255,255,0.07);"
                "  color: rgba(255,255,255,0.92);"
                "  border: 1px solid rgba(255,255,255,0.14);"
                "  border-radius: 26px;"
                "  font-size: 20px;"
                "}"
                "QPushButton:hover { background: rgba(255,255,255,0.14); }"
            )
            self.mute_banner.hide()

    def set_overlay_state(self, state, message: str | None = None) -> None:
        self._state = state
        key = _state_key(state)
        self._panel.set_state(state)
        self.waveform.set_state(state)
        labels = {
            "idle": self._strings.get("wake_word_idle", "Ready"),
            "listening": self._strings["listening"],
            "processing": self._strings["thinking"],
            "speaking": self._strings["speaking"],
        }
        self.status_label.setText(message or labels.get(key, ""))
        self.setWindowTitle(f"Cursor Voice — {self.status_label.text()[:40]}")

    def hide_to_tray(self) -> None:
        self.hide()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._place_if_default()

    def present(self) -> None:
        self.setWindowOpacity(1.0)
        self._place_if_default()
        self.show()
        self.raise_()
        self.activateWindow()
        if not self._user_positioned:
            QTimer.singleShot(50, self._place_if_default)
        logger.info(
            "Studio overlay shown (%dx%d) at %d,%d",
            self.width(),
            self.height(),
            self.x(),
            self.y(),
        )

    def show_from_tray(self) -> None:
        self.present()

    def update_hotkey_hint(self, hotkey: str) -> None:
        pass

    def resize_overlay(self, size: int) -> None:
        self.app_config.overlay_size = size
        w, h, orb = studio_metrics(self.app_config)
        self.setFixedSize(w, h)
        self._panel.setMinimumSize(w, h)
        self.waveform.setFixedSize(orb + 8, orb + 8)
        self.waveform._diameter = orb

    def set_locale(self, locale: str) -> None:
        self._locale = locale
        self._strings = ui_strings(locale)
        self._stop_caption.setText(self._strings.get("label_stop", "Stop"))
        self._mute_caption.setText(
            self._strings.get("label_unmute", "Unmute")
            if self._mic_muted
            else self._strings.get("label_mute", "Mute")
        )
        self.set_mic_muted(self._mic_muted)
        self.set_overlay_state(self._state)

    def _show_context_menu(self, pos) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #1a1a24; color: #eee; border: 1px solid #333; }"
            "QMenu::item:selected { background: #3d5afe; }"
        )
        menu.addAction(self._strings["menu_listen"], self.activated.emit)
        menu.addAction(self._strings.get("menu_tray", "Hide to tray"), self.hide_to_tray_requested.emit)
        menu.addAction(self._strings.get("menu_terminal", "Terminal"), self.open_terminal.emit)
        menu.addAction(self._strings["menu_settings"], self.open_settings.emit)
        menu.addSeparator()
        menu.addAction(self._strings["menu_quit"], self.quit_app.emit)
        menu.exec(self.mapToGlobal(pos))

    def _place_if_default(self) -> None:
        if self._user_positioned:
            return
        self._place_center()

    def _place_center(self) -> None:
        screens = QApplication.screens()
        screen = QApplication.primaryScreen() or (screens[0] if screens else None)
        if screen is None:
            self.move(200, 200)
            return
        geo = screen.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + (geo.height() - self.height()) // 2
        self.move(x, y)

    def _allow_window_drag(self, pos: QPoint) -> bool:
        """Drag from most of the window; keep pill controls and top chrome clickable."""
        y, x = pos.y(), pos.x()
        if y >= self.height() - 110:
            return False
        if y <= 52 and x <= 88:
            return False
        if y <= 52 and x >= self.width() - 48:
            return False
        return True

    def _begin_window_drag(self, event) -> bool:
        handle = self.windowHandle()
        if handle is not None:
            if handle.startSystemMove():
                self._user_positioned = True
                event.accept()
                return True
        return False

    def mousePressEvent(self, event) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._allow_window_drag(event.position().toPoint())
        ):
            if self._begin_window_drag(event):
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
        if self._drag_pos is not None:
            self._drag_pos = None
            event.accept()
            return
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
        elif event.key() == Qt.Key.Key_Space and not self._mic_muted:
            self.activated.emit()
        super().keyPressEvent(event)
