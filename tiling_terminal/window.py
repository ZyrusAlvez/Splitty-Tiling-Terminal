"""The Tiling Terminal window: one window, many panes."""

import os

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from tiling_terminal.pane import Pane  # noqa: E402
from tiling_terminal.tiles import Tiles  # noqa: E402
from tiling_terminal.tree import neighbour  # noqa: E402


class TilingTerminalWindow(Adw.ApplicationWindow):
    def __init__(self, app, cwd=None, command=None):
        super().__init__(application=app, default_width=1000, default_height=640)

        self._title = Adw.WindowTitle()
        header = Adw.HeaderBar(title_widget=self._title)
        view = Adw.ToolbarView(top_bar_style=Adw.ToolbarStyle.FLAT)
        view.add_top_bar(header)
        self._toasts = Adw.ToastOverlay()
        view.set_content(self._toasts)
        self.set_content(view)

        self.tiles = Tiles()
        self._toasts.set_child(self.tiles)
        self._focused = None

        self._add_shortcuts()
        self._focus(self._new_pane(cwd, command=command, show_banner=command is None))

    # --- panes -------------------------------------------------------------

    def _new_pane(self, cwd=None, target=None, command=None, show_banner=False):
        pane = Pane(cwd, command, show_banner)
        pane.connect('exited', self.close_pane)
        pane.connect('focused', self._on_pane_focused)
        pane.connect('title-changed', lambda p: p is self._focused and self._update_title())
        self.tiles.add(pane, target)
        return pane

    def focused_pane(self):
        return self._focused

    def split(self, cwd=None, command=None):
        """Split the focused pane: the new pane takes the second half.

        It starts in `cwd`, or else where the focused pane is, and runs
        `command`, or else the shell.
        """
        current = self._focused
        if current is not None and not self.tiles.can_split(current):
            self._toasts.add_toast(Adw.Toast(title='Not enough room for another pane', timeout=2))
            return
        if cwd is None and current is not None:
            cwd = current.cwd()
        self._focus(self._new_pane(cwd, target=current, command=command))

    def close_pane(self, pane=None):
        pane = pane or self._focused
        if pane is None or pane not in self.tiles.tree:
            return
        # Focus moves to the pane that takes over the space.
        neighbours = self.tiles.tree.sibling_items(pane)
        self.tiles.remove(pane)
        if not self.tiles.panes():
            self.close()
            return
        if pane is self._focused or self._focused is None:
            self._focused = None
            self._focus(neighbours[0] if neighbours else self.tiles.panes()[-1])

    def focus_towards(self, dx, dy):
        """Move focus to the pane next to the focused one, e.g. (1, 0) for right."""
        rects = {pane: self.tiles.rect_of(pane) for pane in self.tiles.panes()}
        rects = {pane: rect for pane, rect in rects.items() if rect is not None}
        target = neighbour(rects, self._focused, dx, dy)
        if target is not None:
            self._focus(target)

    def focus_cycle(self, step):
        """Move focus to the next pane (step 1) or the previous one (step -1)."""
        target = self.tiles.tree.cycle(self._focused, step)
        if target is not None and target is not self._focused:
            self._focus(target)

    def _focus(self, pane):
        pane.terminal.grab_focus()
        self._on_pane_focused(pane)

    def _on_pane_focused(self, pane):
        if self._focused is pane:
            return
        if self._focused is not None:
            self._focused.remove_css_class('focused')
        self._focused = pane
        pane.add_css_class('focused')
        self._update_title()

    def _update_title(self):
        pane = self._focused
        if pane is None:
            return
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
            ('<Control>t|<Control><Shift>t', self.split),
            ('<Control>w|<Control><Shift>w', self.close_pane),
            ('<Super>Tab', lambda: self.focus_cycle(1)),
            ('<Super><Shift>Tab|<Super><Shift>ISO_Left_Tab', lambda: self.focus_cycle(-1)),
            ('<Alt>Left', lambda: self.focus_towards(-1, 0)),
            ('<Alt>Right', lambda: self.focus_towards(1, 0)),
            ('<Alt>Up', lambda: self.focus_towards(0, -1)),
            ('<Alt>Down', lambda: self.focus_towards(0, 1)),
            ('<Control><Shift>c', lambda: pane().copy()),
            ('<Control><Shift>v', lambda: pane().paste()),
            ('<Control>plus|<Control>equal', lambda: pane().zoom(1)),
            ('<Control>minus', lambda: pane().zoom(-1)),
            ('<Control>0', lambda: pane().zoom(0)),
        ]
