"""UI strings and speech presets per language."""

from __future__ import annotations

from typing import Any

PRESETS: dict[str, dict[str, Any]] = {
    "en": {
        "stt_language": "en",
        "edge_voice": "en-US-AriaNeural",
        "openai_voice": "alloy",
        "wake_words": [
            "computer",
            "hey computer",
            "cursor",
            "hey cursor",
        ],
        "stop_phrases": ["stop", "enough", "cancel"],
        "ui": {
            "idle": "Hold {hotkey}",
            "listening": "Listening…",
            "thinking": "Thinking…",
            "speaking": "Speaking…",
            "transcribing": "Transcribing…",
            "agent": "Running agent…",
            "synthesizing": "Synthesizing speech…",
            "interrupted": "Interrupted — listening…",
            "conversation_ready": "Speak to start conversation",
            "conversation_on": "Conversation active…",
            "wake_word_idle": "Say \"Hey Cursor\" or \"Computer\"",
            "armed_listening": "I'm listening…",
            "wake_word_missed": "Say \"Hey Cursor\" first — or click the orb",
            "stopped": "Stopped — say wake word to resume",
            "state_idle": "Ready",
            "state_listening": "Listening",
            "state_thinking": "Thinking",
            "state_speaking": "Speaking",
            "menu_listen": "Start listening",
            "menu_show": "Show window",
            "menu_tray": "Hide to tray",
            "menu_terminal": "Open terminal",
            "menu_settings": "Settings…",
            "menu_quit": "Quit",
            "tooltip_tray": "Hide to tray (keeps listening)",
            "tooltip_listen": "Start voice session",
            "tooltip_stop": "Stop voice session",
            "label_stop": "Stop",
            "label_mute": "Mute",
            "label_unmute": "Unmute",
            "tooltip_mute_on": "Mute microphone",
            "tooltip_mute_off": "Unmute microphone",
            "mic_muted_label": "Microphone muted",
            "ui_interface_1": "Interface 1 — compact bar",
            "ui_interface_2": "Interface 2 — voice studio",
            "ui_restart_hint": "Restart the app to apply interface change.",
        },
        "settings": {
            "title": "Settings",
            "subtitle": "Voice, interface, and Cursor Agent",
            "tab_general": "General",
            "tab_audio": "Audio",
            "tab_speech": "Speech",
            "tab_agent": "Agent",
            "save": "Save & Apply",
            "cancel": "Cancel",
            "ui_locale": "Interface language",
            "ui_locale_hint": "Menus, overlay, and tray.",
            "speech_locale": "Speech language",
            "speech_locale_hint": "Recognition, synthesis voice, and wake/stop phrases.",
            "lang_english": "English",
            "lang_italian": "Italian",
            "hotkey": "Hotkey (X11 only):",
            "hotkey_wayland_hint": (
                "On Wayland: bind your key in Hyprland/Sway to "
                "cursor-voice-cli-trigger (see wayland-hotkey.example)."
            ),
            "interface": "Interface:",
            "interface_1": "Interface 1 — compact bar",
            "interface_2": "Interface 2 — voice studio",
            "orb_size": "Voice orb size (px):",
            "always_on_top": "Keep overlay above other windows",
            "silence": "Silence before stop:",
            "mic_sensitivity": "Mic sensitivity:",
            "max_record": "Max recording:",
            "barge_in": "Stop speaking when you talk (barge-in)",
            "interrupt_sensitivity": "Interrupt sensitivity:",
            "stt_provider": "STT provider:",
            "whisper_model": "Whisper model:",
            "stt_language": "STT language code:",
            "stt_language_placeholder": "it / en (Whisper language code)",
            "tts_provider": "TTS provider:",
            "tts_voice": "Edge voice / OpenAI voice:",
            "tts_openai_hint": "OpenAI providers need OPENAI_API_KEY in .env",
            "agent_binary": "Agent binary:",
            "workspace": "Workspace:",
            "workspace_placeholder": "Leave empty for default cwd",
            "browse": "Browse…",
            "cursor_continue": "Continue previous agent session (multi-turn)",
            "agent_mode": "Agent mode:",
            "agent_mode_terminal": "Terminal (visible agent)",
            "agent_mode_headless": "Headless (--print)",
            "tmux_session": "Tmux session name:",
            "terminal_app": "Terminal app:",
            "conversation_continuous": "Keep listening after each reply (voice chat)",
            "agent_timeout": "Agent timeout:",
            "file_dialog_workspace": "Select workspace folder",
        },
    },
    "it": {
        "stt_language": "it",
        "edge_voice": "it-IT-ElsaNeural",
        "openai_voice": "alloy",
        "wake_words": [
            "computer",
            "ehi computer",
            "cursor",
            "ehi cursor",
            "ehi cursore",
        ],
        "stop_phrases": ["stop", "basta", "ferma", "fermati"],
        "ui": {
            "idle": "Tieni premuto {hotkey}",
            "listening": "In ascolto…",
            "thinking": "Sto pensando…",
            "speaking": "Sto parlando…",
            "transcribing": "Trascrizione…",
            "agent": "Eseguo l'agente…",
            "synthesizing": "Sintesi vocale…",
            "interrupted": "Interrotto — in ascolto…",
            "conversation_ready": "Parla per iniziare",
            "conversation_on": "Conversazione attiva…",
            "wake_word_idle": "Di' \"Hey Cursor\" o \"Computer\"",
            "armed_listening": "Ti ascolto…",
            "wake_word_missed": "Prima di' \"Hey Cursor\" — oppure clicca la sfera",
            "stopped": "Fermato — di' la parola chiave per riprendere",
            "state_idle": "Pronto",
            "state_listening": "In ascolto",
            "state_thinking": "Elaboro",
            "state_speaking": "Parlo",
            "menu_listen": "Inizia ascolto",
            "menu_show": "Mostra finestra",
            "menu_tray": "Riduci a tray",
            "menu_terminal": "Apri terminale",
            "menu_settings": "Impostazioni…",
            "menu_quit": "Esci",
            "tooltip_tray": "Riduci a tray (resta in ascolto)",
            "tooltip_listen": "Avvia sessione vocale",
            "tooltip_stop": "Interrompi sessione vocale",
            "label_stop": "Stop",
            "label_mute": "Muto",
            "label_unmute": "Riattiva",
            "tooltip_mute_on": "Disattiva microfono",
            "tooltip_mute_off": "Riattiva microfono",
            "mic_muted_label": "Microfono disattivato",
            "ui_interface_1": "Interfaccia 1 — barra compatta",
            "ui_interface_2": "Interfaccia 2 — studio vocale",
            "ui_restart_hint": "Riavvia l'app per applicare il cambio interfaccia.",
        },
        "settings": {
            "title": "Impostazioni",
            "subtitle": "Voce, interfaccia e Cursor Agent",
            "tab_general": "Generale",
            "tab_audio": "Audio",
            "tab_speech": "Voce",
            "tab_agent": "Agente",
            "save": "Salva",
            "cancel": "Annulla",
            "ui_locale": "Lingua interfaccia",
            "ui_locale_hint": "Menu, overlay e tray.",
            "speech_locale": "Lingua voce",
            "speech_locale_hint": "Riconoscimento, sintesi vocale e frasi di attivazione/stop.",
            "lang_english": "Inglese",
            "lang_italian": "Italiano",
            "hotkey": "Scorciatoia (solo X11):",
            "hotkey_wayland_hint": (
                "Su Wayland: assegna il tasto in Hyprland/Sway a "
                "cursor-voice-cli-trigger (vedi wayland-hotkey.example)."
            ),
            "interface": "Interfaccia:",
            "interface_1": "Interfaccia 1 — barra compatta",
            "interface_2": "Interfaccia 2 — studio vocale",
            "orb_size": "Dimensione sfera voce (px):",
            "always_on_top": "Mantieni overlay sopra le altre finestre",
            "silence": "Silenzio prima dello stop:",
            "mic_sensitivity": "Sensibilità microfono:",
            "max_record": "Registrazione massima:",
            "barge_in": "Interrompi sintesi se parli (barge-in)",
            "interrupt_sensitivity": "Sensibilità interruzione:",
            "stt_provider": "Provider STT:",
            "whisper_model": "Modello Whisper:",
            "stt_language": "Codice lingua STT:",
            "stt_language_placeholder": "it / en (codice lingua Whisper)",
            "tts_provider": "Provider TTS:",
            "tts_voice": "Voce Edge / voce OpenAI:",
            "tts_openai_hint": "Provider OpenAI richiedono OPENAI_API_KEY in .env",
            "agent_binary": "Binario agent:",
            "workspace": "Workspace:",
            "workspace_placeholder": "Vuoto = cartella predefinita",
            "browse": "Sfoglia…",
            "cursor_continue": "Continua sessione agent precedente (multi-turn)",
            "agent_mode": "Modalità agent:",
            "agent_mode_terminal": "Terminale (agent visibile)",
            "agent_mode_headless": "Headless (--print)",
            "tmux_session": "Nome sessione tmux:",
            "terminal_app": "App terminale:",
            "conversation_continuous": "Resta in ascolto dopo ogni risposta (chat vocale)",
            "agent_timeout": "Timeout agent:",
            "file_dialog_workspace": "Seleziona cartella workspace",
        },
    },
}


def supported_languages() -> list[str]:
    return list(PRESETS.keys())


def ui_strings(locale: str) -> dict[str, str]:
    code = locale if locale in PRESETS else "en"
    return dict(PRESETS[code]["ui"])


def settings_strings(locale: str) -> dict[str, str]:
    code = locale if locale in PRESETS else "en"
    strings = dict(PRESETS[code].get("settings", {}))
    ui = PRESETS[code]["ui"]
    strings.setdefault("interface_1", ui.get("ui_interface_1", strings.get("interface_1", "")))
    strings.setdefault("interface_2", ui.get("ui_interface_2", strings.get("interface_2", "")))
    return strings


def apply_ui_locale(settings, locale: str) -> None:
    """Set UI language only (menus, overlay, tray)."""
    settings.app.locale = locale if locale in PRESETS else "en"


def apply_speech_preset(settings, speech_locale: str) -> None:
    """Set STT, TTS, wake words, and stop phrases for a speech language."""
    code = speech_locale if speech_locale in PRESETS else "en"
    preset = PRESETS[code]
    settings.app.speech_locale = code
    settings.stt.language = preset["stt_language"]
    if settings.tts.provider == "edge":
        settings.tts.edge_voice = preset["edge_voice"]
    else:
        settings.tts.openai_voice = preset["openai_voice"]
    settings.conversation.wake_words = list(preset["wake_words"])
    settings.conversation.stop_phrases = list(preset["stop_phrases"])


def apply_language_preset(settings, locale: str) -> None:
    """Apply UI + speech presets together (legacy helper)."""
    apply_ui_locale(settings, locale)
    apply_speech_preset(settings, locale)
