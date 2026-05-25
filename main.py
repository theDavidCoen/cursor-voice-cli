#!/usr/bin/env python3
"""
Cursor Voice CLI — voice overlay for interactive Cursor Agent in a terminal.

Launch → opens a terminal with `agent`. Speak → text appears there. Replies are read aloud.
"""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QScreen
from PyQt6.QtWidgets import QApplication, QMessageBox

from audio_handler import AudioHandler, AudioLevelMonitor
from cli_runner import CLIError, run_agent
from config import Settings, load_settings, log_file_path
from gui import OverlayState, create_voice_overlay
from tray import AppTrayIcon
from hotkey import HotkeyListener, hotkey_display
from i18n import ui_strings
from ipc import ActivationServer, compositor_bind_hint, is_wayland
from settings_ui import SettingsDashboard
from stt_handler import STTError, transcribe
from terminal_session import TerminalAgentSession, TerminalError, run_agent_terminal
from text_for_speech import prepare_text_for_speech
from tts_handler import TTSError, synthesize, truncate_for_speech
from voice_commands import is_stop_phrase, prepare_agent_prompt
from wake_listener import WakeWordListener

logger = logging.getLogger(__name__)


class VoicePipelineWorker(QThread):
    """Listen → STT → agent (terminal or headless) → TTS, with barge-in."""

    state_changed = pyqtSignal(object, str)
    error_occurred = pyqtSignal(str)
    finished_ok = pyqtSignal()

    def __init__(
        self,
        settings: Settings,
        audio: AudioHandler,
        terminal: TerminalAgentSession | None = None,
        has_session: bool = False,
        initial_prompt: str | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.audio = audio
        self.terminal = terminal
        self.has_session = has_session
        self._initial_prompt = (initial_prompt or "").strip() or None
        self._stop = threading.Event()
        self.ended_with_stop_phrase = False

    def request_stop(self) -> None:
        self._stop.set()

    def _text(self, key: str) -> str:
        return ui_strings(self.settings.app.locale).get(key, key)

    def run(self) -> None:
        tmp_audio: Path | None = None
        pending_prompt = self._initial_prompt
        try:
            while not self._stop.is_set():
                outcome, tmp_audio = self._run_one_turn(tmp_audio, pending_prompt=pending_prompt)
                pending_prompt = None
                if outcome == "exit":
                    break
                if outcome == "barge_in":
                    continue
                if outcome == "done" and self.settings.conversation.continuous:
                    continue
                if outcome == "done":
                    break
        except Exception as exc:
            logger.exception("Pipeline error")
            self._fail_with_voice(f"Unexpected error: {exc}")
        finally:
            if tmp_audio is not None:
                tmp_audio.unlink(missing_ok=True)
            self.finished_ok.emit()

    def _maybe_interrupt_agent(self) -> None:
        if self.terminal:
            self.terminal.interrupt_agent()

    def _monitor_stop_while_busy(self, done: threading.Event) -> None:
        """Listen for stop phrase while the agent is working."""
        def should_abort() -> bool:
            return (
                done.is_set()
                or self._stop.is_set()
                or self.audio.mic_muted
            )

        while not should_abort():
            audio_data = self.audio.record_until_silence(
                self._stop,
                abort_if=should_abort,
            )
            if should_abort() or audio_data.size == 0:
                return
            try:
                text = transcribe(
                    audio_data,
                    self.settings.audio.sample_rate,
                    self.settings.stt,
                )
            except STTError:
                continue
            if is_stop_phrase(text, self.settings.conversation.stop_phrases):
                logger.info("Stop phrase during agent — cancelling turn")
                self.ended_with_stop_phrase = True
                self._stop.set()
                self.audio.interrupt_playback()
                if self.terminal:
                    self.terminal.cancel_current_turn()
                return

    def _run_agent_with_stop_monitor(self, prompt: str):
        done = threading.Event()
        monitor = threading.Thread(
            target=self._monitor_stop_while_busy,
            args=(done,),
            name="stop-monitor",
            daemon=True,
        )
        monitor.start()
        try:
            if self.settings.cursor.mode == "terminal" and self.terminal:
                return run_agent_terminal(
                    prompt,
                    self.settings.cursor,
                    self.terminal,
                    stop_event=self._stop,
                )
            return run_agent(
                prompt,
                self.settings.cursor,
                has_session=self.has_session,
            )
        finally:
            done.set()
            monitor.join(timeout=2.0)

    def _run_one_turn(
        self,
        tmp_audio: Path | None,
        *,
        pending_prompt: str | None = None,
    ) -> tuple[str, Path | None]:
        if tmp_audio is not None:
            tmp_audio.unlink(missing_ok=True)
            tmp_audio = None

        if pending_prompt:
            prompt = pending_prompt.strip()
            self.state_changed.emit(OverlayState.PROCESSING, self._text("transcribing"))
        else:
            self.state_changed.emit(OverlayState.LISTENING, self._text("listening"))
            audio_data = self.audio.record_until_silence(
                self._stop,
                abort_if=lambda: self.audio.mic_muted,
            )
            if self._stop.is_set() or self.audio.mic_muted:
                return "exit", None
            if audio_data.size == 0:
                return "done", None

            self.state_changed.emit(OverlayState.PROCESSING, self._text("transcribing"))
            self.audio.animate_idle_pulse()
            try:
                prompt = transcribe(
                    audio_data,
                    self.settings.audio.sample_rate,
                    self.settings.stt,
                )
            except STTError as exc:
                self._fail_with_voice(str(exc))
                return "exit", None

        if is_stop_phrase(prompt, self.settings.conversation.stop_phrases):
            logger.info("Stop phrase — ending voice session without agent")
            self.ended_with_stop_phrase = True
            self.audio.interrupt_playback()
            if self.terminal:
                self.terminal.cancel_current_turn()
            return "exit", None

        agent_prompt = prepare_agent_prompt(
            prompt,
            self.settings.conversation.wake_words,
        )
        if not agent_prompt:
            logger.info("Wake-only utterance during session — listening again")
            return "done", None
        prompt = agent_prompt

        self.state_changed.emit(OverlayState.PROCESSING, self._text("agent"))
        try:
            result = self._run_agent_with_stop_monitor(prompt)
            if self.ended_with_stop_phrase:
                return "exit", None
            reply = result.stdout
            self.has_session = True
        except (CLIError, TerminalError) as exc:
            if self.ended_with_stop_phrase:
                return "exit", None
            self._fail_with_voice(getattr(exc, "user_message", str(exc)))
            return "exit", None

        speech_text = truncate_for_speech(prepare_text_for_speech(reply))
        self.state_changed.emit(OverlayState.PROCESSING, self._text("synthesizing"))

        try:
            tmp_audio = synthesize(speech_text, self.settings.tts)
        except TTSError as exc:
            self.error_occurred.emit(str(exc))
            return "exit", None

        self.state_changed.emit(OverlayState.SPEAKING, self._text("speaking"))
        completed = self.audio.play_file_with_levels(tmp_audio, self._stop, barge_in=True)

        if not completed and not self._stop.is_set():
            logger.info("Barge-in — listening again")
            self.state_changed.emit(OverlayState.LISTENING, self._text("interrupted"))
            return "barge_in", tmp_audio

        if not completed and self.ended_with_stop_phrase:
            return "exit", tmp_audio

        return "done", None

    def _fail_with_voice(self, message: str) -> None:
        logger.warning("Voice session error: %s", message)
        self.error_occurred.emit(message)
        tmp: Path | None = None
        try:
            self.state_changed.emit(OverlayState.SPEAKING, "Error")
            tmp = synthesize(message[:500], self.settings.tts)
            self.audio.play_file_with_levels(tmp, self._stop, barge_in=True)
        except Exception:
            logger.exception("Could not speak error message")
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)


class Controller(QObject):
    """Coordinates overlay, terminal agent session, hotkey, and voice pipeline."""

    terminal_failed = pyqtSignal(str)

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.level_monitor = AudioLevelMonitor()
        self.audio = AudioHandler(settings.audio, self.level_monitor)
        self.overlay = create_voice_overlay(
            settings.app, self.level_monitor, settings.app.locale
        )
        self.hotkey = HotkeyListener(settings.app.hotkey)
        self.ipc = ActivationServer()
        self.terminal: TerminalAgentSession | None = None
        if settings.cursor.mode == "terminal":
            self.terminal = TerminalAgentSession(settings.cursor)

        self._worker: VoicePipelineWorker | None = None
        self._wake_listener: WakeWordListener | None = None
        self._busy = False
        self._has_agent_session = False
        self._armed_until = 0.0

        self._wire_overlay()
        self.tray = AppTrayIcon(self.overlay, ui_strings(settings.app.locale))
        self.tray.listen_requested.connect(self._on_hotkey)
        self.tray.settings_requested.connect(self.open_settings_dashboard)
        self.tray.terminal_requested.connect(self.open_terminal_window)
        self.tray.quit_requested.connect(self._quit_app)
        if not self.tray.is_available():
            logger.warning("System tray not available on this desktop")
        self.hotkey.triggered.connect(self._on_hotkey)
        self.hotkey.failed.connect(self._on_hotkey_failed)
        self.hotkey.wayland_mode.connect(self._on_wayland_mode)
        self.ipc.activated.connect(self._on_hotkey)
        self.ipc.quit_requested.connect(self._quit_app)
        self.terminal_failed.connect(self._on_terminal_failed)
        self._settings_window: SettingsDashboard | None = None
        self._terminal_watchdog: QTimer | None = None
        if self.terminal:
            self.terminal.set_main_thread_scheduler(
                lambda fn: QTimer.singleShot(0, fn)
            )
            self._terminal_watchdog = QTimer(self)
            self._terminal_watchdog.setInterval(2000)
            self._terminal_watchdog.timeout.connect(self._on_terminal_watchdog)

    def _ui_matches_overlay(self, overlay_ui: str) -> bool:
        from gui_studio import VoiceOverlayStudio

        want_studio = str(overlay_ui).strip().lower() in (
            "2",
            "studio",
            "interface_2",
            "interface2",
        )
        return isinstance(self.overlay, VoiceOverlayStudio) == want_studio

    def _wire_overlay(self) -> None:
        self.overlay.activated.connect(self._on_overlay_activate)
        self.overlay.open_settings.connect(self.open_settings_dashboard)
        self.overlay.open_terminal.connect(self.open_terminal_window)
        self.overlay.quit_app.connect(self._quit_app)
        self.overlay.hide_to_tray_requested.connect(self._hide_overlay_to_tray)
        self.overlay.stop_session_requested.connect(self.stop_voice_session)
        self.overlay.mic_mute_toggled.connect(self._on_mic_mute_toggled)

    def _on_mic_mute_toggled(self, muted: bool) -> None:
        self.audio.set_mic_muted(muted)
        self.overlay.set_mic_muted(muted)
        if muted:
            self.audio.interrupt_playback()
            self._stop_wake_listener()
            if self._busy:
                self.stop_voice_session()
            else:
                self._set_idle_overlay()
        elif self.settings.conversation.wake_word_enabled and not self._busy:
            self._restart_wake_listener()

    def _on_terminal_failed(self, message: str) -> None:
        logger.error("Terminal start failed: %s", message)
        QMessageBox.warning(self.overlay, "Terminal", message)

    def _on_terminal_watchdog(self) -> None:
        """Reopen the agent terminal if the user closed the window but the app is still running."""
        if not self.terminal:
            return
        try:
            if not self.terminal.has_attached_terminal():
                self.terminal.ensure_terminal_attached()
        except TerminalError as exc:
            logger.warning("Terminal watchdog: %s", exc)

    def _start_terminal_background(self) -> None:
        if not self.terminal:
            return

        def _run() -> None:
            try:
                self.terminal.start()
                logger.info("Cursor Agent terminal session ready")
            except TerminalError as exc:
                self.terminal_failed.emit(exc.user_message)

        threading.Thread(target=_run, name="terminal-start", daemon=True).start()

    def start(self) -> None:
        # UI first — never block the Qt event loop on tmux/agent startup.
        self._set_idle_overlay()
        self.overlay.update_hotkey_hint(self.settings.app.hotkey)
        self.tray.start()
        self.tray.set_tooltip(self._text("wake_word_idle"))
        self.ipc.start()
        self.hotkey.start()

        if self.settings.conversation.wake_word_enabled:
            self._start_wake_listener()
        elif self.settings.conversation.auto_start:
            QTimer.singleShot(300, self.start_voice_session)

        QTimer.singleShot(0, self.overlay.present)
        QTimer.singleShot(100, self._start_terminal_background)
        if self._terminal_watchdog is not None:
            self._terminal_watchdog.start()

        if is_wayland():
            logger.info("Wayland: bind compositor key to cursor-voice-cli-trigger")
        else:
            logger.info("Cursor Voice CLI ready. Hotkey: %s", self.settings.app.hotkey)

    def _set_idle_overlay(self) -> None:
        if self.settings.conversation.wake_word_enabled:
            self.overlay.set_overlay_state(OverlayState.IDLE, self._text("wake_word_idle"))
        elif self.terminal:
            self.overlay.set_overlay_state(OverlayState.IDLE, self._text("conversation_ready"))
        else:
            self.overlay.set_overlay_state(OverlayState.IDLE, self._text("conversation_ready"))

    def _is_voice_session_active(self) -> bool:
        return self._busy

    def _is_armed(self) -> bool:
        return time.monotonic() < self._armed_until

    def _arm_listening(self, seconds: float = 15.0) -> None:
        self._armed_until = time.monotonic() + seconds
        if not self._busy:
            self.overlay.set_overlay_state(
                OverlayState.LISTENING,
                self._text("armed_listening"),
            )

    def _disarm(self) -> None:
        self._armed_until = 0.0

    def _restart_wake_listener(self) -> None:
        if not self.settings.conversation.wake_word_enabled or self._busy:
            return
        self._pause_wake_listener()
        self._wake_listener = WakeWordListener(
            self.settings,
            self.audio,
            self._is_voice_session_active,
            self._is_armed,
        )
        self._wake_listener.wake_detected.connect(self._on_wake_word)
        self._wake_listener.armed.connect(self._on_wake_armed)
        self._wake_listener.state_changed.connect(self._on_wake_state)
        self._wake_listener.wake_missed.connect(self._on_wake_missed)
        self._wake_listener.start()
        logger.info("Wake-word listener (re)started")

    def _start_wake_listener(self) -> None:
        self._restart_wake_listener()

    def _pause_wake_listener(self) -> None:
        """Release the microphone before a voice session starts."""
        if self._wake_listener and self._wake_listener.isRunning():
            self._wake_listener.request_stop()
            if not self._wake_listener.wait(4000):
                logger.warning("Wake listener did not stop within 4s")
        self._wake_listener = None

    def _stop_wake_listener(self) -> None:
        self._pause_wake_listener()

    def _on_wake_word(self, command: str) -> None:
        if self._busy:
            return
        command = command.strip()
        if not command:
            return
        self._disarm()
        self.start_voice_session(initial_prompt=command)

    def _on_wake_armed(self) -> None:
        if not self._busy:
            self._arm_listening()

    def _on_wake_missed(self, _heard: str) -> None:
        if not self._busy:
            self.overlay.set_overlay_state(OverlayState.IDLE, self._text("wake_word_missed"))

    def _on_wake_state(self, state: OverlayState, message: str) -> None:
        if not self._busy:
            self.overlay.set_overlay_state(state, message)

    def _text(self, key: str) -> str:
        return ui_strings(self.settings.app.locale).get(key, key)

    def _on_overlay_activate(self) -> None:
        if self._busy:
            if self.audio.is_speaking:
                self.audio.interrupt_playback()
            return
        self.start_voice_session()

    def _on_hotkey(self) -> None:
        if self._busy:
            if self.audio.is_speaking:
                self.audio.interrupt_playback()
            else:
                self.stop_voice_session()
            return
        self.start_voice_session()

    def stop_voice_session(self) -> None:
        self.audio.interrupt_playback()
        if self._worker and self._worker.isRunning():
            self._worker.request_stop()
        if self.terminal:
            self.terminal.cancel_current_turn()
        self._busy = False
        self._disarm()
        self.overlay.set_overlay_state(
            OverlayState.IDLE,
            self._text("stopped"),
        )
        self._restart_wake_listener()

    def _set_stopped_overlay(self) -> None:
        self._set_idle_overlay()

    def open_terminal_window(self) -> None:
        if not self.terminal:
            QMessageBox.information(
                self.overlay,
                "Terminal",
                "Terminal mode is disabled.",
            )
            return
        try:
            self.terminal.ensure_terminal_attached(user_requested=True)
        except TerminalError as exc:
            QMessageBox.warning(self.overlay, "Terminal", exc.user_message)

    def open_settings_dashboard(self) -> None:
        if self._settings_window is not None:
            try:
                self._settings_window.settings_applied.disconnect(self.apply_settings)
            except TypeError:
                pass
            self._settings_window.close()
            self._settings_window.deleteLater()
            self._settings_window = None
        # Fresh dialog so UI strings match settings.app.locale.
        self._settings_window = SettingsDashboard(self.settings, parent=None)
        self._settings_window.settings_applied.connect(self.apply_settings)
        self._position_settings_window()
        self._settings_window.show()
        self._settings_window.raise_()
        self._settings_window.activateWindow()

    def _position_settings_window(self) -> None:
        if self._settings_window is None:
            return
        dlg = self._settings_window
        anchor = self.overlay.frameGeometry().center()
        screen: QScreen | None = QApplication.screenAt(anchor)
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        w, h = dlg.width(), dlg.height()
        x = anchor.x() - w // 2
        y = anchor.y() - h // 2
        x = max(avail.x(), min(x, avail.x() + avail.width() - w))
        y = max(avail.y(), min(y, avail.y() + avail.height() - h))
        dlg.move(x, y)

    def apply_settings(self, settings: Settings) -> None:
        need_ui_swap = not self._ui_matches_overlay(settings.app.overlay_ui)
        self.settings = settings
        self._has_agent_session = False
        self.audio.config = settings.audio
        if need_ui_swap:
            logger.info(
                "Switching overlay UI to %s",
                settings.app.overlay_ui,
            )
            self._replace_overlay(settings)
        else:
            self.overlay.set_locale(settings.app.locale)
            self.overlay.update_hotkey_hint(settings.app.hotkey)
            self.overlay.resize_overlay(settings.app.overlay_size)
        self.tray.set_strings(ui_strings(settings.app.locale))
        self.hotkey.stop()
        self.hotkey = HotkeyListener(settings.app.hotkey)
        self.hotkey.triggered.connect(self._on_hotkey)
        self.hotkey.failed.connect(self._on_hotkey_failed)
        self.hotkey.wayland_mode.connect(self._on_wayland_mode)
        self.hotkey.start()
        self._stop_wake_listener()
        if settings.conversation.wake_word_enabled:
            self._start_wake_listener()
        elif not self._busy:
            self._set_idle_overlay()
        if is_wayland():
            self._on_wayland_mode(compositor_bind_hint(hotkey_display(settings.app.hotkey)))
        logger.info("Settings applied")

    def _replace_overlay(self, settings: Settings) -> None:
        pos = self.overlay.pos()
        old_overlay = self.overlay
        old_overlay.hide()
        self.overlay = create_voice_overlay(
            settings.app, self.level_monitor, settings.app.locale
        )
        self._wire_overlay()
        self.tray.set_overlay(self.overlay)
        self.overlay.set_mic_muted(self.audio.mic_muted)
        self.overlay.set_locale(settings.app.locale)
        self.overlay.update_hotkey_hint(settings.app.hotkey)
        self._set_idle_overlay()
        self.overlay.move(pos)
        self.overlay.present()
        old_overlay.deleteLater()
        if self._settings_window is not None and self._settings_window.isVisible():
            self._position_settings_window()

    def _quit_app(self) -> None:
        QApplication.instance().quit()

    def start_voice_session(self, initial_prompt: str | None = None) -> None:
        if self._busy:
            return
        if self._worker and self._worker.isRunning():
            return

        self._pause_wake_listener()
        self._disarm()
        if self.terminal:
            try:
                self.terminal.ensure_terminal_attached()
            except TerminalError as exc:
                logger.warning("Could not reopen terminal before voice session: %s", exc)
        self._busy = True
        self.overlay.set_overlay_state(OverlayState.LISTENING, self._text("conversation_on"))
        self._worker = VoicePipelineWorker(
            self.settings,
            self.audio,
            terminal=self.terminal,
            has_session=self._has_agent_session,
            initial_prompt=initial_prompt,
        )
        self._worker.state_changed.connect(self._on_state)
        self._worker.error_occurred.connect(self._on_error)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.start()

    def _hide_overlay_to_tray(self) -> None:
        self.tray.hide_overlay()
        self.tray.set_tooltip(self._text("wake_word_idle"))

    def _on_state(self, state: OverlayState, message: str) -> None:
        self.overlay.set_overlay_state(state, message)
        self.tray.set_tooltip(message or self._text("conversation_on"))

    def _on_error(self, message: str) -> None:
        self.overlay.set_overlay_state(OverlayState.PROCESSING, message[:40])

    def _on_finished(self) -> None:
        if self._worker and self._worker.has_session:
            self._has_agent_session = True
        self._busy = False
        self._set_idle_overlay()
        self._restart_wake_listener()

    def _on_hotkey_failed(self, message: str) -> None:
        QMessageBox.warning(
            self.overlay,
            "Hotkey unavailable",
            message + "\n\nDouble-click the overlay or use cursor-voice-cli-trigger on Wayland.",
        )

    def _on_wayland_mode(self, hint: str) -> None:
        logger.info("Wayland hotkey setup:\n%s", hint)
        bind_file = Path.home() / ".config" / "cursor-voice-cli" / "wayland-hotkey.txt"
        bind_file.parent.mkdir(parents=True, exist_ok=True)
        bind_file.write_text(hint + "\n", encoding="utf-8")

    def shutdown(self) -> None:
        if self._terminal_watchdog is not None:
            self._terminal_watchdog.stop()
        self.stop_voice_session()
        self._stop_wake_listener()
        self.ipc.stop()
        self.hotkey.stop()
        self.tray.stop()
        if self._worker and self._worker.isRunning():
            self._worker.wait(3000)


def setup_logging(settings: Settings) -> None:
    log_path = log_file_path(settings)
    level = getattr(logging, settings.logging.level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(sys.stderr),
        ],
    )


def main() -> int:
    settings = load_settings()
    setup_logging(settings)

    app = QApplication(sys.argv)
    app.setApplicationName("Cursor Voice CLI")
    app.setQuitOnLastWindowClosed(False)

    try:
        import sounddevice  # noqa: F401
    except Exception as exc:
        QMessageBox.critical(
            None,
            "Audio unavailable",
            f"Could not load sounddevice/PortAudio:\n{exc}\n\n"
            "Install: sudo pacman -S portaudio",
        )
        return 1

    controller = Controller(settings)
    # Defer bootstrap until the event loop is running (fixes invisible overlay at 0,0).
    QTimer.singleShot(0, controller.start)

    exit_code = app.exec()
    controller.shutdown()
    return exit_code


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("--trigger", "trigger"):
        from ipc import send_activate

        raise SystemExit(0 if send_activate() else 1)
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)
