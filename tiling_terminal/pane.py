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

# A new window's first pane opens with a banner above the prompt: the logo
# (the sizes in the logo/ folder; tools/make_logo.py makes them from an SVG)
# and a hardware summary beside it. Set SHOW_HARDWARE to False to show only the
# logo, or SHOW_LOGO to False to show neither.
SHOW_LOGO = True
SHOW_HARDWARE = True
# The logo turns once every this many seconds, for as long as it's on screen.
# It stays still with GNOME's Reduce Animation on.
TURN_SECONDS = 8.0
# Under a full-screen program (vim, htop) the logo waits, and carries on when
# you quit it; after this long it stops for good.
GIVE_UP_SECONDS = 20 * 60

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

    def __init__(self, cwd=None, command=None, logo=False):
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
        self._banner = None  # (logos, summaries) while the banner may be redrawn
        self._banner_size = None  # (cols, rows) it was last laid out for
        self._banner_end = 0  # lines it takes, with the blank line under it
        self._laid_out = None  # the banner.Banner on screen
        self._frame = 0  # the logo frame on screen
        self._spin_id = 0
        self._logo_row = None  # buffer row of the logo's top line, once found
        self._screen_top = None  # buffer row at the top of the screen, last tick
        self._hold_until = 0  # no frames before this (monotonic µs): output may be coming
        self._lost_since = 0  # when the logo's rows stopped lining up (monotonic µs)
        self._extra = None  # (width, height) of the pane not taken by the grid
        self._allocated = None
        if logo and SHOW_LOGO:
            self._banner = self._banner_parts()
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

    def _banner_parts(self):
        logos = banner.load_logos()
        summaries = []
        if SHOW_HARDWARE:
            try:
                values = sysinfo.readings()
                summaries = [banner.Block(sysinfo.summary(values, detail=d)) for d in (True, False)]
            except Exception:  # a strange /proc or /sys must not stop the terminal opening
                pass
        return logos, summaries

    def _draw_banner(self, cols, rows):
        """Clear the pane and draw the banner laid out for `cols` x `rows`.

        Called only before anything else is on screen but the prompt, and
        just before the shell learns the new size: shells redraw their prompt
        when the size changes, so it reappears under the banner.
        """
        if self._banner is None or (cols, rows) == self._banner_size:
            return
        self._banner_size = (cols, rows)
        laid_out = banner.layout(cols, rows, *self._banner)
        lines = laid_out.lines
        # Home, and erase the screen in place. (Clearing the scrollback too
        # would renumber VTE's rows, which the spinning logo is tracked by.)
        text = '\x1b[H\x1b[J'
        if lines:
            text += '\r\n'.join(line + banner.RESET for line in lines) + '\r\n\r\n'
        self.terminal.feed(text.encode())
        self._banner_end = len(lines) + 1 if lines else 0
        self._laid_out = laid_out
        self._frame = 0
        self._logo_row = self._screen_top = None
        if laid_out.logo is not None and len(laid_out.logo.frames) > 1 and not self._spin_id \
                and self.get_settings().get_property('gtk-enable-animations'):
            interval = round(TURN_SECONDS * 1000 / len(laid_out.logo.frames))
            self._spin_id = GLib.timeout_add(interval, self._spin)

    # The logo keeps turning while you work. It's found by its row in VTE's
    # buffer, and each frame is drawn only after checking that the previous
    # frame is still exactly there: so it pauses under full-screen programs
    # like vim, and never draws over anything else.

    def _row_text(self, row, width):
        text = self.terminal.get_text_range_format(Vte.Format.TEXT, row, 0, row, width)[0] or ''
        return text.split('\n')[0][:width].rstrip()

    def _logo_in_place(self, first):
        """Whether the logo's rows from `first` on show the frame drawn last."""
        logo = self._laid_out.logo
        lines = logo.frames[self._frame]
        return all(self._row_text(self._logo_row + i, logo.width) == lines[i].rstrip()
                   for i in range(first, logo.height))

    def _spin(self):
        logo = self._laid_out.logo if self._laid_out else None
        if self.get_parent() is None or logo is None:
            self._spin_id = 0
            return GLib.SOURCE_REMOVE
        if not self.get_mapped() or GLib.get_monotonic_time() < self._hold_until:
            return GLib.SOURCE_CONTINUE

        terminal = self.terminal
        rows = terminal.get_row_count()
        top = round(terminal.get_vadjustment().get_upper() / terminal.get_char_height()) - rows
        cursor = terminal.get_cursor_position()[1]
        if not top <= cursor < top + rows:
            # The rows don't line up: a full-screen program (vim, htop) is
            # open, or the scrollback was cleared (`clear` does this) and the
            # logo with it. VTE shows both the same way; a program ends and
            # the rows line up again, a clear never does.
            now = GLib.get_monotonic_time()
            self._lost_since = self._lost_since or now
            if now - self._lost_since > GIVE_UP_SECONDS * 1_000_000:
                self._spin_id = 0
                return GLib.SOURCE_REMOVE
            return GLib.SOURCE_CONTINUE
        self._lost_since = 0
        if self._logo_row is None:
            # Just drawn: wait until the terminal has shown it, then note its row.
            self._logo_row = top + self._laid_out.logo_top
            if not self._logo_in_place(0):
                self._logo_row = None
                return GLib.SOURCE_CONTINUE
        if top != self._screen_top:
            self._screen_top = top  # output is scrolling past: wait for it to settle
            return GLib.SOURCE_CONTINUE

        screen_row = self._logo_row - top  # of the logo's top line; negative once scrolled up
        if screen_row + logo.height <= 0:
            self._spin_id = 0  # scrolled out of sight for good
            return GLib.SOURCE_REMOVE
        first = max(0, -screen_row)
        if logo.width > terminal.get_column_count() or not self._logo_in_place(first):
            return GLib.SOURCE_CONTINUE  # covered, or a full-screen program is open

        self._frame = (self._frame + 1) % len(logo.frames)
        text = '\x1b7\x1b[0m'  # save the cursor and its colours; plain text
        for i in range(first, logo.height):
            text += f'\x1b[{screen_row + i + 1};1H{logo.frames[self._frame][i]}'
        terminal.feed((text + '\x1b8').encode())  # and put the cursor back
        return GLib.SOURCE_CONTINUE

    def _shell_wrote_more(self):
        """Whether there's more on screen than the banner and a prompt."""
        text = self.terminal.get_text_format(Vte.Format.TEXT) or ''
        return text.rstrip().count('\n') + 1 > self._banner_end + 2

    def _on_commit(self, _terminal, text, _size):
        # Typing or pasting: the pane is the user's now, so the banner is no
        # longer laid out again (the logo keeps turning).
        self._banner = None
        if '\r' in text or '\n' in text:
            # Enter: output may scroll the screen any moment, and a frame
            # already sent would land in the wrong place. Wait for it to start.
            self._hold_until = GLib.get_monotonic_time() + 300_000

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
