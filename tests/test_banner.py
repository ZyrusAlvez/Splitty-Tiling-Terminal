import unittest

from tiling_terminal.banner import GAP, Block, beside, layout, load_logos, width

RED = '\x1b[31m'


def block(w, h, char='#'):
    return Block([char * w] * h)


class BannerTest(unittest.TestCase):
    def setUp(self):
        self.logos = [block(26, 15), block(16, 9), block(12, 7)]
        self.full, self.compact = block(40, 10, 'f'), block(28, 10, 'c')

    def lines(self, cols, rows, summaries=None):
        if summaries is None:
            summaries = [self.full, self.compact]
        return layout(cols, rows, self.logos, summaries).lines

    def fits(self, lines, cols, rows):
        self.assertTrue(all(width(line) <= cols for line in lines))
        self.assertLessEqual(len(lines), rows - 2)

    def test_width_ignores_colour_codes(self):
        self.assertEqual(width(f'{RED}ab\x1b[0m'), 2)

    def test_beside_centres_the_shorter_side(self):
        self.assertEqual(beside(Block(['ab', 'c', 'de']), Block(['x']), gap=1),
                         ['ab', 'c\x1b[0m  x', 'de'])
        self.assertEqual([width(l) for l in beside(Block(['a']), Block(['x', 'y', 'z']), gap=1)],
                         [3, 3, 3])

    def test_wide_pane_gets_the_biggest_logo_and_full_summary(self):
        out = self.lines(120, 40)
        self.assertEqual(len(out), 15)
        self.assertIn('f' * 40, out[7])
        self.assertTrue(out[0].startswith('#' * 26))

    def test_narrower_pane_shrinks_the_logo_then_the_summary(self):
        out = self.lines(26 + GAP + 28, 40)
        self.assertIn('#' * 26, out[7])
        self.assertIn('c' * 28, out[7])
        out = self.lines(50, 40)
        self.assertIn('#' * 16, ''.join(out))

    def test_narrow_pane_stacks_the_summary_under_the_logo(self):
        out = self.lines(30, 40)
        self.assertEqual(out[0], '#' * 26)
        self.assertEqual(out[-1], 'c' * 28)

    def test_never_wider_or_taller_than_the_pane(self):
        for cols in range(1, 130, 7):
            for rows in range(3, 50, 5):
                self.fits(self.lines(cols, rows), cols, rows)

    def test_logo_only(self):
        self.assertEqual(self.lines(20, 40, []), ['#' * 16] * 9)
        self.assertEqual(self.lines(5, 40, []), [])

    def test_reports_where_the_logo_went(self):
        banner = layout(120, 40, self.logos, [block(40, 5)])
        self.assertIs(banner.logo, self.logos[0])
        self.assertEqual(banner.logo_top, 0)
        tall = block(40, 21)
        banner = layout(120, 40, self.logos, [tall])
        self.assertEqual(banner.logo_top, (21 - 15) // 2)
        self.assertIsNone(layout(30, 40, [], [self.compact]).logo)

    def test_frames_are_padded_to_one_size(self):
        logo = Block(['ab'], [['ab'], ['abcd', 'x'], ['']])
        self.assertEqual((logo.width, logo.height), (4, 2))
        self.assertEqual(logo.frames, [['ab  ', '    '], ['abcd', 'x   '], ['    ', '    ']])
        self.assertEqual(logo.lines, logo.frames[0])

    def test_shipped_logos_load(self):
        logos = load_logos()
        self.assertTrue(logos)
        self.assertTrue(all(len(l.frames) > 1 for l in logos))
        self.assertEqual([l.width for l in logos], sorted((l.width for l in logos), reverse=True))
