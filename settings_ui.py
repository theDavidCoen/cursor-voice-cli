"""Settings dashboard — studio voice UI styling."""

from __future__ import annotations

from copy import deepcopy

from PyQt6.QtCore import QPoint, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRegion,
)
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from config import Settings, save_local_settings
from i18n import PRESETS, apply_speech_preset, apply_ui_locale, settings_strings

STUDIO_SETTINGS_STYLE = """
QDialog {
    background: transparent;
}
QWidget {
    background: transparent;
    color: rgba(255, 255, 255, 0.88);
}
QLabel {
    background: transparent;
    color: rgba(255, 255, 255, 0.82);
}
QLabel#hintLabel {
    color: rgba(255, 255, 255, 0.42);
    font-size: 11px;
}
QLabel#titleLabel {
    color: rgba(255, 255, 255, 0.96);
    font-size: 20px;
    font-weight: 600;
}
QLabel#subtitleLabel {
    color: rgba(255, 255, 255, 0.48);
    font-size: 12px;
}
QTabWidget::pane {
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 14px;
    background: rgba(255, 255, 255, 0.04);
    padding: 12px;
    top: -1px;
}
QTabBar::tab {
    background: transparent;
    color: rgba(255, 255, 255, 0.48);
    padding: 9px 16px;
    margin-right: 4px;
    border-radius: 10px;
    font-weight: 500;
}
QTabBar::tab:selected {
    background: rgba(59, 130, 246, 0.22);
    color: #ffffff;
    border: 1px solid rgba(59, 130, 246, 0.42);
}
QTabBar::tab:hover:!selected {
    background: rgba(255, 255, 255, 0.06);
    color: rgba(255, 255, 255, 0.75);
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: rgba(255, 255, 255, 0.07);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 10px;
    padding: 8px 10px;
    color: rgba(255, 255, 255, 0.94);
    min-height: 20px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid rgba(59, 130, 246, 0.55);
    background: rgba(59, 130, 246, 0.1);
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background: #12162a;
    color: #eee;
    border: 1px solid rgba(255, 255, 255, 0.14);
    selection-background-color: #3b82f6;
    border-radius: 8px;
}
QCheckBox {
    color: rgba(255, 255, 255, 0.85);
    spacing: 8px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1px solid rgba(255, 255, 255, 0.2);
    background: rgba(255, 255, 255, 0.06);
}
QCheckBox::indicator:checked {
    background: #3b82f6;
    border-color: #60a5fa;
}
QPushButton#ghostButton {
    background: rgba(255, 255, 255, 0.07);
    color: rgba(255, 255, 255, 0.9);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 10px;
    padding: 8px 14px;
}
QPushButton#ghostButton:hover {
    background: rgba(255, 255, 255, 0.12);
}
QPushButton#primaryButton {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 #3b82f6, stop:1 #22d3ee
    );
    color: white;
    border: none;
    border-radius: 18px;
    padding: 10px 22px;
    font-weight: 600;
    min-width: 120px;
}
QPushButton#primaryButton:hover {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 #4f8ff7, stop:1 #3ddff0
    );
}
QPushButton#secondaryButton {
    background: transparent;
    color: rgba(255, 255, 255, 0.65);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 18px;
    padding: 10px 18px;
    min-width: 90px;
}
QPushButton#secondaryButton:hover {
    background: rgba(255, 255, 255, 0.06);
    color: rgba(255, 255, 255, 0.9);
}
"""


class SettingsDashboard(QDialog):
    """Tabbed settings window; saves to config.local.yaml on Apply."""

    _CORNER_RADIUS = 18.0

    settings_applied = pyqtSignal(object)  # Settings

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dialog_locale = settings.app.locale
        self._ui = settings_strings(self._dialog_locale)
        self._localized: list[tuple[QWidget, str]] = []
        self._drag_pos: QPoint | None = None
        self._settings = settings
        self.setMinimumSize(560, 520)
        self.resize(580, 540)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(STUDIO_SETTINGS_STYLE)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        self._title_label = QLabel()
        self._title_label.setObjectName("titleLabel")
        self._subtitle_label = QLabel()
        self._subtitle_label.setObjectName("subtitleLabel")
        root.addWidget(self._title_label)
        root.addWidget(self._subtitle_label)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._build_general_tab(), "")
        self._tabs.addTab(self._build_audio_tab(), "")
        self._tabs.addTab(self._build_speech_tab(), "")
        self._tabs.addTab(self._build_cursor_tab(), "")
        root.addWidget(self._tabs, stretch=1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        self._save_btn = buttons.button(QDialogButtonBox.StandardButton.Save)
        self._cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        self._save_btn.setObjectName("primaryButton")
        self._cancel_btn.setObjectName("secondaryButton")
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._track(self._save_btn, "save")
        self._track(self._cancel_btn, "cancel")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self._apply_ui_texts()
        self._populate_fields()
        self._apply_rounded_mask()

    def _t(self, key: str, default: str = "") -> str:
        return self._ui.get(key, default or key)

    def _track(self, widget: QWidget, key: str) -> None:
        self._localized.append((widget, key))

    def _form_label(self, form: QFormLayout, key: str, field: QWidget) -> None:
        label = QLabel(self._t(key))
        form.addRow(label, field)
        self._localized.append((label, key))

    def _apply_ui_texts(self) -> None:
        self._title_label.setText(self._t("title"))
        self._subtitle_label.setText(self._t("subtitle"))
        self.setWindowTitle(f"Cursor Voice — {self._t('title')}")
        self._tabs.setTabText(0, self._t("tab_general"))
        self._tabs.setTabText(1, self._t("tab_audio"))
        self._tabs.setTabText(2, self._t("tab_speech"))
        self._tabs.setTabText(3, self._t("tab_agent"))
        for widget, key in self._localized:
            text = self._t(key)
            if isinstance(widget, (QLabel, QCheckBox, QPushButton)):
                widget.setText(text)
        ui_idx = self.overlay_ui_combo.currentIndex()
        self.overlay_ui_combo.blockSignals(True)
        self.overlay_ui_combo.clear()
        self.overlay_ui_combo.addItem(self._t("interface_1"), "1")
        self.overlay_ui_combo.addItem(self._t("interface_2"), "2")
        if ui_idx >= 0:
            self.overlay_ui_combo.setCurrentIndex(ui_idx)
        self.overlay_ui_combo.blockSignals(False)
        mode_idx = self.cursor_mode.currentIndex()
        mode_data = self.cursor_mode.currentData()
        self.cursor_mode.blockSignals(True)
        self.cursor_mode.clear()
        self.cursor_mode.addItem(self._t("agent_mode_terminal"), "terminal")
        self.cursor_mode.addItem(self._t("agent_mode_headless"), "headless")
        if mode_data is not None:
            idx = self.cursor_mode.findData(mode_data)
            if idx >= 0:
                self.cursor_mode.setCurrentIndex(idx)
        elif mode_idx >= 0:
            self.cursor_mode.setCurrentIndex(min(mode_idx, self.cursor_mode.count() - 1))
        self.cursor_mode.blockSignals(False)
        self.stt_language.setPlaceholderText(self._t("stt_language_placeholder"))
        self.cursor_workspace.setPlaceholderText(self._t("workspace_placeholder"))
        for combo in (self.ui_locale_combo, self.speech_locale_combo):
            cur = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(self._t("lang_english"), "en")
            combo.addItem(self._t("lang_italian"), "it")
            idx = combo.findData(cur)
            if idx >= 0:
                combo.setCurrentIndex(idx)
            combo.blockSignals(False)
        if hasattr(self, "_hint_wayland"):
            self._hint_wayland.setText(self._t("hotkey_wayland_hint"))
        if hasattr(self, "_hint_openai"):
            self._hint_openai.setText(self._t("tts_openai_hint"))

    def _on_ui_locale_preview(self) -> None:
        code = self.ui_locale_combo.currentData()
        if not code or code == self._dialog_locale:
            return
        self._dialog_locale = code
        self._ui = settings_strings(code)
        self._apply_ui_texts()

    def _rounded_path(self) -> QPainterPath:
        path = QPainterPath()
        path.addRoundedRect(
            QRectF(self.rect()),
            self._CORNER_RADIUS,
            self._CORNER_RADIUS,
        )
        return path

    def _apply_rounded_mask(self) -> None:
        path = self._rounded_path()
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def _paint_card_background(self, painter: QPainter) -> None:
        path = self._rounded_path()
        h = self.height()
        w = self.width()

        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0, QColor(18, 22, 42))
        bg.setColorAt(0.45, QColor(10, 12, 24))
        bg.setColorAt(1, QColor(6, 8, 16))
        painter.fillPath(path, bg)

        glow = QLinearGradient(w * 0.2, 0, w * 0.8, h * 0.45)
        glow.setColorAt(0, QColor(56, 120, 255, 22))
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        painter.fillPath(path, glow)

        painter.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        painter.drawPath(path)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_card_background(painter)
        painter.end()
        super().paintEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_rounded_mask()

    def _form_tab(self) -> tuple[QWidget, QFormLayout]:
        w = QWidget()
        form = QFormLayout(w)
        form.setSpacing(12)
        form.setContentsMargins(8, 12, 8, 12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        return w, form

    def _hint(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("hintLabel")
        label.setWordWrap(True)
        return label

    def _build_general_tab(self) -> QWidget:
        w, form = self._form_tab()
        self.hotkey_edit = QLineEdit()
        self.hotkey_edit.setPlaceholderText("<super>+v")
        self._form_label(form, "hotkey", self.hotkey_edit)
        self._hint_wayland = self._hint("")
        form.addRow(self._hint_wayland)

        self.overlay_ui_combo = QComboBox()
        self._form_label(form, "interface", self.overlay_ui_combo)

        self.overlay_size_spin = QSpinBox()
        self.overlay_size_spin.setRange(64, 200)
        self._form_label(form, "orb_size", self.overlay_size_spin)

        self.always_on_top_cb = QCheckBox()
        self._track(self.always_on_top_cb, "always_on_top")
        form.addRow(self.always_on_top_cb)

        self.ui_locale_combo = QComboBox()
        self.ui_locale_combo.addItem(self._t("lang_english"), "en")
        self.ui_locale_combo.addItem(self._t("lang_italian"), "it")
        self.ui_locale_combo.currentIndexChanged.connect(self._on_ui_locale_preview)
        self._form_label(form, "ui_locale", self.ui_locale_combo)
        hint_ui = self._hint("")
        self._track(hint_ui, "ui_locale_hint")
        form.addRow(hint_ui)
        return w

    def _build_audio_tab(self) -> QWidget:
        w, form = self._form_tab()
        self.silence_spin = QDoubleSpinBox()
        self.silence_spin.setRange(0.4, 5.0)
        self.silence_spin.setSingleStep(0.1)
        self.silence_spin.setSuffix(" s")
        self._form_label(form, "silence", self.silence_spin)

        self.threshold_spin = QDoubleSpinBox()
        self.threshold_spin.setRange(0.001, 0.2)
        self.threshold_spin.setDecimals(4)
        self.threshold_spin.setSingleStep(0.001)
        self._form_label(form, "mic_sensitivity", self.threshold_spin)

        self.max_record_spin = QSpinBox()
        self.max_record_spin.setRange(5, 120)
        self.max_record_spin.setSuffix(" s")
        self._form_label(form, "max_record", self.max_record_spin)

        self.barge_in_cb = QCheckBox()
        self.barge_in_cb.setChecked(True)
        self._track(self.barge_in_cb, "barge_in")
        form.addRow(self.barge_in_cb)

        self.interrupt_threshold_spin = QDoubleSpinBox()
        self.interrupt_threshold_spin.setRange(0.01, 0.2)
        self.interrupt_threshold_spin.setDecimals(3)
        self.interrupt_threshold_spin.setSingleStep(0.005)
        self._form_label(form, "interrupt_sensitivity", self.interrupt_threshold_spin)
        return w

    def _build_speech_tab(self) -> QWidget:
        w, form = self._form_tab()

        self.speech_locale_combo = QComboBox()
        self.speech_locale_combo.addItem(self._t("lang_english"), "en")
        self.speech_locale_combo.addItem(self._t("lang_italian"), "it")
        self.speech_locale_combo.currentIndexChanged.connect(
            self._on_speech_locale_changed
        )
        self._form_label(form, "speech_locale", self.speech_locale_combo)
        hint_speech = self._hint("")
        self._track(hint_speech, "speech_locale_hint")
        form.addRow(hint_speech)

        self.stt_provider = QComboBox()
        self.stt_provider.addItems(["local", "openai"])
        self._form_label(form, "stt_provider", self.stt_provider)

        self.stt_model = QComboBox()
        self.stt_model.setEditable(True)
        for m in ("tiny", "base", "small", "medium"):
            self.stt_model.addItem(m)
        self._form_label(form, "whisper_model", self.stt_model)

        self.stt_language = QLineEdit()
        self._form_label(form, "stt_language", self.stt_language)

        self.tts_provider = QComboBox()
        self.tts_provider.addItems(["edge", "openai"])
        self._form_label(form, "tts_provider", self.tts_provider)

        self.tts_voice = QLineEdit()
        self.tts_voice.setPlaceholderText("en-US-AriaNeural")
        self._form_label(form, "tts_voice", self.tts_voice)

        self._hint_openai = self._hint("")
        form.addRow(self._hint_openai)
        return w

    def _build_cursor_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(8, 12, 8, 12)
        form = QFormLayout()
        form.setSpacing(12)

        self.cursor_binary = QLineEdit()
        self.cursor_binary.setPlaceholderText("agent")
        self._form_label(form, "agent_binary", self.cursor_binary)

        self.cursor_workspace = QLineEdit()
        self._browse_btn = QPushButton()
        self._browse_btn.setObjectName("ghostButton")
        self._browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._browse_btn.clicked.connect(self._browse_workspace)
        self._track(self._browse_btn, "browse")
        workspace_row = QHBoxLayout()
        workspace_row.setContentsMargins(0, 0, 0, 0)
        workspace_row.addWidget(self.cursor_workspace)
        workspace_row.addWidget(self._browse_btn)
        workspace_wrap = QWidget()
        workspace_wrap.setLayout(workspace_row)
        self._form_label(form, "workspace", workspace_wrap)

        self.cursor_continue = QCheckBox()
        self._track(self.cursor_continue, "cursor_continue")
        form.addRow(self.cursor_continue)

        self.cursor_mode = QComboBox()
        self._form_label(form, "agent_mode", self.cursor_mode)

        self.cursor_tmux = QLineEdit()
        self.cursor_tmux.setPlaceholderText("cursor-voice-cli")
        self._form_label(form, "tmux_session", self.cursor_tmux)

        self.terminal_emulator = QComboBox()
        self.terminal_emulator.addItem("gnome-terminal")
        self.terminal_emulator.setEnabled(False)
        self._form_label(form, "terminal_app", self.terminal_emulator)

        self.conversation_continuous = QCheckBox()
        self.conversation_continuous.setChecked(True)
        self._track(self.conversation_continuous, "conversation_continuous")
        form.addRow(self.conversation_continuous)

        self.cursor_timeout = QSpinBox()
        self.cursor_timeout.setRange(30, 1800)
        self.cursor_timeout.setSuffix(" s")
        self._form_label(form, "agent_timeout", self.cursor_timeout)

        layout.addLayout(form)
        layout.addStretch()
        return w

    def _on_speech_locale_changed(self) -> None:
        code = self.speech_locale_combo.currentData()
        if not code or code not in PRESETS:
            return
        preset = PRESETS[code]
        self.stt_language.setText(preset["stt_language"])
        if self.tts_provider.currentText() == "edge":
            self.tts_voice.setText(preset["edge_voice"])
        else:
            self.tts_voice.setText(preset["openai_voice"])

    def _browse_workspace(self) -> None:
        path = QFileDialog.getExistingDirectory(self, self._t("file_dialog_workspace"))
        if path:
            self.cursor_workspace.setText(path)

    def _populate_fields(self) -> None:
        s = self._settings
        self.hotkey_edit.setText(s.app.hotkey)
        idx_ui = self.overlay_ui_combo.findData(str(s.app.overlay_ui))
        if idx_ui >= 0:
            self.overlay_ui_combo.setCurrentIndex(idx_ui)
        self.overlay_size_spin.setValue(s.app.overlay_size)
        self.always_on_top_cb.setChecked(s.app.always_on_top)
        self.ui_locale_combo.blockSignals(True)
        idx = self.ui_locale_combo.findData(s.app.locale)
        if idx >= 0:
            self.ui_locale_combo.setCurrentIndex(idx)
        self.ui_locale_combo.blockSignals(False)
        self._dialog_locale = s.app.locale

        self.silence_spin.setValue(s.audio.silence_duration)
        self.threshold_spin.setValue(s.audio.speech_threshold)
        self.max_record_spin.setValue(int(s.audio.max_record_seconds))
        self.barge_in_cb.setChecked(s.audio.barge_in_enabled)
        self.interrupt_threshold_spin.setValue(s.audio.interrupt_speech_threshold)

        self.speech_locale_combo.blockSignals(True)
        idx_speech = self.speech_locale_combo.findData(s.app.speech_locale)
        if idx_speech >= 0:
            self.speech_locale_combo.setCurrentIndex(idx_speech)
        self.speech_locale_combo.blockSignals(False)

        idx = self.stt_provider.findText(s.stt.provider)
        if idx >= 0:
            self.stt_provider.setCurrentIndex(idx)
        self.stt_model.setCurrentText(s.stt.local_model)
        self.stt_language.setText(s.stt.language or "")

        idx = self.tts_provider.findText(s.tts.provider)
        if idx >= 0:
            self.tts_provider.setCurrentIndex(idx)
        voice = s.tts.edge_voice if s.tts.provider == "edge" else s.tts.openai_voice
        self.tts_voice.setText(voice)

        self.cursor_binary.setText(s.cursor.binary)
        self.cursor_workspace.setText(s.cursor.workspace or "")
        self.cursor_continue.setChecked(s.cursor.continue_session)
        idx = self.cursor_mode.findData(s.cursor.mode)
        if idx >= 0:
            self.cursor_mode.setCurrentIndex(idx)
        self.cursor_tmux.setText(s.cursor.tmux_session)
        idx = self.terminal_emulator.findText("gnome-terminal")
        if idx >= 0:
            self.terminal_emulator.setCurrentIndex(idx)
        self.conversation_continuous.setChecked(s.conversation.continuous)
        self.cursor_timeout.setValue(s.cursor.timeout_seconds)

    def _collect_settings(self) -> Settings:
        s = deepcopy(self._settings)
        s.app.hotkey = self.hotkey_edit.text().strip() or "<super>+v"
        s.app.overlay_ui = str(self.overlay_ui_combo.currentData() or "1")
        s.app.overlay_size = self.overlay_size_spin.value()
        s.app.always_on_top = self.always_on_top_cb.isChecked()
        ui_locale = self.ui_locale_combo.currentData() or "en"
        apply_ui_locale(s, ui_locale)
        speech_locale = self.speech_locale_combo.currentData() or "en"
        apply_speech_preset(s, speech_locale)

        s.audio.silence_duration = self.silence_spin.value()
        s.audio.speech_threshold = self.threshold_spin.value()
        s.audio.max_record_seconds = float(self.max_record_spin.value())
        s.audio.barge_in_enabled = self.barge_in_cb.isChecked()
        s.audio.interrupt_speech_threshold = self.interrupt_threshold_spin.value()

        s.stt.provider = self.stt_provider.currentText()
        s.stt.local_model = self.stt_model.currentText().strip() or "base"
        lang = self.stt_language.text().strip()
        if lang:
            s.stt.language = lang

        s.tts.provider = self.tts_provider.currentText()
        voice = self.tts_voice.text().strip()
        if s.tts.provider == "openai":
            s.tts.openai_voice = voice or "alloy"
        else:
            s.tts.edge_voice = voice or PRESETS[speech_locale]["edge_voice"]

        s.cursor.binary = self.cursor_binary.text().strip() or "agent"
        ws = self.cursor_workspace.text().strip()
        s.cursor.workspace = ws or None
        s.cursor.continue_session = self.cursor_continue.isChecked()
        s.cursor.mode = self.cursor_mode.currentData() or "terminal"
        s.cursor.tmux_session = self.cursor_tmux.text().strip() or "cursor-voice-cli"
        s.cursor.terminal_emulator = "gnome-terminal"
        s.conversation.continuous = self.conversation_continuous.isChecked()
        s.cursor.timeout_seconds = self.cursor_timeout.value()
        return s

    def _save(self) -> None:
        updated = self._collect_settings()
        save_local_settings(updated)
        self._settings = updated
        self.settings_applied.emit(updated)
        self.accept()

    def _can_drag_at(self, pos: QPoint) -> bool:
        child = self.childAt(pos)
        w = child
        interactive = (
            QPushButton,
            QLineEdit,
            QComboBox,
            QSpinBox,
            QDoubleSpinBox,
            QCheckBox,
            QTabBar,
            QAbstractSpinBox,
        )
        while w is not None and w is not self:
            if isinstance(w, interactive):
                return False
            w = w.parentWidget()
        return True

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._can_drag_at(
            event.position().toPoint()
        ):
            handle = self.windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
        super().mouseReleaseEvent(event)
