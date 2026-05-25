"""Text-to-speech via edge-tts (default) or OpenAI TTS."""

from __future__ import annotations

import asyncio
import logging
import os
import tempfile
from pathlib import Path

from config import TTSConfig

logger = logging.getLogger(__name__)


class TTSError(Exception):
    """Speech synthesis failed."""


def synthesize(text: str, config: TTSConfig) -> Path:
    """Return path to a temporary audio file (mp3) containing spoken text."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise TTSError("Nothing to speak.")

    if config.provider == "openai":
        return _synthesize_openai(cleaned, config)
    return _synthesize_edge(cleaned, config)


def _synthesize_edge(text: str, config: TTSConfig) -> Path:
    try:
        import edge_tts
    except ImportError as exc:
        raise TTSError("edge-tts is not installed.") from exc

    out = Path(tempfile.mkstemp(suffix=".mp3")[1])

    async def _run() -> None:
        communicate = edge_tts.Communicate(text, config.edge_voice)
        await communicate.save(str(out))

    try:
        asyncio.run(_run())
    except Exception as exc:
        out.unlink(missing_ok=True)
        raise TTSError(f"edge-tts failed: {exc}") from exc

    return out


def _synthesize_openai(text: str, config: TTSConfig) -> Path:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise TTSError("OPENAI_API_KEY is not set.")

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise TTSError("openai package is not installed.") from exc

    out = Path(tempfile.mkstemp(suffix=".mp3")[1])
    client = OpenAI(api_key=api_key)
    try:
        with client.audio.speech.with_streaming_response.create(
            model=config.openai_model,
            voice=config.openai_voice,
            input=text,
        ) as response:
            response.stream_to_file(out)
    except Exception as exc:
        out.unlink(missing_ok=True)
        raise TTSError(f"OpenAI TTS failed: {exc}") from exc

    return out


def truncate_for_speech(text: str, max_chars: int = 4000) -> str:
    """Keep TTS latency reasonable for very long agent replies."""
    text = text.strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 80] + "\n\n… Response truncated for voice playback."
