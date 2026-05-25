"""Wake-word activation and local stop phrases (not sent to the agent)."""

from __future__ import annotations

import difflib
import re
import unicodedata

DEFAULT_WAKE_WORDS = (
    "computer",
    "hey computer",
    "cursor",
    "hey cursor",
    "e computer",
    "ei computer",
    "e cursor",
    "ei cursor",
    "ehi cursor",
    "eccursor",
    "hey curso",
)

WAKE_TOKENS = (
    "cursor",
    "computer",
    "cursore",
    "computador",
)

# Whisper often mis-hears wake words (Italian/English)
STT_WAKE_MISHEAR: dict[str, str] = {
    "compiezare": "computer",
    "compiutare": "computer",
    "comuter": "computer",
    "computa": "computer",
    "eicursor": "hey cursor",
    "eicurso": "hey cursor",
    "ehicursor": "hey cursor",
}

DEFAULT_STOP_PHRASES = (
    "stop",
    "basta",
    "ferma",
    "fermati",
    "stop listening",
    "smetti",
)


def normalize_speech(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = text.lower().strip()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def is_stop_phrase(text: str, phrases: list[str] | tuple[str, ...] | None = None) -> bool:
    norm = normalize_speech(text)
    if not norm:
        return False
    # Whisper often outputs "sto" for "stop" in Italian
    if norm in ("sto", "stopp", "stop", "sstop"):
        return True
    if len(norm) <= 6 and difflib.SequenceMatcher(None, norm, "stop").ratio() >= 0.75:
        return True
    for phrase in phrases or DEFAULT_STOP_PHRASES:
        p = normalize_speech(phrase)
        if p and norm == p:
            return True
    return False


def _fix_stt_wake(text: str) -> str:
    words = text.split()
    if not words:
        return text
    first = normalize_speech(words[0])
    if first in STT_WAKE_MISHEAR:
        words[0] = STT_WAKE_MISHEAR[first]
        return " ".join(words)
    for wrong, right in STT_WAKE_MISHEAR.items():
        if difflib.SequenceMatcher(None, first, wrong).ratio() >= 0.82:
            words[0] = right
            return " ".join(words)
    return text


def _token_similar(word: str, token: str) -> bool:
    word = normalize_speech(word)
    token = normalize_speech(token)
    if not word or not token:
        return False
    if word == token:
        return True
    if len(word) < 4 or len(token) < 4:
        return False
    if token in word or word in token:
        return True
    return difflib.SequenceMatcher(None, word, token).ratio() >= 0.72


def _command_after_token(raw: str, token_index: int) -> str:
    words = raw.split()
    if token_index + 1 >= len(words):
        return ""
    return " ".join(words[token_index + 1 :]).strip()


def parse_wake_utterance(
    text: str,
    wake_words: list[str] | tuple[str, ...] | None = None,
) -> tuple[bool, str]:
    """
    Return (matched, command_after_wake).

    matched=True and command="" → wake phrase only.
    matched=True and command non-empty → wake + command in one breath.
    """
    raw = _fix_stt_wake(text.strip())
    norm = normalize_speech(raw)
    if not norm:
        return False, ""

    words = list(wake_words or DEFAULT_WAKE_WORDS)
    words = sorted({normalize_speech(w) for w in words if w.strip()}, key=len, reverse=True)

    for wake in words:
        if norm == wake:
            return True, ""
        if norm.startswith(wake + " "):
            wake_count = len(wake.split())
            remainder = " ".join(raw.split()[wake_count:]).strip()
            return True, remainder

    raw_words = raw.split()
    norm_words = norm.split()
    for i, word in enumerate(norm_words):
        for token in WAKE_TOKENS:
            if _token_similar(word, token):
                return True, _command_after_token(raw, i)

    for token in WAKE_TOKENS:
        if len(token) < 4:
            continue
        for i, word in enumerate(norm_words):
            if len(word) >= len(token) and token in word and word != token:
                return True, _command_after_token(raw, i)

    return False, ""


def prepare_agent_prompt(
    text: str,
    wake_words: list[str] | tuple[str, ...] | None = None,
) -> str | None:
    """
    Turn transcribed speech into an agent prompt.
    Returns None if the utterance is wake-only (no command to send).
    """
    text = text.strip()
    if not text:
        return None
    matched, command = parse_wake_utterance(text, wake_words)
    if matched:
        return command or None
    return text
