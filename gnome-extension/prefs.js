import Adw from 'gi://Adw';
import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

export default class CursorVoiceCliPreferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const settings = this.getSettings();

        const page = new Adw.PreferencesPage({
            title: 'Cursor Voice CLI',
            icon_name: 'audio-input-microphone-symbolic',
        });
        window.add(page);

        const group = new Adw.PreferencesGroup({
            title: 'Launcher',
            description: 'Used by the Quick Settings toggle (system menu)',
        });
        page.add(group);

        const launchRow = new Adw.EntryRow({title: 'Start command'});
        launchRow.text = settings.get_string('launch-command');
        launchRow.connect('changed', () => {
            settings.set_string('launch-command', launchRow.text.trim());
        });
        settings.connect('changed::launch-command', () => {
            launchRow.text = settings.get_string('launch-command');
        });
        group.add(launchRow);

        const scriptRow = new Adw.EntryRow({title: 'Toggle script (optional)'});
        scriptRow.text = settings.get_string('toggle-script');
        scriptRow.connect('changed', () => {
            settings.set_string('toggle-script', scriptRow.text.trim());
        });
        settings.connect('changed::toggle-script', () => {
            scriptRow.text = settings.get_string('toggle-script');
        });
        group.add(scriptRow);
    }
}
