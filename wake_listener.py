"""Background wake-word listener (Hey Cursor / Computer)."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from PyQt6.QtCore import QThread, pyqtSignal

from audio_handler import AudioHandler
from config import Settings
from gui import OverlayState
from i18n import ui_strings
from stt_handler import STTError, transcribe
from voice_commands import is_stop_phrase, normalize_speech, parse_wake_utterance

logger = logging.getLogger(__name__)


class WakeWordListener(QThread):
    """Listen for wake phrases when no voice session is active."""

    wake_detected = pyqtSignal(str)
    armed = pyqtSignal()
    state_changed = pyqtSignal(object, str)
    wake_missed = pyqtSignal(str)

    def __init__(
        self,
        settings: Settings,
        audio: AudioHandler,
        is_session_active: Callable[[], bool],
        is_armed: Callable[[], bool],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.audio = audio
        self._is_session_active = is_session_active
        self._is_armed = is_armed
        self._stop = threading.Event()

    def request_stop(self) -> None:
        self._stop.set()

    def _text(self, key: str) -> str:
        return ui_strings(self.settings.app.locale).get(key, key)

    def run(self) -> None:
        conv = self.settings.conversation
        if not conv.wake_word_enabled:
            return

        logger.info("Wake-word listener started")
        while not self._stop.is_set():
            if self._is_session_active():
                time.sleep(0.15)
                continue
            if self.audio.mic_muted:
                time.sleep(0.2)
                continue

            if self._is_armed():
                idle_msg = self._text("armed_listening")
            else:
                idle_msg = self._text("wake_word_idle")
            self.state_changed.emit(OverlayState.IDLE, idle_msg)

            audio_data = self.audio.record_until_silence(
                self._stop,
                abort_if=lambda: (
                    self._is_session_active() or self.audio.mic_muted
                ),
            )
            if self._stop.is_set() or self._is_session_active():
                continue
            if audio_data.size == 0:
                continue

            try:
                text = transcribe(
                    audio_data,
                    self.settings.audio.sample_rate,
                    self.settings.stt,
                )
            except STTError as exc:
                logger.debug("Wake listener STT skip: %s", exc)
                continue

            if is_stop_phrase(text, conv.stop_phrases):
                logger.debug("Stop phrase while waiting for wake word")
                continue

            matched, command = parse_wake_utterance(text, conv.wake_words)
            if matched:
                if command:
                    logger.info("Wake + command (command=%r)", command[:80])
                    self.wake_detected.emit(command)
                    break
                logger.info("Wake word only — armed for follow-up")
                self.armed.emit()
                continue

            if self._is_armed():
                norm = normalize_speech(text)
                if len(norm) >= 3:
                    logger.info("Armed command: %r", text[:80])
                    self.wake_detected.emit(text.strip())
                    break
                continue

            norm = normalize_speech(text)
            if len(norm) >= 4:
                logger.info("Heard speech without wake word: %r", text[:80])
                self.wake_missed.emit(text[:80])

        logger.info("Wake-word listener stopped")
