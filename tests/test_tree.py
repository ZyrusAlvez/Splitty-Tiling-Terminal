import unittest

from tiling_terminal.tree import DwindleTree, Rect, halves

SCREEN = Rect(0, 0, 1000, 600)


def tree(*names):
    t = DwindleTree()
    for name in names:
        t.insert(name)
    return t


class TreeTest(unittest.TestCase):
    def test_one_pane_fills_the_space(self):
        self.assertEqual(tree('a').layout(SCREEN)['a'], SCREEN)

    def test_second_pane_splits_side_by_side(self):
        r = tree('a', 'b').layout(SCREEN, 10)
        self.assertEqual(r['a'], Rect(0, 0, 495, 600))
        self.assertEqual(r['b'], Rect(505, 0, 495, 600))

    def test_panes_dwindle(self):
        r = tree('a', 'b', 'c').layout(SCREEN)
        self.assertEqual(r['a'], Rect(0, 0, 500, 600))
        self.assertEqual(r['b'], Rect(500, 0, 500, 300))
        self.assertEqual(r['c'], Rect(500, 300, 500, 300))

    def test_the_target_pane_is_the_one_that_splits(self):
        t = tree('a', 'b')
        t.insert('c', target='a')
        r = t.layout(SCREEN)
        self.assertEqual(r['a'], Rect(0, 0, 500, 300))
        self.assertEqual(r['c'], Rect(0, 300, 500, 300))
        self.assertEqual(r['b'], Rect(500, 0, 500, 600))

    def test_closing_gives_the_space_to_the_sibling(self):
        t = tree('a', 'b', 'c')
        self.assertEqual(t.sibling_items('b'), ['c'])
        self.assertEqual(t.sibling_items('a'), ['b', 'c'])
        t.remove('b')
        self.assertEqual(t.layout(SCREEN)['c'], Rect(500, 0, 500, 600))
        t.remove('a')
        self.assertEqual(t.layout(SCREEN)['c'], SCREEN)
        t.remove('c')
        self.assertEqual(len(t), 0)
        self.assertIsNone(t.root)

    def test_dividers_can_be_dragged_within_bounds(self):
        t = tree('a', 'b')
        t.layout(SCREEN, 10)
        [split] = t.splits()
        self.assertEqual(split.divider(10), Rect(495, 0, 10, 600))
        t.set_divider(split, 700, 10)
        self.assertEqual(t.layout(SCREEN, 10)['a'].width, 700)
        t.set_divider(split, 5000, 10)
        self.assertEqual(t.layout(SCREEN, 10)['b'].width, 99)

    def test_halves(self):
        a, b = halves(Rect(0, 0, 400, 600), 0)
        self.assertEqual((a.height, b.height), (300, 300))



class NeighbourTest(unittest.TestCase):
    def setUp(self):
        # a | b over (c | d)
        t = DwindleTree()
        for name in 'abcd':
            t.insert(name)
        self.r = t.layout(SCREEN, 10)

    def test_moves_in_each_direction(self):
        from tiling_terminal.tree import neighbour
        self.assertEqual(neighbour(self.r, 'a', 1, 0), 'b')
        self.assertIn(neighbour(self.r, 'b', 0, 1), ('c', 'd'))  # both sit under b
        self.assertEqual(neighbour(self.r, 'c', 1, 0), 'd')
        self.assertEqual(neighbour(self.r, 'd', -1, 0), 'c')
        self.assertEqual(neighbour(self.r, 'c', -1, 0), 'a')
        self.assertEqual(neighbour(self.r, 'd', 0, -1), 'b')

    def test_nothing_beyond_the_edge(self):
        from tiling_terminal.tree import neighbour
        self.assertIsNone(neighbour(self.r, 'a', -1, 0))
        self.assertIsNone(neighbour(self.r, 'b', 0, -1))


class CycleTest(unittest.TestCase):
    def test_goes_in_tree_order_and_wraps(self):
        t = tree('a', 'b')
        t.insert('c', target='a')  # a, c on the left; b on the right
        self.assertEqual(t.in_order(), ['a', 'c', 'b'])
        self.assertEqual(t.cycle('a', 1), 'c')
        self.assertEqual(t.cycle('b', 1), 'a')
        self.assertEqual(t.cycle('a', -1), 'b')

    def test_one_pane_stays_put(self):
        self.assertEqual(tree('a').cycle('a', 1), 'a')

    def test_empty_tree(self):
        self.assertIsNone(tree().cycle('a', 1))


class SwapTest(unittest.TestCase):
    def test_two_panes_trade_places(self):
        t = tree('a', 'b')
        before = t.layout(SCREEN, 10)
        t.swap('a', 'b')
        after = t.layout(SCREEN, 10)
        self.assertEqual(after['a'], before['b'])
        self.assertEqual(after['b'], before['a'])

    def test_each_takes_the_others_size(self):
        t = tree('a', 'b', 'c')  # a | (b over c)
        before = t.layout(SCREEN)
        t.swap('a', 'c')
        after = t.layout(SCREEN)
        self.assertEqual(after['a'], before['c'])
        self.assertEqual(after['c'], before['a'])
        self.assertEqual(after['b'], before['b'])

    def test_tree_still_works_after_a_swap(self):
        t = tree('a', 'b', 'c')
        t.swap('a', 'c')
        self.assertEqual(t.in_order(), ['c', 'b', 'a'])
        self.assertEqual(t.sibling_items('a'), ['b'])
        t.remove('c')
        self.assertEqual(t.layout(SCREEN)['b'], Rect(0, 0, 500, 600))
        self.assertEqual(t.layout(SCREEN)['a'], Rect(500, 0, 500, 600))

    def test_ignores_itself_and_unknown_items(self):
        t = tree('a', 'b')
        before = t.layout(SCREEN)
        t.swap('a', 'a')
        t.swap('a', 'z')
        self.assertEqual(t.layout(SCREEN), before)


if __name__ == '__main__':
    unittest.main()
