# -*- coding: utf-8 -*-
import os
import sys
import unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from topoline.geometry import build, Problem, normal, patches, pairs, samples, quad_quality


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
    def test_quad_quality_checks_all_corners(self):
        self.assertAlmostEqual(1.,quad_quality(square))
        self.assertAlmostEqual(1.,quad_quality(square[::-1]))
        self.assertLess(quad_quality([(x*.1,y,z) for x,y,z in square]),.2)
        self.assertLess(quad_quality([square[0],square[1],(.5,.5,0.),square[3]]),0.)

    def test_pentagon_does_not_collapse_to_a_single_strip(self):
        loop = [(0.,0.,0.),(3.,0.,0.),(4.5,2.5,0.),(1.5,3.,0.),(-1.,2.,0.)]
        shared = {}
        for (a,b),count in zip(pairs(loop),[1,4,1,6,4]):
            run = samples([a,b],count)
            shared[a,b],shared[b,a] = run,run[::-1]
        for outline in (loop,loop[::-1]):
            grid = build(outline,Plane(),(1.,False,35),shared)
            self.assertGreaterEqual(min(map(len,grid.rims)),3)
            self.assertGreater(min(quad_quality([grid.vertices[i] for i in face])
                                   for face in grid.faces),.5)
            self.assertEqual(1,len(grid.vertices)-len(grid.edges)+len(grid.faces))
            self.assertFalse(grid.seams or grid.pinned)

    def test_shallow_corner_uses_a_welded_internal_split(self):
        loop = [(0.,0.,0.),(3.,0.,0.),(4.,3.,0.),(1.5,3.15,0.),(-1.,3.,0.)]
        g = build(loop,Plane(),(4,True,0))
        self.assertEqual([5]*5,list(map(len,g.rims)))
        self.assertFalse(g.seams)
        self.assertEqual(1,len(g.vertices)-len(g.edges)+len(g.faces))
        self.assertGreater(min(quad_quality([g.vertices[i] for i in f]) for f in g.faces),.35)

    def test_rectangle(self):
        for loop in (square, square[::-1]):
            g = build(loop, Plane(), (.25, False, 35))
            self.assertEqual((81, 64), (len(g.vertices), len(g.faces)))
            self.assertTrue(all(normal([g.vertices[i] for i in f])[2] > 0 for f in g.faces))
        rect = [(x, 2*y, z) for x, y, z in square]
        self.assertEqual(32, len(build(rect, Plane(), (.5, False, 35)).faces))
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

    def test_shallow_reflex_six_sided_uses_regular_quad(self):
        # Four true corners, one shallowly concave midpoint on the top edge,
        # and one flat midpoint on the bottom edge (matches the cylinder case).
        loop = [(0.,0.,0.), (1.,0.,0.), (2.,0.,0.), (2.,2.,0.), (1.,1.85,0.), (0.,2.,0.)]
        self.assertEqual(1, len(patches(loop, 35)))
        self.assertGreater(len(patches(loop, 35, allow_shallow_reflex=False)), 1)
        g = build(loop, Plane(), (8, True, 35))
        # Regular Coons grid: no interior high/low-valence poles (every interior vert has valence 4).
        boundary = {i for rim in g.rims for i in rim}
        self.assertTrue(all(len(g.neighbors[i]) == 4 for i in g.neighbors if i not in boundary))
        # A genuine 90-degree concave L-shape must still use ear-clipping blocks.
        l_shape = [(0.,0.,0.), (2.,0.,0.), (2.,1.,0.), (1.,1.,0.), (1.,2.,0.), (0.,2.,0.)]
        self.assertGreater(len(patches(l_shape, 35)), 1)
        # Shared two-segment top edge (8 + 8 = 16) aligns the bottom edge to 16 as well.
        shared = {}
        from topoline.geometry import samples
        for a, b in ((loop[3], loop[4]), (loop[4], loop[5])):
            run = samples([a, b], 8)
            shared[a, b], shared[b, a] = run, run[::-1]
        g2 = build(loop, Plane(), (8, True, 35), shared)
        self.assertEqual(128, len(g2.faces))
        interior = set(g2.neighbors) - {i for rim in g2.rims for i in rim}
        self.assertTrue(all(len(g2.neighbors[i]) == 4 for i in interior))

    def test_tilted_cylinder_shallow_reflex(self):
        from math import cos, sin, sqrt
        class TiltedTube(object):
            size = 4.
            def closest(self, p):
                r = sqrt(p[0]*p[0]+p[1]*p[1]) or 1.
                return p[0]/r, p[1]/r, p[2]
            def normal(self, p):
                r = sqrt(p[0]*p[0]+p[1]*p[1]) or 1.
                return p[0]/r, p[1]/r, 0.
        def pt(a, z):
            return cos(a), sin(a), z
        # Rotated ~45 deg on a unit cylinder with a slightly dipped top midpoint.
        loop = [pt(0.2, 0.), pt(0.7, 0.), pt(1.2, 0.), pt(1.2, 1.), pt(0.7, 0.92), pt(0.2, 1.)]
        self.assertEqual(1, len(patches(loop, 35)))
        g = build(loop, TiltedTube(), (8, True, 35))
        interior = set(g.neighbors) - {i for rim in g.rims for i in rim}
        self.assertTrue(all(len(g.neighbors[i]) == 4 for i in interior))

    def test_concave_l_shape_hexagon_splits_into_two_regular_quads(self):
        # L-shaped 6-gon without a manual diagonal should produce two welded 8x8 quads (128 faces).
        l_shape = [(0.,0.,0.), (1.,0.,0.), (1.,2.,0.), (3.,2.,0.), (3.,3.,0.), (0.,3.,0.)]
        g = build(l_shape, Plane(), (8, True, 35))
        self.assertEqual(128, len(g.faces))
        self.assertFalse(g.seams)
        self.assertEqual(1, len(g.vertices)-len(g.edges)+len(g.faces))
        # All interior vertices remain regular valence 4 (no ear-clipping spiderweb poles).
        boundary_ids = {i for rim in g.rims for i in rim}
        self.assertTrue(all(len(g.neighbors[i]) == 4 for i in g.neighbors if i not in boundary_ids))

    def test_concave_l_shape_with_straight_shared_midpoints(self):
        # 8-vertex L-shape matching screenshot A5: 6 true corners + 2 flat shared-edge midpoints.
        loop = [
            (0., 0., 0.),    # bottom-left corner
            (1., 0., 0.),    # bottom-right corner
            (1., 2., 0.),    # reflex inner corner
            (3., 3.2, 0.),   # top-right lower corner
            (2.5, 4.1, 0.),  # top-right upper corner
            (1.25, 3.3, 0.), # flat midpoint on upper slanted edge (shared seam with A1)
            (0., 2.5, 0.),   # top-left outer corner
            (0., 1.25, 0.),  # flat midpoint on left vertical edge (shared seam with A3/A4)
        ]
        from topoline.geometry import samples
        shared = {}
        for a, b in ((loop[5], loop[6]), (loop[6], loop[7]), (loop[7], loop[0])):
            run = samples([a, b], 8)
            shared[a, b], shared[b, a] = run, run[::-1]
        g = build(loop, Plane(), (8, True, 35), shared)
        # With 3 shared 8-seg edges, lower half is 16x8=128 and upper half is 9x8=72 (200 regular quads).
        self.assertEqual(200, len(g.faces))
        self.assertFalse(g.seams)
        self.assertEqual(1, len(g.vertices)-len(g.edges)+len(g.faces))
        boundary_ids = {i for rim in g.rims for i in rim}
        self.assertTrue(all(len(g.neighbors[i]) == 4 for i in g.neighbors if i not in boundary_ids))
        # Adding the remaining upper segment as 8-seg shared gives 16x8 + 16x8 = 256 regular quads.
        run = samples([loop[4], loop[5]], 8)
        shared[loop[4], loop[5]], shared[loop[5], loop[4]] = run, run[::-1]
        g2 = build(loop, Plane(), (8, True, 35), shared)
        self.assertEqual(256, len(g2.faces))
        self.assertFalse(g2.seams)
        boundary_ids2 = {i for rim in g2.rims for i in rim}
        self.assertTrue(all(len(g2.neighbors[i]) == 4 for i in g2.neighbors if i not in boundary_ids2))

    def test_brush(self):
        g = build(square, Plane(), (.5, False, 35))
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
