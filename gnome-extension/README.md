# GNOME Quick Settings extension

Optional add-on for [Cursor Voice CLI](../README.md): start and stop the voice app from **GNOME Quick Settings** (system menu).

## Requirements

- GNOME Shell **49** or **50**
- `cursor-voice-cli` on `PATH` (e.g. after running `../install.sh`)

## Install

```bash
cd gnome-extension
chmod +x install.sh bin/toggle-voice-assistant.py
./install.sh
```

On Wayland, **log out and log back in**, then:

```bash
gnome-extensions enable cursor-voice-cli-toggle@local
```

## Usage

Open Quick Settings and toggle **Cursor Voice**:

- **On** — starts `cursor-voice-cli` if not running
- **Off** — sends quit over the IPC socket (`$XDG_RUNTIME_DIR/cursor-voice-cli.sock`)

There is no separate panel icon; the toggle lives in the system menu grid.

## Settings

**Extensions → Cursor Voice CLI → Settings**

- **Start command** — default `cursor-voice-cli`
- **Toggle script** — leave empty to use the bundled `bin/toggle-voice-assistant.py`

## Uninstall

```bash
rm -rf ~/.local/share/gnome-shell/extensions/cursor-voice-cli-toggle@local
glib-compile-schemas ~/.local/share/glib-2.0/schemas
```
