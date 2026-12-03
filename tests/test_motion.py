import unittest

from tiling_terminal.motion import HYPRLAND, cubic_bezier, lerp_rect, shrink
from tiling_terminal.tree import Rect


class MotionTest(unittest.TestCase):
    def test_bezier_ends(self):
        for ease in (HYPRLAND, cubic_bezier(0.25, 0.1, 0.25, 1)):
            self.assertEqual(ease(0), 0)
            self.assertEqual(ease(1), 1)

    def test_linear_bezier_is_linear(self):
        linear = cubic_bezier(1 / 3, 1 / 3, 2 / 3, 2 / 3)
        for x in (0.1, 0.5, 0.9):
            self.assertAlmostEqual(linear(x), x, places=4)

    def test_css_ease_matches_known_value(self):
        # CSS `ease` at x=0.5 is about 0.8024.
        self.assertAlmostEqual(cubic_bezier(0.25, 0.1, 0.25, 1)(0.5), 0.8024, places=3)

    def test_hyprland_curve_is_fast_and_overshoots(self):
        self.assertGreater(HYPRLAND(0.2), 0.8)
        self.assertGreater(max(HYPRLAND(x / 100) for x in range(100)), 1.0)

    def test_rects(self):
        a, b = Rect(0, 0, 100, 100), Rect(100, 50, 200, 100)
        self.assertEqual(lerp_rect(a, b, 0.5), Rect(50, 25, 150, 100))
        self.assertEqual(shrink(Rect(0, 0, 100, 50), 0.5), Rect(25, 12.5, 50, 25))


if __name__ == '__main__':
    unittest.main()
