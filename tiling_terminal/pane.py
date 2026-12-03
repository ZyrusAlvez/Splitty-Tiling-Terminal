"""One terminal pane: a VTE terminal running the user's shell."""

import os
import pwd

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Vte', '3.91')

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango, Vte  # noqa: E402

from tiling_terminal import banner, sysinfo  # noqa: E402

# GNOME's terminal palette. Index 0-7 normal, 8-15 bright.
PALETTE = [
    '#241f31', '#c01c28', '#2ec27e', '#f5c211', '#1e78e4', '#9841bb', '#0ab9dc', '#c0bfbc',
    '#5e5c64', '#ed333b', '#57e389', '#f8e45c', '#51a1ff', '#c061cb', '#4fd2fd', '#f6f5f4',
]
DARK = ('#ffffff', '#1e1e1e')  # foreground, background
LIGHT = ('#1e1e1e', '#ffffff')

# A new window's first pane opens with a hardware summary above the prompt.
# Set SHOW_HARDWARE to False to turn it off.
SHOW_HARDWARE = True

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

    def __init__(self, cwd=None, command=None, show_banner=False):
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

        self._argv = command or [user_shell()]
        self._banner = None  # summaries, while the banner may be redrawn
        self._banner_size = None  # (cols, rows) it was last laid out for
        self._banner_end = 0  # lines it takes, with the blank line under it
        self._extra = None  # (width, height) of the pane not taken by the grid
        self._allocated = None
        if show_banner and SHOW_HARDWARE:
            self._banner = self._summaries()
            self.terminal.connect('commit', self._on_commit)
            # The shell starts once the pane has its real size, so the banner
            # can be laid out for it and goes above the first prompt.
            self._pending_spawn = (cwd, command)
        else:
            self._pending_spawn = None
            self._spawn(cwd, command)

    # --- shell -------------------------------------------------------------

    def _spawn(self, cwd, command=None):
        """Start `command` (a list), or the user's shell."""
        argv = command or [user_shell()]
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

    # --- banner ------------------------------------------------------------

    def _summaries(self):
        try:
            values = sysinfo.readings()
            return [banner.Block(sysinfo.summary(values, detail=d)) for d in (True, False)]
        except Exception:  # a strange /proc or /sys must not stop the terminal opening
            return []

    def _draw_banner(self, cols, rows):
        """Clear the pane and draw the banner laid out for `cols` x `rows`.

        Called only before anything else is on screen but the prompt, and
        just before the shell learns the new size: shells redraw their prompt
        when the size changes, so it reappears under the banner.
        """
        if self._banner is None or (cols, rows) == self._banner_size:
            return
        self._banner_size = (cols, rows)
        lines = banner.layout(cols, rows, self._banner)
        text = '\x1b[H\x1b[J'  # home, and erase the screen
        if lines:
            text += '\r\n'.join(line + banner.RESET for line in lines) + '\r\n\r\n'
        self.terminal.feed(text.encode())
        self._banner_end = len(lines) + 1 if lines else 0

    def _shell_wrote_more(self):
        """Whether there's more on screen than the banner and a prompt."""
        text = self.terminal.get_text_format(Vte.Format.TEXT) or ''
        return text.rstrip().count('\n') + 1 > self._banner_end + 2

    def _on_commit(self, *_):
        # Typing or pasting: the pane is the user's now, so the banner is no
        # longer laid out again.
        self._banner = None

    def place(self, width, height, transform):
        """Allocate the pane at `width` x `height` (Tiles calls this).

        While the banner may still be redrawn, it is laid out again for the
        new size first, so it never wraps.
        """
        resized = (width, height) != self._allocated
        if resized and self._banner is not None and self._extra is not None:
            if self._shell_wrote_more():
                self._banner = None
            else:
                cw, ch = self.terminal.get_char_width(), self.terminal.get_char_height()
                self._draw_banner(max((width - self._extra[0]) // cw, 1),
                                  max((height - self._extra[1]) // ch, 1))
        self.allocate(width, height, -1, transform)
        if resized:
            self._allocated = (width, height)
            cols, rows = self.terminal.get_column_count(), self.terminal.get_row_count()
            self._extra = (width - cols * self.terminal.get_char_width(),
                           height - rows * self.terminal.get_char_height())
            if self._pending_spawn is not None:
                GLib.idle_add(self._first_start)

    def _first_start(self):
        if self._pending_spawn is not None:
            cwd, command = self._pending_spawn
            self._pending_spawn = None
            self._draw_banner(self.terminal.get_column_count(), self.terminal.get_row_count())
            self._spawn(cwd, command)
        return GLib.SOURCE_REMOVE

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
