# Cursor Voice CLI

**Voice control for the [Cursor Agent CLI](https://cursor.com) on Linux** — speak to your interactive terminal session, hear replies aloud, and keep working hands-free.

Like voice mode in chat apps, but wired to your real `agent` session in tmux (not a separate headless API call).

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

---

## Features

- **Interactive terminal agent** — launches `agent` in a dedicated tmux session and types your spoken prompts into the TUI
- **Speech-to-text** — local [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (default) or OpenAI Whisper
- **Text-to-speech** — Microsoft Edge voices (default) or OpenAI TTS
- **Floating overlay** — compact bar or “studio” voice window (PyQt6)
- **Wake word** — optional hands-free activation (“hey cursor”, “computer”, …)
- **Continuous conversation** — keeps listening after each reply
- **Barge-in** — speak while the app is talking to interrupt playback
- **Wayland-friendly** — Unix socket trigger for Hyprland, Sway, GNOME (`cursor-voice-cli-trigger`)
- **GNOME Quick Settings** — optional extension to start/stop the app from the system menu
- **Auto-reopen terminal** — if you close the terminal window by mistake, the app re-attaches it while still running

---

## How it works

```mermaid
flowchart LR
  subgraph voice [Cursor Voice CLI]
    Mic[Microphone]
    STT[Speech-to-text]
    TTS[Text-to-speech]
    UI[Overlay / Tray]
  end
  subgraph agent [Terminal stack]
    Term[GNOME Terminal / Ptyxis]
    Tmux[tmux session]
    Agent[Cursor Agent CLI]
  end
  Mic --> STT --> Tmux
  Tmux --> Agent
  Agent --> Tmux
  Tmux --> TTS --> UI
  Term --> Tmux
```

1. **Start** the app → creates a tmux session and opens a terminal attached to it.
2. **Speak** → audio is transcribed and sent to the agent’s follow-up prompt via tmux.
3. **Listen** → new output in the terminal pane is parsed and spoken aloud.
4. **Quit** the app → the terminal session is torn down with it.

Closing only the terminal window does **not** quit the app; a background watchdog reopens the terminal when needed.

---

## Requirements

### System (Linux)

| Package | Purpose |
|---------|---------|
| Python 3.11+ | Runtime |
| tmux | Persistent agent session |
| PortAudio + FFmpeg | Recording and audio processing |
| GNOME Terminal or Ptyxis | Interactive agent window (configurable) |
| [Cursor Agent CLI](https://cursor.com) | `agent` on `PATH`, after `agent login` |

**Tested on:** Arch Linux, GNOME Shell 50 (Wayland). Other distros should work with equivalent packages.

### Optional

- **OpenAI API key** — only if you switch STT/TTS to OpenAI in config
- **GNOME Shell 49+** — for the Quick Settings extension

---

## Installation

### 1. Clone and install

```bash
git clone https://github.com/theDavidCoen/cursor-voice-cli.git
cd cursor-voice-cli
chmod +x install.sh
./install.sh
```

The installer (Arch-oriented):

- Installs system deps via `pacman` when available (`portaudio`, `ffmpeg`, `python`, `tmux`)
- Creates a Python venv and installs `requirements.txt`
- Installs `~/.local/bin/cursor-voice-cli` and `cursor-voice-cli-trigger`
- Registers a desktop entry for your app launcher

### 2. Authenticate Cursor Agent

```bash
agent login
```

Trust your workspace once in the terminal if prompted (`agent --trust` is used for headless fallback only).

### 3. Verify (optional)

```bash
./verify.sh
```

---

## Quick start

```bash
cursor-voice-cli
```

| Action | How |
|--------|-----|
| Start talking | Double-click overlay, hotkey, wake word, or Quick Settings toggle |
| Stop session | Hotkey again (when not speaking), or stop phrase |
| Interrupt speech | Speak while TTS is playing |
| Settings | Right-click overlay → Settings |
| Open terminal | Tray / overlay → Open terminal |
| Quit app | Quit from overlay or tray |

---

## Hotkeys

### X11

Default in-app hotkey: **Super+V** (configurable in Settings).

### Wayland

Global hotkeys are handled by your compositor. Bind a key to:

```bash
cursor-voice-cli-trigger
```

Example (Hyprland, `~/.config/hypr/hyprland.conf`):

```conf
bind = SUPER, SPACE, exec, cursor-voice-cli-trigger
```

After the first run, see `~/.config/cursor-voice-cli/wayland-hotkey.txt` for a copy-paste hint.

---

## GNOME Quick Settings extension

The extension lives in [`gnome-extension/`](gnome-extension/). It adds a **Cursor Voice** toggle to the system menu (Wi‑Fi / volume area).

```bash
cd gnome-extension
chmod +x install.sh bin/toggle-voice-assistant.py
./install.sh
# Log out and back in on Wayland, then:
gnome-extensions enable cursor-voice-cli-toggle@local
```

See [gnome-extension/README.md](gnome-extension/README.md) for details.

Settings: **Extensions → Cursor Voice CLI** — set the start command if needed (default `cursor-voice-cli`).

---

## Configuration

| File | Purpose |
|------|---------|
| `config.yaml` | Defaults shipped with the repo |
| `config.local.yaml` | Your overrides (gitignored — copy from `config.local.yaml.example`) |
| `.env` | API keys (gitignored — copy from `.env.example`) |

Important options under `cursor:`:

| Key | Description |
|-----|-------------|
| `mode` | `terminal` (interactive TUI) or `headless` (`agent --print`) |
| `workspace` | Project directory for `agent` |
| `tmux_session` | Session name (default `cursor-voice-cli`) |
| `terminal_emulator` | `gnome-terminal`, `ptyxis`, or `auto` |
| `voice_reply` | `pane` (read terminal output) or `headless` |
| `open_terminal` | Auto-open terminal on start |

UI language (`app.locale`) and speech language (`app.speech_locale`) are separate (`en` / `it`).

---

## Troubleshooting

| Problem | What to try |
|---------|-------------|
| No hotkey on Wayland | Use `cursor-voice-cli-trigger` in compositor config |
| Agent not found | `agent login`, ensure `agent` is on `PATH` |
| Empty / no TTS | Check `logs/cursor-voice-cli.log`, terminal pane for errors |
| Terminal closed, voice dead | Wait ~2s for auto-reopen, or **Open terminal** from tray |
| Extension ERROR | Log out/in, re-enable extension, check `journalctl --user -b -g cursor-voice-cli` |
| Stale venv after moving folder | Re-run `./install.sh` |

---

## Project structure

| Path | Role |
|------|------|
| `main.py` | Application entry, voice pipeline, controller |
| `terminal_session.py` | tmux + terminal emulator integration |
| `gui.py` / `gui_studio.py` | Overlay UIs |
| `wake_listener.py` | Wake-word detection |
| `ipc.py` | Unix socket for compositor / extension |
| `gnome-extension/` | GNOME Shell extension |

---

## Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

---

## License

MIT — see [LICENSE](LICENSE).

---

## Disclaimer

This project is **not affiliated with Cursor**.

It is a **vibe-coded project**: built iteratively with AI-assisted development, minimal ceremony, and real-world testing on a single developer’s machine. Expect rough edges, fast changes, and the occasional quirk. Use at your own risk.

You are responsible for API usage, agent permissions, and any commands executed in your workspace.
