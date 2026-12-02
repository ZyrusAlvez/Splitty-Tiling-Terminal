"""One terminal pane: a VTE terminal running the user's shell."""

import os
import pwd

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Vte', '3.91')

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango, Vte  # noqa: E402

# GNOME's terminal palette. Index 0-7 normal, 8-15 bright.
PALETTE = [
    '#241f31', '#c01c28', '#2ec27e', '#f5c211', '#1e78e4', '#9841bb', '#0ab9dc', '#c0bfbc',
    '#5e5c64', '#ed333b', '#57e389', '#f8e45c', '#51a1ff', '#c061cb', '#4fd2fd', '#f6f5f4',
]
DARK = ('#ffffff', '#1e1e1e')  # foreground, background
LIGHT = ('#1e1e1e', '#ffffff')

FONT_SCALES = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.4, 1.6, 1.8, 2.0, 2.5, 3.0]


def _rgba(spec):
    color = Gdk.RGBA()
    color.parse(spec)
    return color


def user_shell():
    return os.environ.get('SHELL') or pwd.getpwuid(os.getuid()).pw_shell or '/bin/sh'


class Pane(Gtk.Box):
    __gsignals__ = {
        'exited': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'focused': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'title-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, cwd=None, command=None):
        super().__init__(css_classes=['pane'], overflow=Gtk.Overflow.HIDDEN)
        self._pid = None

        self.terminal = Vte.Terminal(hexpand=True, vexpand=True,
                                     scrollback_lines=10000,
                                     audible_bell=False,
                                     scroll_unit_is_pixels=True,
                                     enable_fallback_scrolling=True)
        scroller = Gtk.ScrolledWindow(child=self.terminal, hexpand=True, vexpand=True,
                                      hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.append(scroller)

        self.terminal.connect('child-exited', lambda *_: self.emit('exited'))
        self.terminal.connect('termprop-changed', self._on_termprop_changed)
        focus = Gtk.EventControllerFocus()
        focus.connect('enter', lambda *_: self.emit('focused'))
        self.terminal.add_controller(focus)

        self._interface = Gio.Settings.new('org.gnome.desktop.interface')
        self._interface.connect('changed::monospace-font-name', lambda *_: self._apply_font())
        self._apply_font()
        style = Adw.StyleManager.get_default()
        style.connect('notify::dark', lambda *_: self._apply_colors())
        self._apply_colors()

        self._spawn(cwd, command)

    # --- shell -------------------------------------------------------------

    def _spawn(self, cwd, command=None):
        """Start `command` (a list), or the user's shell."""
        argv = command or [user_shell()]
        self._argv = argv
        self.terminal.spawn_async(
            pty_flags=Vte.PtyFlags.DEFAULT,
            working_directory=cwd if cwd and os.path.isdir(cwd) else GLib.get_home_dir(),
            argv=argv,
            envv=None,
            spawn_flags=GLib.SpawnFlags.DEFAULT,
            child_setup=None,
            timeout=-1,
            cancellable=None,
            callback=self._on_spawned,
        )

    def _on_spawned(self, _terminal, pid, error, *_):
        if error is not None:
            self.terminal.feed(f'Could not start {self._argv[0]}: {error.message}\r\n'.encode())
            return
        self._pid = pid

    def cwd(self):
        """The shell's current directory, if it is still running."""
        uri = self.terminal.get_current_directory_uri()
        if uri:
            path, _ = GLib.filename_from_uri(uri)
            return path
        if self._pid:
            try:
                return os.readlink(f'/proc/{self._pid}/cwd')
            except OSError:
                pass
        return None

    def title(self):
        title = self.terminal.get_termprop_string(Vte.TERMPROP_XTERM_TITLE)[0]
        return title or os.path.basename(self._argv[0])

    def _on_termprop_changed(self, _terminal, name):
        if name in (Vte.TERMPROP_XTERM_TITLE, Vte.TERMPROP_CURRENT_DIRECTORY_URI):
            self.emit('title-changed')

    # --- clipboard and zoom ------------------------------------------------

    def copy(self):
        self.terminal.copy_clipboard_format(Vte.Format.TEXT)

    def paste(self):
        self.terminal.paste_clipboard()

    def zoom(self, step):
        scale = self.terminal.get_font_scale()
        if step == 0:
            self.terminal.set_font_scale(1.0)
            return
        nearest = min(range(len(FONT_SCALES)), key=lambda i: abs(FONT_SCALES[i] - scale))
        index = min(max(nearest + step, 0), len(FONT_SCALES) - 1)
        self.terminal.set_font_scale(FONT_SCALES[index])

    # --- looks -------------------------------------------------------------

    def _apply_font(self):
        name = self._interface.get_string('monospace-font-name') or 'Monospace 11'
        self.terminal.set_font(Pango.FontDescription.from_string(name))

    def _apply_colors(self):
        fg, bg = DARK if Adw.StyleManager.get_default().get_dark() else LIGHT
        self.terminal.set_colors(_rgba(fg), _rgba(bg), [_rgba(c) for c in PALETTE])
