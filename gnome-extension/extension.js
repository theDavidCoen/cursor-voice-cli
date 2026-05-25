/* Cursor Voice CLI — Quick Settings toggle (GNOME Shell 49/50, ESM) */

import GLib from 'gi://GLib';

import {Extension, gettext as _} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {QuickToggle, SystemIndicator} from 'resource:///org/gnome/shell/ui/quickSettings.js';

const SOCKET_NAME = 'cursor-voice-cli.sock';
const PENDING_POLL_MS = 400;
const PENDING_TIMEOUT_MS = 15000;

function socketPath() {
    const runtime = GLib.getenv('XDG_RUNTIME_DIR');
    if (!runtime)
        return null;
    return GLib.build_filenamev([runtime, SOCKET_NAME]);
}

function isAssistantRunning() {
    const path = socketPath();
    return Boolean(path && GLib.file_test(path, GLib.FileTest.EXISTS));
}

function toggleScriptPath(extension) {
    const settings = extension.getSettings();
    const configured = settings.get_string('toggle-script').trim();
    if (configured)
        return configured;
    return GLib.build_filenamev([
        extension.path,
        'bin',
        'toggle-voice-assistant.py',
    ]);
}

function resolveLaunchCommand(settings) {
    let launch = settings.get_string('launch-command').trim() || 'cursor-voice-cli';
    if (launch.includes('/'))
        return launch;
    const found = GLib.find_program_in_path(launch);
    if (found)
        return found;
    const home = GLib.getenv('HOME');
    if (home) {
        const local = GLib.build_filenamev([home, '.local', 'bin', launch]);
        if (GLib.file_test(local, GLib.FileTest.IS_EXECUTABLE))
            return local;
    }
    return launch;
}

/** Full session environment — a minimal envp breaks Qt/Wayland under gnome-shell. */
function buildSpawnEnv(launchPath) {
    const overrides = new Map([
        ['CURSOR_VOICE_CLI', launchPath],
    ]);

    const home = GLib.getenv('HOME') || '';
    const localBin = GLib.build_filenamev([home, '.local', 'bin']);
    const path = GLib.getenv('PATH') || '/usr/bin:/bin';
    if (home && !path.split(':').includes(localBin))
        overrides.set('PATH', `${localBin}:${path}`);

    const envp = [];
    for (const entry of GLib.get_environ()) {
        const eq = entry.indexOf('=');
        if (eq < 1)
            continue;
        const key = entry.substring(0, eq);
        const value = overrides.has(key) ? overrides.get(key) : entry.substring(eq + 1);
        envp.push(`${key}=${value}`);
        overrides.delete(key);
    }
    for (const [key, value] of overrides)
        envp.push(`${key}=${value}`);
    return envp;
}

function spawnToggle(extension) {
    const script = toggleScriptPath(extension);
    if (!GLib.file_test(script, GLib.FileTest.IS_EXECUTABLE)) {
        logError(new Error(`Toggle script not found or not executable: ${script}`));
        Main.notify('Cursor Voice CLI', _('Toggle script missing'));
        return false;
    }

    const settings = extension.getSettings();
    const launchPath = resolveLaunchCommand(settings);
    const envp = buildSpawnEnv(launchPath);

    try {
        GLib.spawn_async(
            null,
            [script],
            envp,
            GLib.SpawnFlags.SEARCH_PATH_FROM_ENVP | GLib.SpawnFlags.DO_NOT_REAP_CHILD,
            null,
        );
        log(`Cursor Voice CLI: toggling (launch=${launchPath})`);
        return true;
    } catch (e) {
        logError(e, 'Failed to run toggle script');
        Main.notify('Cursor Voice CLI', e.message);
        return false;
    }
}

function createVoiceToggle(extension) {
    const toggle = new QuickToggle({
        title: _('Cursor Voice'),
        subtitle: _('Stopped'),
        iconName: 'audio-input-microphone-muted-symbolic',
        toggleMode: true,
    });

    let syncing = false;
    let pendingWant = null;
    let pendingPollId = 0;
    let pendingTimeoutId = 0;

    const setCheckedSilently = checked => {
        syncing = true;
        toggle.checked = checked;
        syncing = false;
    };

    const applyRunningVisual = running => {
        toggle.iconName = running
            ? 'audio-input-microphone-symbolic'
            : 'audio-input-microphone-muted-symbolic';
        toggle.subtitle = running ? _('Running') : _('Stopped');
    };

    const clearPending = () => {
        pendingWant = null;
        if (pendingPollId) {
            GLib.source_remove(pendingPollId);
            pendingPollId = 0;
        }
        if (pendingTimeoutId) {
            GLib.source_remove(pendingTimeoutId);
            pendingTimeoutId = 0;
        }
    };

    const syncFromSocket = () => {
        if (pendingWant !== null)
            return;
        const running = isAssistantRunning();
        setCheckedSilently(running);
        applyRunningVisual(running);
    };

    const finishPending = (failed = false) => {
        const wanted = pendingWant;
        clearPending();
        const running = isAssistantRunning();
        setCheckedSilently(running);
        applyRunningVisual(running);
        if (failed && running !== wanted) {
            Main.notify(
                'Cursor Voice CLI',
                _('Could not start or stop the assistant. Check Extension settings and ~/.local/bin/cursor-voice-cli'),
            );
        }
    };

    const startPending = wantRunning => {
        clearPending();
        pendingWant = wantRunning;
        setCheckedSilently(wantRunning);
        applyRunningVisual(wantRunning);

        pendingPollId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, PENDING_POLL_MS, () => {
            if (isAssistantRunning() === pendingWant) {
                finishPending(false);
                return GLib.SOURCE_REMOVE;
            }
            return GLib.SOURCE_CONTINUE;
        });

        pendingTimeoutId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, PENDING_TIMEOUT_MS, () => {
            finishPending(true);
            return GLib.SOURCE_REMOVE;
        });
    };

    const onClicked = () => {
        if (syncing || pendingWant !== null)
            return;

        const wantRunning = !isAssistantRunning();
        if (!spawnToggle(extension)) {
            syncFromSocket();
            return;
        }
        startPending(wantRunning);
    };

    toggle._cursorVoiceClickId = toggle.connect('clicked', onClicked);

    toggle._cursorVoicePollId = GLib.timeout_add_seconds(
        GLib.PRIORITY_DEFAULT,
        2,
        () => {
            syncFromSocket();
            return GLib.SOURCE_CONTINUE;
        },
    );

    toggle._cursorVoiceDestroy = () => {
        clearPending();
        if (toggle._cursorVoicePollId) {
            GLib.source_remove(toggle._cursorVoicePollId);
            toggle._cursorVoicePollId = 0;
        }
        if (toggle._cursorVoiceClickId) {
            toggle.disconnect(toggle._cursorVoiceClickId);
            toggle._cursorVoiceClickId = 0;
        }
    };

    syncFromSocket();
    return toggle;
}

function createVoiceIndicator(extension) {
    const indicator = new SystemIndicator();
    const toggle = createVoiceToggle(extension);
    indicator.quickSettingsItems.push(toggle);
    indicator._cursorVoiceToggle = toggle;
    return indicator;
}

export default class CursorVoiceCliExtension extends Extension {
    enable() {
        this._indicator = createVoiceIndicator(this);
        Main.panel.statusArea.quickSettings.addExternalIndicator(this._indicator);
        log('Cursor Voice CLI: Quick Settings toggle registered');
    }

    disable() {
        if (!this._indicator)
            return;

        const toggle = this._indicator._cursorVoiceToggle;
        if (toggle?._cursorVoiceDestroy)
            toggle._cursorVoiceDestroy();

        this._indicator.quickSettingsItems.forEach(item => item.destroy());
        this._indicator.destroy();
        this._indicator = null;
    }
}
