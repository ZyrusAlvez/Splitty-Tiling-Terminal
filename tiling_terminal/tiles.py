"""The pane area: lays terminal panes out in a dwindle tree, animated.

Each pane is always allocated at its final size, so its shell is resized
once. While it animates, it is drawn stretched from where it was to where it
is going, the way Hyprland animates windows.
"""

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import Gdk, GLib, Graphene, Gsk, Gtk  # noqa: E402

from tiling_terminal.motion import HYPRLAND, lerp, lerp_rect, shrink  # noqa: E402
from tiling_terminal.tree import DwindleTree, Rect, halves  # noqa: E402

GAP = 6  # between panes, and around them
MIN_WIDTH = 240  # a split that would make a pane smaller is refused
MIN_HEIGHT = 120

DURATION = 0.45  # seconds
POP_SCALE = 0.85  # new panes grow in from this size, closed ones shrink to it
LIFTED_OPACITY = 0.85  # a pane being dragged to a new place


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


class _Move:
    """A pane being dragged: where it started, and how far it has gone."""

    def __init__(self, pane, start):
        self.pane = pane
        self.start = start  # Rect it was drawn at when picked up
        self.dx = self.dy = 0
        self.target = None  # the pane it would swap with if dropped now

    def rect(self):
        return Rect(self.start.x + self.dx, self.start.y + self.dy,
                    self.start.width, self.start.height)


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

        # Super+drag moves a pane. Capture phase, so the terminal under the
        # pointer doesn't start a text selection first.
        self._moving = None  # _Move while a pane is being dragged
        move = Gtk.GestureDrag(button=1, propagation_phase=Gtk.PropagationPhase.CAPTURE)
        move.connect('drag-begin', self._on_move_begin)
        move.connect('drag-update', self._on_move_update)
        move.connect('drag-end', lambda *_: self._drop(swap=True))
        move.connect('cancel', lambda *_: self._drop(swap=False))
        self.add_controller(move)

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
        if self._moving is not None:
            self.set_cursor_from_name('grabbing')
            return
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

    # --- moving panes ------------------------------------------------------

    def _pane_at(self, x, y, exclude=None):
        for pane, rect in self._rects.items():
            if pane is not exclude and rect.contains(x, y):
                return pane
        return None

    def _on_move_begin(self, gesture, x, y):
        pane = None
        if gesture.get_current_event_state() & Gdk.ModifierType.SUPER_MASK:
            pane = self._pane_at(x, y)
        if pane is None:
            gesture.set_state(Gtk.EventSequenceState.DENIED)
            return
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        # Pick it up from wherever it is drawn, even mid-animation.
        self._animations.pop(pane, None)
        self._moving = _Move(pane, self._shown.get(pane, self._rects[pane]))
        pane.insert_before(self, None)  # drawn last, so on top
        self.set_cursor_from_name('grabbing')
        self.queue_allocate()

    def _on_move_update(self, gesture, dx, dy):
        move = self._moving
        if move is None:
            return
        move.dx, move.dy = dx, dy
        _, x, y = gesture.get_start_point()
        target = self._pane_at(x + dx, y + dy, exclude=move.pane)
        if target is not move.target:
            if move.target is not None:
                move.target.remove_css_class('drop-target')
            if target is not None:
                target.add_css_class('drop-target')
            move.target = target
        self.queue_allocate()

    def _drop(self, swap):
        """Put the dragged pane down: swapped with the target, or back home."""
        move, self._moving = self._moving, None
        if move is None:
            return
        if move.target is not None:
            move.target.remove_css_class('drop-target')
            if swap:
                self.tree.swap(move.pane, move.target)
        # Glide from where it was let go.
        self._shown[move.pane] = move.rect()
        self.set_cursor(None)
        self.relayout(animate=True)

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
            if self._moving is not None and pane is self._moving.pane:
                visual = self._moving.rect()
                self._place(pane, rect, visual, LIFTED_OPACITY)
                self._shown[pane] = visual
                continue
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
