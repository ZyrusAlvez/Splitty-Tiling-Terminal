"""The Splitty window."""

import os

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from splitty.pane import Pane  # noqa: E402


class SplittyWindow(Adw.ApplicationWindow):
    def __init__(self, app, cwd=None):
        super().__init__(application=app, default_width=1000, default_height=640)

        self._title = Adw.WindowTitle()
        header = Adw.HeaderBar(title_widget=self._title)
        view = Adw.ToolbarView(top_bar_style=Adw.ToolbarStyle.FLAT)
        view.add_top_bar(header)
        self.set_content(view)

        self.pane = Pane(cwd)
        self.pane.connect('exited', lambda _p: self.close())
        self.pane.connect('title-changed', lambda _p: self._update_title())
        view.set_content(self.pane)

        self._add_shortcuts()
        self._update_title()
        self.pane.terminal.grab_focus()

    def focused_pane(self):
        return self.pane

    def _update_title(self):
        pane = self.focused_pane()
        title = pane.title()
        self._title.set_title(title)
        cwd = pane.cwd()
        home = GLib.get_home_dir()
        if cwd and (cwd == home or cwd.startswith(home + os.sep)):
            cwd = '~' + cwd[len(home):]
        self._title.set_subtitle(cwd or '')
        self.set_title(title)

    # --- shortcuts ---------------------------------------------------------

    def _add_shortcuts(self):
        # Capture phase, so the terminal doesn't swallow them first.
        controller = Gtk.ShortcutController(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        for accels, callback in self._shortcuts():
            trigger = Gtk.ShortcutTrigger.parse_string(accels)
            action = Gtk.CallbackAction.new(lambda *_a, cb=callback: cb() or True)
            controller.add_shortcut(Gtk.Shortcut.new(trigger, action))
        self.add_controller(controller)

    def _shortcuts(self):
        pane = self.focused_pane
        return [
            ('<Control><Shift>c', lambda: pane().copy()),
            ('<Control><Shift>v', lambda: pane().paste()),
            ('<Control>plus|<Control>equal', lambda: pane().zoom(1)),
            ('<Control>minus', lambda: pane().zoom(-1)),
            ('<Control>0', lambda: pane().zoom(0)),
        ]
