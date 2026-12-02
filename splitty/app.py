import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, Gio  # noqa: E402

from splitty import APP_ID  # noqa: E402
from splitty.window import SplittyWindow  # noqa: E402


class SplittyApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.NON_UNIQUE)

    def do_activate(self):
        SplittyWindow(self).present()


def main():
    return SplittyApp().run(None)
