import unittest

from tiling_terminal.banner import Block, layout, width

RED = '\x1b[31m'


def block(w, h, char='#'):
    return Block([char * w] * h)


class BannerTest(unittest.TestCase):
    def setUp(self):
        self.full, self.compact = block(40, 10, 'f'), block(28, 10, 'c')

    def lines(self, cols, rows):
        return layout(cols, rows, [self.full, self.compact])

    def test_width_ignores_colour_codes(self):
        self.assertEqual(width(f'{RED}ab\x1b[0m'), 2)

    def test_wide_pane_gets_the_full_summary(self):
        self.assertEqual(self.lines(120, 40), ['f' * 40] * 10)

    def test_narrower_pane_gets_the_compact_summary(self):
        self.assertEqual(self.lines(30, 40), ['c' * 28] * 10)

    def test_too_small_a_pane_gets_nothing(self):
        self.assertEqual(self.lines(20, 40), [])
        self.assertEqual(self.lines(120, 11), [])
        self.assertEqual(layout(120, 40), [])

    def test_never_wider_or_taller_than_the_pane(self):
        for cols in range(1, 130, 7):
            for rows in range(3, 50, 5):
                out = self.lines(cols, rows)
                self.assertTrue(all(width(line) <= cols for line in out))
                self.assertLessEqual(len(out), rows - 2)
