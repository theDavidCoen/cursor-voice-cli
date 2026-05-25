"""Filter and extract agent replies from terminal pane captures."""

from __future__ import annotations

import re

from text_for_speech import has_speakable_prose, is_tui_token_status, prepare_text_for_speech

SPINNER_RE = re.compile(r"^[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏\\-|/]+$")

# Cursor Agent TUI chrome (model name, paths, progress, etc.)
UI_LINE_RE = re.compile(
    r"(?i)"
    r"(composer\s*\d|"
    r"\d+\.?\d*\s*%|"
    r"documenti/|documents/|"
    r"cursor-voice-cli|"
    r"~/|"
    r"add a follow|"
    r"esc to cancel|"
    r"ctrl\+c|"
    r"^\s*\d+/\d+\s*$|"
    r"^[\W\d\s]{0,8}$|"
    r"per\s+\d+[,.]\d*\s*%)"
)


def _clean_lines(text: str, prompt: str = "") -> str:
    skip_fragments = (
        "add a follow-up",
        "add a follow up",
        "plan, search, build",
        "plan search build",
        "esc to cancel",
        "ctrl+c to",
        "starting cursor agent",
        "voce:",
    )
    # Agent tool/status lines — keep in pane extract but skip for prose detection noise
    tool_prefixes = (
        "websearch",
        "found ",
        "searching",
        "reading ",
        "running command",
        "composing ",
        "generating ",
        "running ",
    )
    prompt_lower = prompt.lower().strip()
    lines: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or SPINNER_RE.match(s):
            continue
        lower = s.lower()
        if any(frag in lower for frag in skip_fragments):
            continue
        if any(lower.startswith(p) for p in tool_prefixes):
            continue
        if is_tui_token_status(s):
            continue
        if prompt_lower and lower == prompt_lower:
            continue
        if UI_LINE_RE.search(s):
            continue
        if s.startswith("Tip:") or (s.startswith("Press ") and "exit" in lower):
            continue
        lines.append(s)

    deduped: list[str] = []
    for line in lines:
        if deduped and deduped[-1] == line:
            continue
        deduped.append(line)
    return "\n".join(deduped).strip()


def looks_like_ui_garbage(text: str) -> bool:
    if not text:
        return True
    prepared = prepare_text_for_speech(text)
    if prepared:
        lower = text.lower()
        if "composer" in lower and ("%" in text or "fast" in lower):
            return True
        if "documenti/" in lower or "cursor-voice-cli" in lower:
            return True
        if "barra " in lower:
            return True
        return False
    if len(text) < 20:
        return True
    lower = text.lower()
    if "composer" in lower and ("%" in text or "fast" in lower):
        return True
    if "documenti/" in lower or "cursor-voice-cli" in lower:
        return True
    if text.count(" ") < 4:
        return True
    return False


def reply_quality_ok(text: str) -> bool:
    if not has_speakable_prose(text, min_chars=6):
        return False
    if looks_like_ui_garbage(text):
        return False
    if re.search(
        r"(?i)\b(running|composing|generating|streaming|thinking)\s+\d+\s+tokens?\b",
        text,
    ):
        if not has_speakable_prose(text, min_chars=20):
            return False
    prepared = prepare_text_for_speech(text)
    if len(prepared) >= 6:
        return True
    return False


def agent_tui_idle(pane: str) -> bool:
    """True when the interactive agent is at an idle input prompt (safe to type)."""
    lower = pane.lower()
    if "agent exited" in lower:
        return False
    if "run this command?" in lower or "waiting for approval" in lower:
        return False
    idle_markers = (
        "add a follow-up",
        "add a follow up",
        "plan, search, build",
        "plan search build",
        "ask a follow-up",
        "ask a follow up",
        "ask anything",
        "what should we do",
    )
    if any(marker in lower for marker in idle_markers):
        return True
    if "→ plan" in lower and "cursor agent" in lower:
        return True
    return False


def agent_awaiting_followup(pane: str) -> bool:
    return agent_tui_idle(pane)


def _prompt_line_score(line: str, prompt: str) -> float:
    """Rough similarity 0–1 for matching user prompt in pane."""
    a = line.lower().strip()
    b = prompt.lower().strip()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if b in a or a in b:
        return 0.85
    aw = set(a.split())
    bw = set(b.split())
    if not bw:
        return 0.0
    return len(aw & bw) / len(bw)


def extract_reply(before: str, after: str, prompt: str) -> str:
    before = before.strip()
    after = after.strip()
    prompt = prompt.strip()

    if after.startswith(before):
        delta = after[len(before) :].strip()
    else:
        idx = after.rfind(prompt)
        delta = after[idx + len(prompt) :].strip() if idx >= 0 else after

    lines = delta.splitlines()
    start = 0
    best_score = 0.0
    for i, line in enumerate(lines):
        score = _prompt_line_score(line, prompt)
        if score > best_score:
            best_score = score
            start = i + 1 if score >= 0.5 else i

    body = "\n".join(lines[start:]) if lines else delta
    if body.startswith(prompt):
        body = body[len(prompt) :].strip()

    cleaned = _clean_lines(body, prompt)
    if not cleaned or len(cleaned) < 3:
        return ""
    return cleaned
