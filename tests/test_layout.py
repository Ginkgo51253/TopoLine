# -*- coding: utf-8 -*-
from __future__ import division
from collections import Counter
import unittest
from test_geometry import Plane, square, build, Problem
from test_network import draw, rect
from topoline.geometry import edge, pairs, normal, length
from topoline.model import Sketch
from topoline import paving
from topoline.interaction import WHITE, Preview
from topoline.history import clone, same


def area(grid):
    return sum(2*length(normal([grid.vertices[i] for i in f])) for f in grid.faces)


def mesh_parts(sketch, points, loops):
    for p in points:
        sketch.new_point(p)
    for loop,(grid,issue) in zip(loops,sketch.meshes([[p] for p in loops])):
        sketch._add(loop,grid)
    sketch.selected = set(sketch.regions)


class Layout(unittest.TestCase):
    def test_world_units_and_fixed_corner_sides(self):
        loop = [(0.,0.,0.),(.25,0.,0.),(5.2,0.,0.),(5.2,2.1,0.),(0.,2.1,0.)]
        g = build(loop,Plane(),(1.,False,35))
        self.assertEqual(10,len(g.faces))
        self.assertIn(loop[1],g.vertices)
        self.assertEqual(40,len(build(loop,Plane(),(.52,False,35)).faces))
        self.assertEqual(64,len(build(loop,Plane(),(8,True,35)).faces))
        self.assertRaises(Problem,build,loop,Plane(),(0.,False,35))

    def test_world_size_can_float(self):
        class Pinch(Plane):
            def closest(self,p):
                if abs(p[0]-1)<.01 and abs(p[1]-1)<.01:
                    return (1.,0.,0.)
                return p
        self.assertRaises(Problem,build,square,Pinch(),(2,True,35))
        adjusted = build(square,Pinch(),(1.,False,35))
        self.assertTrue(adjusted.faces)
        self.assertNotEqual(4,len(adjusted.faces))
        self.assertTrue(1<=len(build(square,Plane(),(.0001,False,35)).faces)<=32768)

    def test_ring_merge_rebuild_mirror_and_region_selection(self):
        s = Sketch(Plane(),(3,True,35))
        pts = square+[(.5,.5,0.),(1.5,.5,0.),(1.5,1.5,0.),(.5,1.5,0.)]
        mesh_parts(s,pts,[[1,2,6,5],[2,3,7,6],[3,4,8,7],[4,1,5,8]])
        before = set(s.edges)
        r = s.merge()
        self.assertEqual(2,len(r.loops))
        self.assertEqual(8,len(r.grid.rims))
        self.assertEqual(4,len(r.grid.seams))
        self.assertEqual(36,len(r.grid.faces))
        self.assertEqual(48,len(r.grid.vertices))
        self.assertAlmostEqual(3.,area(r.grid))
        self.assertEqual((set(s.points),before),s.selection(True))
        preview = Preview(s)
        groups = preview.groups(True)
        white, = [(paths,dots) for color,paths,dots in groups if color==WHITE]
        self.assertEqual((12,8),tuple(map(len,white)))
        self.assertFalse(s.nodes or s.lines)
        self.assertFalse(any(color==WHITE for color,_,_ in preview.groups()))
        r.visible = False
        self.assertEqual((set(),set()),s.selection(True))
        r.visible = True
        s.set_rules(paving.Rule(4,True,35,paving.AUTO,0))
        self.assertEqual(64,len(r.grid.faces))
        self.assertEqual(2,len(s.mirror(0)[0].loops))

    def test_closed_shell_merge(self):
        class Shell(Plane):
            def closest(self,p):
                return p

            def normal(self,p):
                return tuple(t-1 for t in p)
        s = Sketch(Shell(),(2,True,35))
        mesh_parts(s,square+[(x,y,2.) for x,y,z in square],
                   [[4,3,2,1],[5,6,7,8],[1,2,6,5],[2,3,7,6],[3,4,8,7],[4,1,5,8]])
        s.selected = {'A3','A4','A5','A6'}
        self.assertEqual(2,len(s.merge().loops))
        s.selected = set(s.regions)
        r = s.merge()
        self.assertFalse(r.loops or r.grid.rims)
        self.assertEqual(12,len(r.grid.seams))
        self.assertEqual((26,24),tuple(map(len,s.output())))
        counts = Counter(edge(a,b) for face in r.grid.faces for a,b in pairs(face))
        self.assertEqual({2},set(counts.values()))
        s.set_rules(paving.Rule(3,True,35,paving.AUTO,0))
        self.assertEqual((56,54),tuple(map(len,s.output())))
        self.assertFalse(s.mirror(0)[0].loops)

    def test_disconnected_shells_and_duplicate_parts_rejected(self):
        s = Sketch(Plane())
        rect(s)
        rect(s,4.)
        s.selected = set(s.regions)
        before = clone(s)
        self.assertRaises(Problem,s.merge)
        self.assertTrue(same(s,before))
        s._add(s.regions['A1'].loop,s.regions['A1'].grid)
        s.selected = {'A1','A3'}
        self.assertRaises(Problem,s.merge)

    def test_inner_loop_preserves_parent_until_closed(self):
        s = Sketch(Plane())
        parent = rect(s)
        old = parent.grid
        draw(s,[(.5,.5),(1.5,.5),(1.5,1.5),(.5,1.5)])
        self.assertIs(old,parent.grid)
        child = s.finish()
        self.assertEqual(2,len(parent.loops))
        self.assertAlmostEqual(3.,area(parent.grid))
        self.assertAlmostEqual(1.,area(child.grid))
        self.assertEqual(12,len(s.edges))
        s.selected.add(parent.key)
        merged = s.merge()
        self.assertEqual(1,len(merged.loops))
        self.assertAlmostEqual(4.,area(merged.grid))

    def test_unequal_inner_rings_use_flexible_counts(self):
        for points in ([(.4,.5),(1.6,.5),(1.,1.5)],
                       [(.4,.4),(1.3,.3),(1.7,1.1),(1.3,1.5),(.4,1.6)]):
            s = Sketch(Plane(),(.12,False,35))
            parent = rect(s)
            other = rect(s,4.)
            draw(s,points)
            center = s.finish()
            self.assertIsNone(center.issue)
            s.rebuild((.31,False,35))
            self.assertEqual((.31,False,35),s.settings)
            s.selected = {center.key,parent.key}
            self.assertAlmostEqual(4.,area(s.merge().grid))

    def test_loose_point_becomes_dividing_line_only_when_connected(self):
        s = Sketch(Plane())
        parent = rect(s)
        old = parent.grid
        s.append((.8,1.,0.))
        s.end_stroke()
        self.assertIs(old,parent.grid)
        draw(s,[1,5])
        self.assertIs(old,parent.grid)
        draw(s,[5,3])
        self.assertEqual(2,len(s.regions))
        self.assertIsNot(old,parent.grid)
        self.assertAlmostEqual(4.,sum(area(r.grid) for r in s.regions.values()))

    def test_locked_parent_and_multiple_surfaces(self):
        s = Sketch(Plane())
        r = rect(s)
        r.locked = True
        draw(s,[(.5,.5),(1.5,.5),(1.,1.5)])
        before = clone(s)
        self.assertRaises(Problem,s.finish)
        self.assertTrue(same(s,before))
        s.cancel()
        s = Sketch(Plane())
        r = rect(s)
        for x,y,z in square:
            s.append((.5+x*.5,.5+y*.5,1.))
        s.finish()
        self.assertEqual(1,len(r.loops))
        self.assertEqual(2,len(s.regions))

    def test_invalid_inner_loop_can_be_repaired(self):
        s = Sketch(Plane())
        r = rect(s)
        old = r.grid
        draw(s,[(.5,.5),(1.5,1.5),(.5,1.5),(1.5,.5)])
        inner = s.finish()
        self.assertIsNone(inner.grid)
        self.assertIs(old,r.grid)
        s.move_many({6:(.5,1.5,0.),7:(1.5,1.5,0.)})
        self.assertTrue(inner.grid)
        self.assertEqual(2,len(r.loops))
