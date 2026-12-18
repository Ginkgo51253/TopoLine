# -*- coding: utf-8 -*-
import os
import sys
import unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from topoline.geometry import build, Problem, normal, patches


class Plane(object):
    size = 10.
    center = (0., 0., 0.)
    name = 'Plate'

    def closest(self, p):
        return p[0], p[1], 0.

    def normal(self, p):
        return 0., 0., 1.


square = [(0., 0., 0.), (2., 0., 0.), (2., 2., 0.), (0., 2., 0.)]


class Geometry(unittest.TestCase):
    def test_rectangle(self):
        for loop in (square, square[::-1]):
            g = build(loop, Plane(), (8, False, 35))
            self.assertEqual((81, 64), (len(g.vertices), len(g.faces)))
            self.assertTrue(all(normal([g.vertices[i] for i in f])[2] > 0 for f in g.faces))
        rect = [(x, 2*y, z) for x, y, z in square]
        self.assertEqual(32, len(build(rect, Plane(), (8, False, 35)).faces))
        self.assertEqual(64, len(build(rect, Plane(), (8, True, 35)).faces))

    def test_irregular(self):
        bent = [square[0], (1., -.1, 0.)]+square[1:]
        self.assertEqual(1, len(patches(bent, 35)))
        self.assertEqual(5, len(patches(bent, 5)))
        for loop in (bent, square[:3], square[:2]+[(1., .4, 0.)]+square[2:]):
            g = build(loop, Plane(), (8, True, 35))
            self.assertTrue(all(len(set(f)) == 4 for f in g.faces))
            self.assertEqual(1, len(g.vertices)-len(g.edges)+len(g.faces))
        self.assertRaises(Problem, build, square[:2]+square[2:][::-1], Plane(), (8, True, 35))

    def test_brush(self):
        g = build(square, Plane(), (4, False, 35))
        old = list(g.vertices)
        g.relax(Plane(), square[0], .1, .3, lambda p: False)
        self.assertEqual(g.vertices, old)
        before = g
        g = g.relax(Plane(), square[0], .1, .3, lambda p: True)
        self.assertEqual(before.vertices, old)
        self.assertNotEqual(g.vertices[0], old[0])
        self.assertEqual(g.vertices[1:], old[1:])


if __name__ == '__main__':
    unittest.main()
