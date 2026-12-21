# -*- coding: utf-8 -*-
from __future__ import division
import unittest
from math import cos, sin, radians, hypot, atan2
from collections import Counter
from test_geometry import Plane, square, build
from topoline.geometry import pairs, edge
from topoline.model import Sketch
from topoline.history import clone, same
from topoline.geometry import Problem


class Cylinder(Plane):
    """Capped cylinder. Interior chords near the rim can hit the cap."""
    size = 2.

    def point(self, angle, height, radius=1.):
        return radius*cos(radians(angle)), radius*sin(radians(angle)), height

    def closest(self, p):
        x,y,z = p
        r = hypot(x,y)
        if r <= 1. and 1.-r >= -z:
            return x,y,0.
        return x/r,y/r,min(z,0.)

    def normal(self, p):
        x,y,z = self.closest(p)
        return (x,y,0.) if z < 0 else (0.,0.,1.)


class Ridge(Plane):
    """Two half planes, meeting away from a regular grid column."""
    at = .73
    sign = 1.
    slope = 1.

    def closest(self,p):
        x,y,z = p
        s = self.slope
        d = max(0.,(abs(x-self.at)+s*self.sign*z)/(1+s*s))
        return self.at+(d if x >= self.at else -d),y,self.sign*s*d

    def normal(self,p):
        return (1 if p[0]<self.at else -1)*self.slope*self.sign,0.,1.

    def point(self,x,y):
        return x,y,self.sign*self.slope*abs(x-self.at)


def section(g, at):
    return {i for i,p in enumerate(g.vertices) if abs(p[0]-at)<1.e-6}


class Creases(unittest.TestCase):
    def test_wrapped_strip_has_no_duplicate_outside_walk(self):
        t = Cylinder()
        s = Sketch(t,(.11,False,35))
        for p in (t.point(0,0,.56),t.point(0,-.55),t.point(30,-.55),t.point(30,0,.56)):
            s.append(p)
        s.finish()
        for i in range(2,12):
            s.append(node=s.point_id-1)
            s.append(t.point(30*i,-.55))
            s.append(t.point(30*i,0,.56))
            s.append(node=s.point_id-2)
            self.assertEqual(i,len(s.regions))
            self.assertTrue(all(r.grid for r in s.regions.values()))

    def test_old_cylinder_draft_and_incompatible_cap(self):
        from test_layout import mesh_parts
        t = Cylinder()
        s = Sketch(t,(.11,False,35))
        pts = [t.point(30*i,z,r) for i in range(12) for z,r in ((0.,.56),(-.55,1.))]
        pts.extend(t.point(60*i,0.,.29) for i in range(6))
        wall = [[2*i+1,2*i+2,(2*i+2)%24+2,(2*i+2)%24+1] for i in range(12)]
        cap = [list(range(25,31))]+[[25+i,4*i+1,4*i+3,(4*i+4)%24+1,25+(i+1)%6] for i in range(6)]
        mesh_parts(s,pts,wall+cap)
        # Reverse perimeter of eleven existing patches from an older file.
        s._add([1]+list(range(2,25,2))+list(range(23,1,-2)),None,'fold')
        s.selected = set(s.regions)
        r = s.merge()
        self.assertEqual(19,len(r.parts))
        self.assertEqual(36,len(r.grid.seams))
        self.assertEqual(1,len(r.loops))
        self.assertEqual(1,len(r.grid.vertices)-len(r.grid.edges)+len(r.grid.faces))
        self.assertTrue(r.grid.pinned)
        s.rebuild()
        self.assertEqual(36,len(r.grid.seams))

    def test_genuine_missing_patch_is_identified_and_kept(self):
        s = Sketch(Plane())
        for p in square:
            s.append(p)
        s.finish()
        s.new_point((4.,1.,0.))
        s._add([2,5,3],None,'fold')
        s.selected = set(s.regions)
        before = clone(s)
        with self.assertRaises(Problem) as exc:
            s.merge()
        self.assertEqual(('pending_ids','A2'),exc.exception.args)
        self.assertTrue(same(s,before))

    def test_cylinder_cap_to_wall(self):
        s = Cylinder()
        for span in (25,65,90,120):
            for n in (5,8):
                a,b = -span/2,span/2
                loop = [s.point(a,0,.57),s.point(a,-.35),s.point(b,-.35),s.point(b,0,.57)]
                for outline in (loop,loop[::-1]):
                    g = build(outline,s,(n,True,35))
                    self.assertEqual(n+1,len(g.pinned),(span,n))
                    self.assertEqual(2*n*n,len(g.faces))
                    angles = []
                    for i in g.pinned:
                        x,y,z = g.vertices[i]
                        self.assertAlmostEqual(1.,hypot(x,y),5)
                        self.assertAlmostEqual(0.,z,5)
                        angles.append(atan2(y,x))
                    for u,v in zip(sorted(angles),sorted(angles)[1:]):
                        self.assertAlmostEqual(radians(span/n),v-u,delta=.02)
                    wall = [p for p in g.vertices if p[2]<-1.e-5]
                    self.assertEqual(n*(n+1),len(wall))
                    self.assertTrue(all(abs(hypot(x,y)-1.)<1.e-5 for x,y,z in wall))
                    for face in g.faces:
                        pts = [g.vertices[i] for i in face]
                        self.assertFalse(any(z<-.00001 for x,y,z in pts) and
                                         any(hypot(x,y)<.99999 for x,y,z in pts))

    def assert_ridge(self, g, at):
        ids = section(g,at)
        self.assertGreaterEqual(len(ids),3)
        self.assertTrue(ids <= g.pinned)
        runs = Counter(edge(a,b) for f in g.faces for a,b in pairs(f) if {a,b} <= ids)
        self.assertEqual(len(ids)-1,len(runs))
        self.assertEqual({2},set(runs.values()))
        for f in g.faces:
            xs = [g.vertices[i][0]-at for i in f]
            self.assertFalse(min(xs)<-1.e-6 and max(xs)>1.e-6)
        self.assertEqual(1,len(g.vertices)-len(g.edges)+len(g.faces))
        self.assertEqual(len(g.rims),4)
        for run in g.rims:
            self.assertTrue(all(edge(a,b) in g.edges for a,b in zip(run,run[1:])))

    def test_valley_and_peak(self):
        s = Ridge()
        for s.sign in (-1.,1.):
            for loop in (square,square[::-1]):
                for n in (1,5,8):
                    grid = build([s.point(x,y) for x,y,z in loop],s,(n,True,35))
                    self.assert_ridge(grid,s.at)
                    moved = grid.relax(s,(s.at,1.,0.),2.,.25,lambda p:True)
                    self.assert_ridge(moved,s.at)

    def test_adjacent_sides(self):
        s = Ridge()
        loop = [s.point(x,y) for x,y in ((0,1),(1,0),(2,1),(1,2))]
        self.assert_ridge(build(loop,s,(7,True,35)),s.at)

    def test_neighbor_across_fold(self):
        s = Ridge()
        sketch = Sketch(s)
        for x,y,z in square:
            sketch.append(s.point(x,y))
        a = sketch.finish()
        sketch.append(node=4)
        sketch.append(s.point(0.,4.))
        sketch.append(s.point(2.,4.))
        b = sketch.append(node=3)
        self.assert_ridge(a.grid,s.at)
        self.assert_ridge(b.grid,s.at)
        sketch.selected.add('A1')
        merged = sketch.merge()
        self.assertTrue(section(merged.grid,s.at) <= merged.grid.pinned)
        self.assertEqual(1,len(merged.grid.seams))

    def test_shallow_bend_unchanged(self):
        s = Ridge()
        s.slope = .1
        grid = build([s.point(x,y) for x,y,z in square],s,(8,True,35))
        self.assertFalse(grid.pinned)
        self.assertEqual(64,len(grid.faces))

    def test_two_parallel_folds_with_odd_count(self):
        class Ramp(Plane):
            def closest(self,p):
                x,y,z = p
                return x,y,max(0.,min(x-.52,1.08))

            def normal(self,p):
                return (-1. if .52<p[0]<1.60 else 0.),0.,1.
        s = Ramp()
        for n in (3,5,8):
            g = build([s.closest(p) for p in square],s,(n,True,35))
            self.assert_ridge(g,.52)
            self.assert_ridge(g,1.60)

    def test_bent_crease_tracks_surface(self):
        class Bent(Plane):
            def at(self,y):
                return .8+.1*min(y,2.-y)

            def closest(self,p):
                x,y,z = p
                return x,y,abs(x-self.at(y))

            def normal(self,p):
                x,y,z = p
                s = 1. if x < self.at(y) else -1.
                return s,(-.1 if y<1. else .1)*s,1.
        s = Bent()
        g = build([s.closest(p) for p in square],s,(.25,False,35))
        self.assertEqual(9,len(g.pinned))
        for i in g.pinned:
            x,y,z = g.vertices[i]
            self.assertAlmostEqual(x,s.at(y),5)
            self.assertAlmostEqual(z,0.,5)

    def test_shared_crease_reuse_handles_drift_and_missed_hits(self):
        from math import pi
        from topoline import geometry as geom, paving
        from topoline.geometry import rim_edges
        cyl = Cylinder()
        def wall(deg, z): return cyl.closest((cos(radians(deg)), sin(radians(deg)), z))
        def cap(deg): return cyl.closest((cos(radians(deg)), sin(radians(deg)), 0.))
        def make_pair():
            s = Sketch(cyl, (8, True, 35., paving.FIXED_RIM))
            s.append(cap(-175.)); s.append((0.,0.,0.)); s.append(wall(-120., -1.)); s.append(wall(-175., -1.)); s.finish()
            s.append(node=2); s.append(cap(-5.)); s.append(wall(-5., -.75)); s.append(wall(-60., -.75)); s.append(node=2)
            return s
        # Case 1: neighboring shared rim crease drifted beyond tol and even beyond span_tol.
        for delta in (5.e-6, 2.e-5, 1.e-4, 2.e-3):
            s = make_pair()
            r1 = s.regions['A1']
            idx = next(k for k,e in enumerate(rim_edges(r1.loops)) if edge(*e)==(2,3))
            rim = r1.grid.rims[idx]
            mid_idx = rim[len(rim)//2]
            p = r1.grid.vertices[mid_idx]
            drifted = (p[0]+delta, p[1], p[2])
            r1.grid.vertices[mid_idx] = drifted
            s.chain = [3]
            r3 = s.append(node=7)
            self.assertIsNotNone(r3.grid, (delta, r3.issue))
            self.assertIsNone(r3.issue)
            self.assertEqual(9, len(r3.grid.pinned))
            self.assertIn(drifted, [r3.grid.vertices[i] for i in r3.grid.pinned])
        # Case 1b: a spurious off-path hit alongside a valid shared crease hit must not raise seam.
        s = make_pair()
        orig_hits = geom.crease_hits
        def extra_hit(surf, a, b):
            res = orig_hits(surf, a, b)
            if res and (abs(a[0]-s.points[3][0])<1.e-6 or abs(b[0]-s.points[3][0])<1.e-6):
                hp, ax, ac = res[0]
                return res + [((hp[0]+0.05, hp[1], hp[2]+0.05), ax, ac)]
            return res
        geom.crease_hits = extra_hit
        try:
            s.chain = [3]
            r3 = s.append(node=7)
        finally:
            geom.crease_hits = orig_hits
        self.assertIsNotNone(r3.grid, r3.issue)
        self.assertIsNone(r3.issue)
        self.assertEqual(9, len(r3.grid.pinned))
        # Case 2: crease_hits() misses a shared edge, recovered directly from shared rim path.
        s = make_pair()
        orig_hits = geom.crease_hits
        def drop_left(surf, a, b):
            if abs(a[0]-s.points[3][0])<1.e-6 or abs(b[0]-s.points[3][0])<1.e-6:
                return []
            return orig_hits(surf, a, b)
        geom.crease_hits = drop_left
        try:
            s.chain = [3]
            r3 = s.append(node=7)
        finally:
            geom.crease_hits = orig_hits
        self.assertIsNotNone(r3.grid, r3.issue)
        self.assertIsNone(r3.issue)
        self.assertEqual(9, len(r3.grid.pinned))
