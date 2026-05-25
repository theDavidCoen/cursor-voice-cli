"""Turn agent / markdown text into speakable plain language."""

from __future__ import annotations

import re

FENCE_RE = re.compile(r"```[\s\S]*?```")
INLINE_CODE_RE = re.compile(r"`([^`]+)`")
HEADER_RE = re.compile(r"^#{1,6}\s+", re.MULTILINE)
BOLD_RE = re.compile(r"\*\*([^*]+)\*\*|__([^_]+)__")
ITALIC_RE = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)|(?<!_)_([^_]+)_(?!_)")
LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
BULLET_RE = re.compile(r"^\s*[-*+]\s+", re.MULTILINE)
NUMBERED_RE = re.compile(r"^\s*\d+\.\s+", re.MULTILINE)
HORIZONTAL_RULE_RE = re.compile(r"^[-*_]{3,}\s*$", re.MULTILINE)

# Cursor Agent TUI streaming status (NOT "running command")
TUI_TOKEN_STATUS_RE = re.compile(
    r"(?i)^(?:running|composing|generating|streaming|thinking)\s+\d+\s+tokens?\.?$"
)
TUI_TOKEN_STATUS_INLINE_RE = re.compile(
    r"(?i)\b(?:running|composing|generating|streaming|thinking)\s+\d+\s+tokens?\b"
)

TUI_STATUS_INLINE_RE = re.compile(
    r"(?i)"
    r"(\*\*\s*)?"
    r"((?:running|composing|generating|streaming|thinking)\s+\d+\s+tokens?|"
    r"composer\s*\d[\w\s]*|"
    r"\d+\.?\d*\s*%\s*$|"
    r"documenti/[^\s]*|"
    r"cursor-voice-cli)"
)

TOOL_LINE_RE = re.compile(
    r"(?i)^("
    r"websearch\b|"
    r"found\s+\d+\s+reference|"
    r"searching\b|"
    r"reading\b|"
    r"running\s+command\b|"
    r"glob\b|"
    r"grep\b"
    r")"
)

SHELL_CMD_RE = re.compile(r"^\$\s")
DURATION_ONLY_RE = re.compile(r"^\d+\.?\d*s$")
RAW_TIMESTAMP_RE = re.compile(
    r"^\d{1,2}:\d{2}(:\d{2})?\s+[A-Z]{2,5}(?:\s*[—–\-]\s*|\s*$|\.)"
)
BARE_TIME_RE = re.compile(r"^\d{1,2}:\d{2}(:\d{2})?\s+[A-Z]{2,5}\.?$")
STRFTIME_CMD_RE = re.compile(r"'\+[%A-Za-z]|`[^`]*\$")
CLI_INVOCATION_RE = re.compile(
    r"(?i)^("
    r"date\s|curl\s|wget\s|grep\s|cat\s|ls\s|cd\s|"
    r"python\s|node\s|npm\s|git\s|bash\s|sh\s|echo\s|"
    r"run\s|exec\s"
    r")"
)


def strip_markdown(text: str) -> str:
    if not text:
        return ""
    text = FENCE_RE.sub("", text)
    text = INLINE_CODE_RE.sub(r"\1", text)
    text = HEADER_RE.sub("", text)
    text = BOLD_RE.sub(lambda m: m.group(1) or m.group(2) or "", text)
    text = ITALIC_RE.sub(lambda m: m.group(1) or m.group(2) or "", text)
    text = LINK_RE.sub(r"\1", text)
    text = BULLET_RE.sub("", text)
    text = NUMBERED_RE.sub("", text)
    text = HORIZONTAL_RULE_RE.sub("", text)
    text = re.sub(r"\*+", " ", text)
    text = re.sub(r"_+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def is_tui_token_status(line: str) -> bool:
    s = line.strip()
    return bool(TUI_TOKEN_STATUS_RE.match(s) or TUI_TOKEN_STATUS_INLINE_RE.fullmatch(s))


def is_non_speech_line(line: str) -> bool:
    """True for shell/tool/TUI lines that should not be read aloud."""
    s = line.strip()
    if not s:
        return True
    if is_tui_token_status(s):
        return True
    if TOOL_LINE_RE.search(s):
        return True
    if SHELL_CMD_RE.match(s):
        return True
    if DURATION_ONLY_RE.match(s):
        return True
    if RAW_TIMESTAMP_RE.match(s) or BARE_TIME_RE.match(s):
        return True
    if STRFTIME_CMD_RE.search(s):
        return True
    if CLI_INVOCATION_RE.match(s):
        return True
    if re.search(r"\s\d+\.\d+s\s*$", s) and ("'" in s or "`" in s or "%" in s):
        return True
    return False


def _clean_line_for_speech(line: str) -> str:
    s = line.strip()
    if not s:
        return ""
    m = TUI_STATUS_INLINE_RE.search(s)
    if m:
        s = s[: m.start()].strip()
    m2 = re.search(
        r"(?i)\s+\*\*\s*(running|composing|generating|streaming|thinking)\b",
        s,
    )
    if m2:
        s = s[: m2.start()].strip()
    s = re.sub(r"\*+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _looks_like_prose(line: str) -> bool:
    if is_non_speech_line(line) or is_tui_token_status(line):
        return False
    words = re.findall(r"[A-Za-zÀ-ÿ]{2,}", line)
    if len(words) < 2:
        return False
    if line[0].isdigit() and not re.search(r"[A-Za-zÀ-ÿ]{4,}\s+[A-Za-zÀ-ÿ]", line):
        return False
    # Token status sometimes slips through word heuristics
    if TUI_TOKEN_STATUS_INLINE_RE.search(line) and len(words) <= 3:
        return False
    return True


def prepare_text_for_speech(text: str) -> str:
    """Plain text suitable for TTS — agent prose only."""
    text = strip_markdown((text or "").strip())
    lines: list[str] = []
    for line in text.splitlines():
        s = _clean_line_for_speech(line)
        if not s or is_non_speech_line(s):
            continue
        if _looks_like_prose(s):
            lines.append(s)

    return "\n".join(lines).strip()


def speakable_length(text: str) -> int:
    return len(prepare_text_for_speech(text))


def has_speakable_prose(text: str, *, min_chars: int = 6) -> bool:
    return speakable_length(text) >= min_chars
