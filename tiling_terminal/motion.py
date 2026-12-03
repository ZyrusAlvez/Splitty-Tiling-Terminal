"""Easing and interpolation for pane animations. No GTK in here."""

from tiling_terminal.tree import Rect


def cubic_bezier(x1, y1, x2, y2):
    """A CSS-style cubic-bezier(x1, y1, x2, y2) easing function on [0, 1]."""
    def coord(t, a, b):
        # Bezier through 0, a, b, 1.
        u = 1 - t
        return 3 * u * u * t * a + 3 * u * t * t * b + t ** 3

    def slope(t, a, b):
        u = 1 - t
        return 3 * u * u * a + 6 * u * t * (b - a) + 3 * t * t * (1 - b)

    def ease(x):
        if x <= 0:
            return 0.0
        if x >= 1:
            return 1.0
        # Find t where the curve's x is `x` (Newton, then bisection).
        t = x
        for _ in range(8):
            d = slope(t, x1, x2)
            if abs(d) < 1e-6:
                break
            t -= (coord(t, x1, x2) - x) / d
        if not 0 <= t <= 1 or abs(coord(t, x1, x2) - x) > 1e-4:
            lo, hi = 0.0, 1.0
            for _ in range(40):
                t = (lo + hi) / 2
                if coord(t, x1, x2) < x:
                    lo = t
                else:
                    hi = t
        return coord(t, y1, y2)

    return ease


# Hyprland's default curve: quick start, a touch of overshoot, gentle stop.
HYPRLAND = cubic_bezier(0.05, 0.9, 0.1, 1.05)


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_rect(a, b, t):
    return Rect(lerp(a.x, b.x, t), lerp(a.y, b.y, t),
                lerp(a.width, b.width, t), lerp(a.height, b.height, t))


def shrink(rect, factor):
    """`rect` scaled by `factor` around its centre."""
    w, h = rect.width * factor, rect.height * factor
    return Rect(rect.x + (rect.width - w) / 2, rect.y + (rect.height - h) / 2, w, h)
