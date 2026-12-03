"""The pane area: lays terminal panes out in a dwindle tree, animated.

Each pane is always allocated at its final size, so its shell is resized
once. While it animates, it is drawn stretched from where it was to where it
is going, the way Hyprland animates windows.
"""

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import GLib, Graphene, Gsk, Gtk  # noqa: E402

from tiling_terminal.motion import HYPRLAND, lerp, lerp_rect, shrink  # noqa: E402
from tiling_terminal.tree import DwindleTree, Rect, halves  # noqa: E402

GAP = 6  # between panes, and around them
MIN_WIDTH = 240  # a split that would make a pane smaller is refused
MIN_HEIGHT = 120

DURATION = 0.45  # seconds
POP_SCALE = 0.85  # new panes grow in from this size, closed ones shrink to it


class _Animation:
    def __init__(self, start, end, opacity_from=1.0, opacity_to=1.0):
        self.start = start
        self.end = end
        self.opacity_from = opacity_from
        self.opacity_to = opacity_to
        self.began = None  # frame time (s) of the first frame

    def at(self, now):
        if self.began is None:
            self.began = now
        progress = min((now - self.began) / DURATION, 1.0)
        eased = HYPRLAND(progress)
        rect = lerp_rect(self.start, self.end, eased)
        opacity = lerp(self.opacity_from, self.opacity_to, min(eased, 1.0))
        return rect, opacity, progress >= 1.0


class Tiles(Gtk.Widget):
    __gtype_name__ = 'TilingTerminalTiles'

    def __init__(self):
        super().__init__(hexpand=True, vexpand=True)
        self.tree = DwindleTree()
        self._rects = {}  # pane -> Rect it is laid out at
        self._shown = {}  # pane -> Rect it was last drawn at
        self._animations = {}  # pane -> _Animation
        self._closing = {}  # pane -> (Rect, _Animation), for panes fading out
        self._new = set()  # panes that should pop in
        self._animate_next = False
        self._tick_id = 0
        self._dragging = None  # (split, where its divider started) while dragged

        drag = Gtk.GestureDrag()
        drag.connect('drag-begin', self._on_drag_begin)
        drag.connect('drag-update', self._on_drag_update)
        drag.connect('drag-end', lambda *_: setattr(self, '_dragging', None))
        self.add_controller(drag)
        motion = Gtk.EventControllerMotion()
        motion.connect('motion', self._on_motion)
        self.add_controller(motion)

    # --- panes -------------------------------------------------------------

    def add(self, pane, target=None):
        pane.set_parent(self)
        self.tree.insert(pane, target)
        self._new.add(pane)
        self._animate_next = True
        self.queue_allocate()

    def remove(self, pane):
        self.tree.remove(pane)
        rect = self._rects.pop(pane, None)
        shown = self._shown.pop(pane, rect)
        self._animations.pop(pane, None)
        self._new.discard(pane)

        if rect is not None and self._animations_enabled():
            # Keep it on screen a moment longer to shrink and fade it away.
            pane.set_can_target(False)
            pane.set_can_focus(False)
            pane.terminal.set_can_focus(False)
            self._closing[pane] = (rect, _Animation(shown, shrink(rect, POP_SCALE), 1.0, 0.0))
        else:
            pane.unparent()
        self._animate_next = True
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

    def relayout(self, animate=False):
        self._animate_next = self._animate_next or animate
        self.queue_allocate()

    # --- dragging dividers -------------------------------------------------

    def _split_at(self, x, y):
        """The split whose divider (the gap between its halves) is at x, y."""
        for split in self.tree.splits():
            if split.rect is not None and split.divider(GAP).contains(x, y):
                return split
        return None

    def _on_motion(self, _controller, x, y):
        split = self._dragging[0] if self._dragging else self._split_at(x, y)
        if split is None:
            self.set_cursor(None)
        else:
            self.set_cursor_from_name('col-resize' if split.horizontal else 'row-resize')

    def _on_drag_begin(self, gesture, x, y):
        split = self._split_at(x, y)
        if split is None:
            gesture.set_state(Gtk.EventSequenceState.DENIED)
            return
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        # Move the divider by however far the pointer moves, so it doesn't jump.
        divider = split.divider(GAP)
        self._dragging = (split, divider.x if split.horizontal else divider.y)

    def _on_drag_update(self, _gesture, dx, dy):
        if self._dragging is None:
            return
        split, edge = self._dragging
        self.tree.set_divider(split, edge + (dx if split.horizontal else dy), GAP)
        self.queue_allocate()

    # --- layout ------------------------------------------------------------

    def _area(self, width, height):
        return Rect(GAP, GAP, max(width - 2 * GAP, 1), max(height - 2 * GAP, 1))

    def do_measure(self, orientation, for_size):
        return 1, 400, -1, -1

    def do_size_allocate(self, width, height, baseline):
        self._rects = self.tree.layout(self._area(width, height), GAP)
        animate = self._animate_next and self._animations_enabled()
        self._animate_next = False
        now = self._now()

        for pane, rect in self._rects.items():
            if animate:
                if pane in self._new:
                    self._animations[pane] = _Animation(shrink(rect, POP_SCALE), rect, 0.0, 1.0)
                else:
                    shown = self._shown.get(pane, rect)
                    if shown != rect:
                        self._animations[pane] = _Animation(shown, rect)
            elif pane in self._animations:
                # The window was resized mid-animation: just aim at the new spot.
                self._animations[pane].end = rect
            self._new.discard(pane)

            visual, opacity = rect, 1.0
            animation = self._animations.get(pane)
            if animation is not None:
                visual, opacity, done = animation.at(now)
                if done:
                    del self._animations[pane]
                    visual, opacity = rect, 1.0
            self._place(pane, rect, visual, opacity)
            self._shown[pane] = visual

        for pane, (rect, animation) in list(self._closing.items()):
            visual, opacity, done = animation.at(now)
            if done:
                del self._closing[pane]
                pane.unparent()
            else:
                self._place(pane, rect, visual, opacity)

        if self._animations or self._closing:
            self._ensure_ticking()

    def _place(self, pane, rect, visual, opacity):
        """Allocate `pane` at `rect`'s size, drawn stretched over `visual`."""
        width, height = max(int(rect.width), 1), max(int(rect.height), 1)
        pane.measure(Gtk.Orientation.HORIZONTAL, -1)
        pane.measure(Gtk.Orientation.VERTICAL, -1)
        transform = Gsk.Transform().translate(Graphene.Point().init(visual.x, visual.y))
        if visual.width != width or visual.height != height:
            transform = transform.scale(max(visual.width, 1) / width,
                                        max(visual.height, 1) / height)
        pane.set_opacity(max(min(opacity, 1.0), 0.0))
        pane.place(width, height, transform)

    # --- animation clock ---------------------------------------------------

    def _animations_enabled(self):
        return self.get_mapped() and self.get_settings().get_property('gtk-enable-animations')

    def _now(self):
        clock = self.get_frame_clock()
        time = clock.get_frame_time() if clock else GLib.get_monotonic_time()
        return time / 1_000_000

    def _ensure_ticking(self):
        if not self._tick_id:
            self._tick_id = self.add_tick_callback(self._on_tick)

    def _on_tick(self, _widget, _clock):
        if not self._animations and not self._closing:
            self._tick_id = 0
            return GLib.SOURCE_REMOVE
        self.queue_allocate()
        return GLib.SOURCE_CONTINUE

    def do_dispose(self):
        if self._tick_id:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0
        for pane in self.panes() + list(self._closing):
            pane.unparent()
        self._closing.clear()
        super().do_dispose()
