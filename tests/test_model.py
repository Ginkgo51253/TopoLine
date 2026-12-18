# -*- coding: utf-8 -*-
import unittest
from test_geometry import Plane, square, Problem
from topoline.model import Sketch, edge


class Editing(unittest.TestCase):
    def setUp(self):
        self.s = s = Sketch(Plane())
        for p in square:
            s.append(p)
        self.r = s.append(node=1)

    def test_chain(self):
        s = self.s
        s.append(node=1)
        s.append((-1., 0., 0.))
        s.back()
        s.cancel()
        self.assertEqual(4, len(s.points))
        self.assertEqual(4, len(s.edges))
        node = s.split((1, 2), (1., 0., 0.))
        self.assertEqual(5, len(self.r.loop))
        s.erase([node], [])
        self.assertIn((1, 2), s.edges)
        self.assertEqual(4, len(self.r.loop))
        s.erase([], [(2, 3)])
        self.assertFalse(s.regions)
        self.assertEqual(3, len(s.edges))

    def test_protection(self):
        s, r = self.s, self.r
        r.visible = False
        self.assertEqual((set(), set()), s.visible())
        self.assertRaises(Problem, s.output)
        r.visible, r.locked = True, True
        for fn, args in ((s.move, (1, square[1])), (s.erase, ([1], [])),
                         (s.remove, ()), (s.split, ((1,2), square[0])), (s.rebuild, ())):
            self.assertRaises(Problem, fn, *args)
        s.relax(square[0], 10, .3, lambda p: True)
        self.assertEqual(0, r.grid.version)
        s.rebuild((4, True, 35))
        self.assertEqual(64, len(s.output()[1]))
        r.locked = False
        s.rebuild()
        self.assertEqual(16, len(s.output()[1]))
        s.remove()
        self.assertEqual(4, len(s.edges))
        for i in range(1, 5):
            s.append(node=i)
        self.assertEqual('A2', s.finish().name)

    def test_mirror_merge(self):
        s = self.s
        s.relax(square[1], 1, .3, lambda p: True)
        self.assertEqual(1, self.r.grid.version)
        s.mirror(0)
        self.assertEqual(128, len(s.output()[1]))
        s.selected.add('A1')
        r = s.merge()
        self.assertEqual(6, len(r.loop))
        self.assertEqual(1, len(s.regions))
        self.assertNotIn(edge(1,4), s.edges)

    def test_transaction(self):
        s = self.s
        self.assertRaises(Problem, s.move, 1, square[2])
        self.assertEqual(square[0], s.points[1])
        for p in square:
            s.append((p[0]+4, p[1], 0.))
        s.finish()
        s.selected.add('A1')
        self.assertRaises(Problem, s.merge)
        self.assertEqual(2, len(s.regions))
        self.assertEqual(8, len(s.edges))

    def test_failed_second_patch_preserves_first(self):
        s = self.s
        other = s.mirror(0)[0]
        first = self.r.grid

        def reject(*args):
            raise Problem('project')

        other.grid.relax = reject
        self.assertRaises(Problem, s.relax, square[0], 10, .3, lambda p: True)
        self.assertIs(self.r.grid, first)
        self.assertEqual(first.version, 0)


if __name__ == '__main__':
    unittest.main()
