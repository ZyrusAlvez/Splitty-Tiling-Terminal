import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

import os  # noqa: E402
import sys  # noqa: E402

from gi.repository import Adw, Gdk, Gio, Gtk  # noqa: E402

from splitty import APP_ID  # noqa: E402
from splitty.cli import parse_args  # noqa: E402
from splitty.window import SplittyWindow  # noqa: E402


class SplittyApp(Adw.Application):
    """One Splitty for the whole session.

    Launching it again (the terminal shortcut, the dock, "Open in
    Terminal") reaches the running Splitty, which splits its window instead
    of opening another one.
    """

    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

    def do_startup(self):
        Adw.Application.do_startup(self)
        css = Gtk.CssProvider()
        css.load_from_path(os.path.join(os.path.dirname(__file__), 'style.css'))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_command_line(self, command_line):
        cwd, command = parse_args(command_line.get_arguments()[1:])
        window = self.get_active_window()
        if window is None:
            # Start where it was launched from (home, from the app grid).
            window = SplittyWindow(self, cwd=cwd or command_line.get_cwd() or os.getcwd(),
                                   command=command)
        else:
            window.split(cwd=cwd, command=command)
        window.present()
        return 0

    def do_activate(self):
        # Opened over D-Bus without arguments: same as a plain launch.
        window = self.get_active_window()
        if window is None:
            SplittyWindow(self, cwd=os.path.expanduser('~')).present()
        else:
            window.split()
            window.present()


def main():
    return SplittyApp().run(sys.argv)
