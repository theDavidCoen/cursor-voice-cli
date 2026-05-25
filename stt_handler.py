"""Speech-to-text via faster-whisper (local) or OpenAI Whisper API."""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from config import STTConfig

logger = logging.getLogger(__name__)

_whisper_model = None
_whisper_language: str | None = None


class STTError(Exception):
    """Transcription failed."""


def _write_wav(audio: np.ndarray, sample_rate: int) -> Path:
    path = Path(tempfile.mkstemp(suffix=".wav")[1])
    sf.write(path, audio, sample_rate)
    return path


def _dedupe_transcript(text: str) -> str:
    """Collapse Whisper-style repeated phrases (e.g. 'hello hello' -> 'hello')."""
    text = " ".join(text.split()).strip()
    if not text:
        return text
    half = len(text) // 2
    if half > 3 and text[:half].strip() == text[half:].strip():
        return text[:half].strip()
    words = text.split()
    if len(words) >= 4 and len(words) % 2 == 0:
        mid = len(words) // 2
        if words[:mid] == words[mid:]:
            return " ".join(words[:mid])
    return text


def transcribe(audio: np.ndarray, sample_rate: int, config: STTConfig) -> str:
    """Transcribe mono float32 audio. Returns trimmed text or raises STTError."""
    if audio.size == 0:
        raise STTError("No audio captured. Try speaking closer to the microphone.")

    if config.provider == "openai":
        return _transcribe_openai(audio, sample_rate, config)
    return _transcribe_local(audio, sample_rate, config)


def _get_whisper_model(config: STTConfig):
    global _whisper_model, _whisper_language
    lang = config.language or "it"
    if _whisper_model is None or _whisper_language != lang:
        from faster_whisper import WhisperModel

        logger.info(
            "Loading Whisper model '%s' on %s (language=%s)…",
            config.local_model,
            config.local_device,
            lang,
        )
        _whisper_model = WhisperModel(
            config.local_model,
            device=config.local_device,
            compute_type=config.local_compute_type,
        )
        _whisper_language = lang
    return _whisper_model


def _transcribe_local(audio: np.ndarray, sample_rate: int, config: STTConfig) -> str:
    try:
        from faster_whisper import WhisperModel  # noqa: F401
    except ImportError as exc:
        raise STTError("faster-whisper is not installed.") from exc

    model = _get_whisper_model(config)
    lang = config.language or "it"

    wav_path = _write_wav(audio, sample_rate)
    try:
        segments, _info = model.transcribe(
            str(wav_path),
            language=lang,
            vad_filter=True,
            initial_prompt="Parlo in italiano." if lang.startswith("it") else None,
        )
        text = " ".join(seg.text.strip() for seg in segments).strip()
    finally:
        wav_path.unlink(missing_ok=True)

    if not text:
        raise STTError("Could not understand speech. Please try again.")
    text = _dedupe_transcript(text)
    logger.info("Transcribed: %s", text[:120])
    return text


def _transcribe_openai(audio: np.ndarray, sample_rate: int, config: STTConfig) -> str:
    import os

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise STTError("OPENAI_API_KEY is not set.")

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise STTError("openai package is not installed.") from exc

    wav_path = _write_wav(audio, sample_rate)
    client = OpenAI(api_key=api_key)
    try:
        with wav_path.open("rb") as fh:
            result = client.audio.transcriptions.create(
                model=config.openai_model,
                file=fh,
                language=config.language,
            )
        text = (result.text or "").strip()
    finally:
        wav_path.unlink(missing_ok=True)

    if not text:
        raise STTError("OpenAI returned empty transcription.")
    return _dedupe_transcript(text)
