"""Load and merge configuration from YAML and environment."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = PROJECT_DIR / "config.yaml"
LOCAL_CONFIG = PROJECT_DIR / "config.local.yaml"


@dataclass
class AppConfig:
    hotkey: str = "<super>+v"
    overlay_width: int = 520
    overlay_height: int = 128
    overlay_size: int = 88  # voice orb diameter (px)
    overlay_ui: str = "1"  # "1" = compact bar (default), "2" = studio voice window
    studio_width: int = 720
    studio_height: int = 400
    always_on_top: bool = True
    locale: str = "it"  # en | it — UI strings (menus, overlay, tray)
    speech_locale: str = "it"  # en | it — STT, TTS, wake/stop phrases


@dataclass
class AudioConfig:
    sample_rate: int = 16000
    channels: int = 1
    silence_duration: float = 1.2
    speech_threshold: float = 0.015
    max_record_seconds: float = 30.0
    barge_in_enabled: bool = True
    barge_in_grace_seconds: float = 1.2
    interrupt_speech_threshold: float = 0.055
    interrupt_blocks_required: int = 5


@dataclass
class STTConfig:
    provider: str = "local"
    local_model: str = "base"
    local_device: str = "cpu"
    local_compute_type: str = "int8"
    openai_model: str = "whisper-1"
    language: str | None = "en"


@dataclass
class TTSConfig:
    provider: str = "edge"
    edge_voice: str = "en-US-AriaNeural"
    openai_model: str = "gpt-4o-mini-tts"
    openai_voice: str = "alloy"


@dataclass
class CursorConfig:
    # terminal = visible tmux + agent (ChatGPT-style); headless = agent --print
    mode: str = "terminal"
    binary: str = "agent"
    workspace: str | None = None
    tmux_session: str = "cursor-voice-cli"
    open_terminal: bool = True
    terminal_emulator: str = "auto"
    interactive_args: list[str] = field(default_factory=list)
    extra_args: list[str] = field(
        default_factory=lambda: ["--print", "--trust", "--output-format", "text"]
    )
    continue_session: bool = True
    timeout_seconds: int = 300
    response_stable_seconds: float = 4.0
    response_poll_interval: float = 0.5
    min_response_chars: int = 12
    # pane = type into interactive agent + read visible reply; headless = agent --print only
    voice_reply: str = "pane"


@dataclass
class ConversationConfig:
    # After each reply, listen again automatically (voice conversation mode)
    continuous: bool = True
    auto_start: bool = False  # begin listening when app launches (click-free if wake_word_enabled)
    wake_word_enabled: bool = True
    wake_words: list[str] = field(
        default_factory=lambda: [
            "computer",
            "hey computer",
            "cursor",
            "hey cursor",
        ]
    )
    stop_phrases: list[str] = field(default_factory=lambda: ["stop", "basta"])


@dataclass
class LoggingConfig:
    level: str = "INFO"
    file: str = "logs/cursor-voice-cli.log"


@dataclass
class Settings:
    app: AppConfig = field(default_factory=AppConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    stt: STTConfig = field(default_factory=STTConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    cursor: CursorConfig = field(default_factory=CursorConfig)
    conversation: ConversationConfig = field(default_factory=ConversationConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _filter_fields(cls, data: dict[str, Any]) -> dict[str, Any]:
    import dataclasses

    names = {f.name for f in dataclasses.fields(cls)}
    return {k: v for k, v in data.items() if k in names}


def _dict_to_dataclass(data: dict[str, Any]) -> Settings:
    return Settings(
        app=AppConfig(**_filter_fields(AppConfig, data.get("app", {}))),
        audio=AudioConfig(**_filter_fields(AudioConfig, data.get("audio", {}))),
        stt=STTConfig(**_filter_fields(STTConfig, data.get("stt", {}))),
        tts=TTSConfig(**_filter_fields(TTSConfig, data.get("tts", {}))),
        cursor=CursorConfig(**_filter_fields(CursorConfig, data.get("cursor", {}))),
        conversation=ConversationConfig(**_filter_fields(ConversationConfig, data.get("conversation", {}))),
        logging=LoggingConfig(**_filter_fields(LoggingConfig, data.get("logging", {}))),
    )


def load_settings() -> Settings:
    """Load config.yaml, optional config.local.yaml, and .env if present."""
    try:
        from dotenv import load_dotenv

        load_dotenv(PROJECT_DIR / ".env")
    except ImportError:
        env_path = PROJECT_DIR / ".env"
        if env_path.exists():
            for line in env_path.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

    raw: dict[str, Any] = {}
    if DEFAULT_CONFIG.exists():
        with DEFAULT_CONFIG.open(encoding="utf-8") as fh:
            raw = yaml.safe_load(fh) or {}
    if LOCAL_CONFIG.exists():
        with LOCAL_CONFIG.open(encoding="utf-8") as fh:
            local = yaml.safe_load(fh) or {}
            raw = _deep_merge(raw, local)

    settings = _dict_to_dataclass(raw)
    _sync_locale_defaults(settings)
    return settings


def _sync_locale_defaults(settings: Settings) -> None:
    """Normalize locale codes; infer speech_locale from STT when missing."""
    from i18n import PRESETS

    if settings.app.locale not in PRESETS:
        settings.app.locale = "en"
    if settings.app.speech_locale not in PRESETS:
        if settings.stt.language in PRESETS:
            settings.app.speech_locale = settings.stt.language
        else:
            settings.app.speech_locale = settings.app.locale


def log_file_path(settings: Settings) -> Path:
    path = Path(settings.logging.file)
    if not path.is_absolute():
        path = PROJECT_DIR / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def settings_to_dict(settings: Settings) -> dict[str, Any]:
    """Serialize settings for config.local.yaml (null for empty workspace)."""
    data = asdict(settings)
    workspace = data["cursor"].get("workspace")
    if workspace == "":
        data["cursor"]["workspace"] = None
    return data


def save_local_settings(settings: Settings) -> Path:
    """Persist user overrides to config.local.yaml."""
    payload = settings_to_dict(settings)
    with LOCAL_CONFIG.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(payload, fh, default_flow_style=False, sort_keys=False)
    return LOCAL_CONFIG
