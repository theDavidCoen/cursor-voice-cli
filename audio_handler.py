"""Microphone capture, voice-activity detection, and audio playback."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import sounddevice as sd

from config import AudioConfig

logger = logging.getLogger(__name__)


class AudioLevelMonitor:
    """Thread-safe RMS level for waveform visualization (0.0–1.0)."""

    def __init__(self) -> None:
        self._level = 0.0
        self._lock = threading.Lock()

    @property
    def level(self) -> float:
        with self._lock:
            return self._level

    def set(self, value: float) -> None:
        with self._lock:
            self._level = float(np.clip(value, 0.0, 1.0))

    def decay(self, factor: float = 0.85) -> None:
        with self._lock:
            self._level *= factor


class AudioHandler:
    """Record from the default microphone and play synthesized speech."""

    def __init__(self, config: AudioConfig, level_monitor: AudioLevelMonitor) -> None:
        self.config = config
        self.level_monitor = level_monitor
        self._chunks: list[np.ndarray] = []
        self._recording = False
        self._lock = threading.Lock()
        self._mic_lock = threading.Lock()
        self._speaking = False
        self._playback_interrupt = threading.Event()
        self._mic_muted = False
        self._mic_mute_lock = threading.Lock()

    @property
    def is_speaking(self) -> bool:
        return self._speaking

    @property
    def mic_muted(self) -> bool:
        with self._mic_mute_lock:
            return self._mic_muted

    def set_mic_muted(self, muted: bool) -> None:
        with self._mic_mute_lock:
            self._mic_muted = bool(muted)
        if muted:
            self._abort_active_recording()
            self.level_monitor.set(0.0)
        logger.info("Microphone %s", "muted" if muted else "unmuted")

    def _abort_active_recording(self) -> None:
        """Stop any in-progress capture immediately (mute / stop)."""
        self._recording = False
        with self._lock:
            self._chunks.clear()

    def interrupt_playback(self) -> None:
        """Stop TTS playback immediately (barge-in)."""
        self._playback_interrupt.set()

    def _audio_callback(self, indata: np.ndarray, _frames: int, _time, status) -> None:
        if status:
            logger.warning("Audio stream status: %s", status)
        if not self._recording or self.mic_muted:
            return
        mono = indata[:, 0].copy() if indata.ndim > 1 else indata.flatten().copy()
        rms = float(np.sqrt(np.mean(mono.astype(np.float64) ** 2)))
        self.level_monitor.set(min(1.0, rms * 12.0))
        with self._lock:
            self._chunks.append(mono)

    @staticmethod
    def _rms(chunk: np.ndarray) -> float:
        return float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))

    @staticmethod
    def _stopped(*events: threading.Event | None) -> bool:
        return any(e is not None and e.is_set() for e in events)

    @staticmethod
    def _should_abort(
        stop_event: threading.Event | None,
        abort_if: Callable[[], bool] | None,
    ) -> bool:
        if stop_event is not None and stop_event.is_set():
            return True
        if abort_if is not None and abort_if():
            return True
        return False

    def record_until_silence(
        self,
        stop_event: threading.Event | None = None,
        *,
        abort_if: Callable[[], bool] | None = None,
    ) -> np.ndarray:
        """
        Record until the user stops speaking (silence after speech) or max duration.
        Returns float32 mono audio at config.sample_rate.
        """
        if self.mic_muted:
            logger.debug("Recording skipped — microphone muted")
            return np.array([], dtype=np.float32)
        with self._mic_lock:
            return self._record_until_silence_locked(stop_event, abort_if=abort_if)

    def _record_until_silence_locked(
        self,
        stop_event: threading.Event | None,
        *,
        abort_if: Callable[[], bool] | None = None,
    ) -> np.ndarray:
        cfg = self.config
        self._chunks = []
        self._recording = True
        self.level_monitor.set(0.0)

        blocksize = int(cfg.sample_rate * 0.05)
        speech_started = False
        silence_started: float | None = None
        started_at = time.monotonic()

        try:
            with sd.InputStream(
                samplerate=cfg.sample_rate,
                channels=cfg.channels,
                dtype="float32",
                blocksize=blocksize,
                callback=self._audio_callback,
            ):
                while True:
                    if self.mic_muted:
                        logger.debug("Recording aborted — microphone muted")
                        break
                    if self._should_abort(stop_event, abort_if):
                        break
                    if time.monotonic() - started_at > cfg.max_record_seconds:
                        logger.info("Max recording duration reached")
                        break

                    time.sleep(blocksize / cfg.sample_rate)

                    with self._lock:
                        if not self._chunks:
                            continue
                        recent = self._chunks[-1]
                    level = self._rms(recent)

                    if level >= cfg.speech_threshold:
                        speech_started = True
                        silence_started = None
                    elif speech_started:
                        if silence_started is None:
                            silence_started = time.monotonic()
                        elif time.monotonic() - silence_started >= cfg.silence_duration:
                            logger.debug("End of utterance detected (silence)")
                            break
        finally:
            self._recording = False

        with self._lock:
            if not self._chunks:
                return np.array([], dtype=np.float32)
            audio = np.concatenate(self._chunks).astype(np.float32)

        self.level_monitor.set(0.0)
        return audio

    def _run_barge_in_monitor(
        self,
        stop_playback: threading.Event,
        monitor_done: threading.Event,
    ) -> None:
        """Watch the mic during TTS; stop playback when the user speaks."""
        if self.mic_muted:
            return
        cfg = self.config
        blocksize = int(cfg.sample_rate * 0.05)
        latest_rms = 0.0
        consecutive = 0
        needed = max(3, cfg.interrupt_blocks_required)
        threshold = cfg.interrupt_speech_threshold
        grace = max(0.0, cfg.barge_in_grace_seconds)
        started = time.monotonic()
        bleed_levels: list[float] = []

        def callback(indata, _frames, _time, status) -> None:
            nonlocal latest_rms
            if status:
                return
            mono = indata[:, 0] if indata.ndim > 1 else indata.flatten()
            latest_rms = self._rms(mono)

        try:
            with sd.InputStream(
                samplerate=cfg.sample_rate,
                channels=cfg.channels,
                dtype="float32",
                blocksize=blocksize,
                callback=callback,
            ):
                while not monitor_done.is_set() and not stop_playback.is_set():
                    if self.mic_muted:
                        break
                    elapsed = time.monotonic() - started
                    bleed_levels.append(latest_rms)
                    if len(bleed_levels) > 40:
                        bleed_levels.pop(0)

                    if elapsed < grace:
                        consecutive = 0
                        time.sleep(blocksize / cfg.sample_rate)
                        continue

                    # Adaptive: user speech must exceed speaker bleed baseline
                    baseline = sorted(bleed_levels)[len(bleed_levels) // 2] if bleed_levels else 0.0
                    dynamic = max(threshold, baseline * 2.2 + 0.012)

                    if latest_rms >= dynamic:
                        consecutive += 1
                        if consecutive >= needed:
                            logger.info(
                                "Barge-in: speech rms=%.3f (threshold=%.3f baseline=%.3f)",
                                latest_rms,
                                dynamic,
                                baseline,
                            )
                            stop_playback.set()
                            break
                    else:
                        consecutive = max(0, consecutive - 1)
                    time.sleep(blocksize / cfg.sample_rate)
        except Exception:
            logger.exception("Barge-in monitor error")

    def play_file_with_levels(
        self,
        path: Path,
        stop_event: threading.Event | None = None,
        *,
        barge_in: bool | None = None,
    ) -> bool:
        """
        Play audio and animate the waveform.
        Returns True if playback finished, False if interrupted (user spoke or stop_event).
        """
        try:
            from pydub import AudioSegment
        except ImportError as exc:
            raise RuntimeError("pydub is required for playback. Install ffmpeg.") from exc

        cfg = self.config
        use_barge_in = (
            cfg.barge_in_enabled
            if barge_in is None
            else barge_in
        ) and not self.mic_muted

        segment = AudioSegment.from_file(path)
        segment = segment.set_channels(1).set_frame_rate(cfg.sample_rate)
        samples = np.array(segment.get_array_of_samples(), dtype=np.float32)
        peak = max(1.0, float(np.max(np.abs(samples))))
        samples /= peak

        block = int(cfg.sample_rate * 0.05)
        self._speaking = True
        self._playback_interrupt.clear()
        local_stop = threading.Event()
        monitor_done = threading.Event()
        monitor_thread: threading.Thread | None = None

        if use_barge_in:
            monitor_thread = threading.Thread(
                target=self._run_barge_in_monitor,
                args=(local_stop, monitor_done),
                name="barge-in-monitor",
                daemon=True,
            )
            monitor_thread.start()

        completed = True
        try:
            with sd.OutputStream(
                samplerate=cfg.sample_rate,
                channels=1,
                dtype="float32",
            ) as stream:
                for offset in range(0, len(samples), block):
                    if self._stopped(stop_event, local_stop, self._playback_interrupt):
                        completed = False
                        break
                    chunk = samples[offset : offset + block]
                    if len(chunk) == 0:
                        break
                    if not use_barge_in:
                        rms = self._rms(chunk)
                        self.level_monitor.set(min(1.0, rms * 1.4))
                    elif local_stop.is_set():
                        self.level_monitor.set(0.0)
                    else:
                        rms = self._rms(chunk)
                        self.level_monitor.set(min(1.0, rms * 1.4))
                    stream.write(chunk.reshape(-1, 1))
        finally:
            monitor_done.set()
            if monitor_thread is not None:
                monitor_thread.join(timeout=1.0)
            self._speaking = False
            self.level_monitor.set(0.0)

        return completed

    def animate_idle_pulse(self, duration: float = 0.4) -> None:
        """Brief synthetic pulse while processing (no mic/TTS signal)."""
        steps = 12
        for i in range(steps):
            wave = 0.15 + 0.1 * np.sin(i / steps * np.pi * 2)
            self.level_monitor.set(wave)
            time.sleep(duration / steps)
        self.level_monitor.set(0.0)
