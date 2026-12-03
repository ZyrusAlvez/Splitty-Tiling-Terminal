"""The dwindle layout: a binary tree of splits whose leaves are panes.

A new pane always splits an existing one in two. Which way a split divides
its space is decided at layout time from the shape of that space: wider than
tall splits side by side, otherwise top and bottom. Keep splitting and the
panes spiral inwards, like Hyprland's dwindle layout.

No GTK in here, so it can be tested on its own.
"""

from dataclasses import dataclass

MIN_RATIO = 0.1


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    @property
    def right(self):
        return self.x + self.width

    @property
    def bottom(self):
        return self.y + self.height

    def contains(self, x, y):
        return self.x <= x < self.right and self.y <= y < self.bottom


class Leaf:
    def __init__(self, item):
        self.item = item
        self.parent = None


class Split:
    def __init__(self, a, b):
        self.a = a
        self.b = b
        self.ratio = 0.5  # share of the space that goes to `a`
        self.parent = None
        # Set by layout(): the space this split divided, and how.
        self.rect = None
        self.horizontal = True  # True: a | b, False: a over b
        a.parent = self
        b.parent = self

    def divider(self, gap):
        """The strip between a and b, as laid out last."""
        ra, _ = split_rect(self.rect, self.horizontal, self.ratio, gap)
        if self.horizontal:
            return Rect(ra.right, self.rect.y, gap, self.rect.height)
        return Rect(self.rect.x, ra.bottom, self.rect.width, gap)


class DwindleTree:
    def __init__(self):
        self.root = None
        self._leaves = {}  # item -> Leaf, in insertion order

    def __len__(self):
        return len(self._leaves)

    def __contains__(self, item):
        return item in self._leaves

    def items(self):
        return list(self._leaves)

    def in_order(self):
        """Items in tree order, which reads left to right, top to bottom."""
        return list(_items_under(self.root)) if self.root else []

    def cycle(self, item, step):
        """The item `step` places after `item` in tree order, wrapping round."""
        order = self.in_order()
        if not order:
            return None
        if item not in order:
            return order[0]
        return order[(order.index(item) + step) % len(order)]

    def insert(self, item, target=None):
        """Add `item` by splitting `target`, or the newest item without one."""
        if item in self._leaves:
            return
        leaf = Leaf(item)
        existing = self._leaves.get(target)
        if existing is None and self._leaves:
            existing = list(self._leaves.values())[-1]
        self._leaves[item] = leaf

        if existing is None:
            self.root = leaf
        else:
            parent = existing.parent
            self._replace(existing, Split(existing, leaf), parent)

    def swap(self, a, b):
        """Put `a` where `b` is and `b` where `a` is, each taking the other's size."""
        if a is b or a not in self._leaves or b not in self._leaves:
            return
        la, lb = self._leaves[a], self._leaves[b]
        la.item, lb.item = b, a
        self._leaves[a], self._leaves[b] = lb, la

    def remove(self, item):
        """Remove `item`; its sibling takes over the space they shared."""
        leaf = self._leaves.pop(item, None)
        if leaf is None:
            return
        parent = leaf.parent
        if parent is None:
            self.root = None
        else:
            sibling = parent.b if parent.a is leaf else parent.a
            self._replace(parent, sibling, parent.parent)

    def sibling_items(self, item):
        """Items in the subtree that shares a split with `item`."""
        leaf = self._leaves.get(item)
        if leaf is None or leaf.parent is None:
            return []
        other = leaf.parent.b if leaf.parent.a is leaf else leaf.parent.a
        return list(_items_under(other))

    def layout(self, rect, gap=0):
        """Map each item to a Rect filling `rect`, `gap` apart."""
        out = {}
        if self.root is not None:
            self._layout_node(self.root, rect, gap, out)
        return out

    def splits(self):
        """Every split, as laid out last (for dragging dividers)."""
        out = []
        stack = [self.root] if self.root else []
        while stack:
            node = stack.pop()
            if isinstance(node, Split):
                out.append(node)
                stack += [node.a, node.b]
        return out

    def set_divider(self, split, position, gap):
        """Move `split`'s divider so side a ends at `position`."""
        start = split.rect.x if split.horizontal else split.rect.y
        length = (split.rect.width if split.horizontal else split.rect.height) - gap
        if length > 0:
            split.ratio = min(max((position - start) / length, MIN_RATIO), 1 - MIN_RATIO)

    def _layout_node(self, node, rect, gap, out):
        if isinstance(node, Leaf):
            out[node.item] = rect
            return
        node.rect = rect
        node.horizontal = rect.width >= rect.height
        ra, rb = split_rect(rect, node.horizontal, node.ratio, gap)
        self._layout_node(node.a, ra, gap, out)
        self._layout_node(node.b, rb, gap, out)

    def _replace(self, old, new, parent):
        new.parent = parent
        if parent is None:
            self.root = new
        elif parent.a is old:
            parent.a = new
        else:
            parent.b = new


def _items_under(node):
    if isinstance(node, Leaf):
        yield node.item
    else:
        yield from _items_under(node.a)
        yield from _items_under(node.b)


def split_rect(rect, horizontal, ratio, gap):
    """Divide `rect` in two, `gap` apart, giving `ratio` of it to the first."""
    if horizontal:
        wa = round((rect.width - gap) * ratio)
        return (Rect(rect.x, rect.y, wa, rect.height),
                Rect(rect.x + wa + gap, rect.y, rect.width - wa - gap, rect.height))
    ha = round((rect.height - gap) * ratio)
    return (Rect(rect.x, rect.y, rect.width, ha),
            Rect(rect.x, rect.y + ha + gap, rect.width, rect.height - ha - gap))


def halves(rect, gap):
    """The two rects `rect` would be split into."""
    return split_rect(rect, rect.width >= rect.height, 0.5, gap)


def neighbour(rects, item, dx, dy):
    """The item next to `item` in direction (dx, dy), e.g. (1, 0) for right.

    Picks the nearest rect lying on that side, preferring ones that line up
    with `item` along the other axis.
    """
    here = rects.get(item)
    if here is None:
        return None
    cx, cy = here.x + here.width / 2, here.y + here.height / 2
    best, best_score = None, None
    for other, r in rects.items():
        if other is item:
            continue
        if dx > 0 and r.x < here.right - 1 or dx < 0 and r.right > here.x + 1:
            continue
        if dy > 0 and r.y < here.bottom - 1 or dy < 0 and r.bottom > here.y + 1:
            continue
        ox, oy = r.x + r.width / 2, r.y + r.height / 2
        if dx:
            across = _gap_between(here.y, here.bottom, r.y, r.bottom)
            edge = r.x - here.right if dx > 0 else here.x - r.right
            offset = abs(oy - cy)
        else:
            across = _gap_between(here.x, here.right, r.x, r.right)
            edge = r.y - here.bottom if dy > 0 else here.y - r.bottom
            offset = abs(ox - cx)
        # Lined up first, then nearest edge, then most centred; ties go to
        # the older pane.
        score = (across, round(edge), offset)
        if best_score is None or score < best_score:
            best, best_score = other, score
    return best


def _gap_between(a0, a1, b0, b1):
    """0 if the spans overlap, else how far apart they are."""
    return max(b0 - a1, a0 - b1, 0)
