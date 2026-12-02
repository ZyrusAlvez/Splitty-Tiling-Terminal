import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw  # noqa: E402

from splitty import APP_ID  # noqa: E402


class SplittyApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_activate(self):
        window = Adw.ApplicationWindow(application=self, title='Splitty',
                                       default_width=900, default_height=600)
        window.present()


def main():
    return SplittyApp().run(None)
