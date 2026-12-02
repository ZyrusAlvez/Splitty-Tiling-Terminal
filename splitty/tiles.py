"""The pane area: lays terminal panes out in a dwindle tree."""

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import Graphene, Gsk, Gtk  # noqa: E402

from splitty.tree import DwindleTree, Rect, halves  # noqa: E402

GAP = 6  # between panes, and around them
MIN_WIDTH = 240  # a split that would make a pane smaller is refused
MIN_HEIGHT = 120


class Tiles(Gtk.Widget):
    __gtype_name__ = 'SplittyTiles'

    def __init__(self):
        super().__init__(hexpand=True, vexpand=True)
        self.tree = DwindleTree()
        self._rects = {}  # pane -> Rect, as last laid out

    # --- panes -------------------------------------------------------------

    def add(self, pane, target=None):
        pane.set_parent(self)
        self.tree.insert(pane, target)
        self.queue_allocate()

    def remove(self, pane):
        self.tree.remove(pane)
        self._rects.pop(pane, None)
        pane.unparent()
        self.queue_allocate()

    def panes(self):
        return self.tree.items()

    def can_split(self, pane):
        rect = self._rects.get(pane)
        if rect is None:
            return True
        _, new = halves(rect, GAP)
        return new.width >= MIN_WIDTH and new.height >= MIN_HEIGHT

    def rect_of(self, pane):
        return self._rects.get(pane)

    # --- layout ------------------------------------------------------------

    def _area(self, width, height):
        return Rect(GAP, GAP, max(width - 2 * GAP, 1), max(height - 2 * GAP, 1))

    def do_measure(self, orientation, for_size):
        return 1, 400, -1, -1

    def do_size_allocate(self, width, height, baseline):
        self._rects = self.tree.layout(self._area(width, height), GAP)
        for pane, rect in self._rects.items():
            self._place(pane, rect)

    def _place(self, pane, rect):
        pane.measure(Gtk.Orientation.HORIZONTAL, -1)
        pane.measure(Gtk.Orientation.VERTICAL, -1)
        transform = Gsk.Transform().translate(Graphene.Point().init(rect.x, rect.y))
        pane.allocate(max(int(rect.width), 1), max(int(rect.height), 1), -1, transform)

    def do_dispose(self):
        for pane in self.panes():
            pane.unparent()
        super().do_dispose()
