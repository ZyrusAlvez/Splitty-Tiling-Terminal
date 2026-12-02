import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

import os  # noqa: E402

from gi.repository import Adw, Gdk, Gio, Gtk  # noqa: E402

from splitty import APP_ID  # noqa: E402
from splitty.window import SplittyWindow  # noqa: E402


class SplittyApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.NON_UNIQUE)

    def do_startup(self):
        Adw.Application.do_startup(self)
        css = Gtk.CssProvider()
        css.load_from_path(os.path.join(os.path.dirname(__file__), 'style.css'))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        # Start where it was launched from (home, from the app grid).
        SplittyWindow(self, cwd=os.getcwd()).present()


def main():
    return SplittyApp().run(None)
