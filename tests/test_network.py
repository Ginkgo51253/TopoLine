# -*- coding: utf-8 -*-
from __future__ import division
import unittest
from test_geometry import Plane, square, Problem
from topoline.model import Sketch, boundary
from topoline import paving
from topoline.network import crossings
from topoline.history import clone, same


def rect(s, dx=0):
    for x,y,z in square:
        s.append((x+dx,y,z))
    return s.finish()


def draw(s, sequence):
    for item in sequence:
        if isinstance(item,int):
            result = s.append(node=item)
        else:
            result = s.append((item[0], item[1], 0.))
    return result


class GuideNetwork(unittest.TestCase):
    def setUp(self):
        self.s = Sketch(Plane())
        self.r = rect(self.s)

    def test_external_shared_side_and_multiple_edges(self):
        s = self.s
        self.r.name = 'Left'
        s.relax((0.,0.,0.), 2, .3, lambda p: True)
        before = self.r.grid
        right = draw(s,[2,(4,0),(4,2),3])
        self.assertFalse(s.chain)
        self.assertEqual(128, len(s.output()[1]))
        above = draw(s,[4,(0,4),(4,4),6])
        self.assertEqual(3, len(s.regions))
        self.assertEqual({(3,4),(3,6)}, boundary(above.loop) & (boundary(self.r.loop)|boundary(right.loop)))
        self.assertIs(s.regions['A1'].grid, before)
        self.assertEqual('Left', s.regions['A1'].name)

    def test_gap_requires_both_bridges(self):
        s = self.s
        rect(s,4.)
        self.assertIsNone(draw(s,[2,5]))
        self.assertEqual(2,len(s.regions))
        self.assertFalse(s.chain)
        middle = draw(s,[3,8])
        self.assertEqual({2,3,5,8},set(middle.loop))
        self.assertEqual(3,len(s.regions))
        self.assertFalse(s.chain)

    def test_unfilled_outline_can_be_repaired(self):
        s = self.s
        original = s.output()
        for p in [(4.,0.),(6.,2.),(4.,2.),(6.,0.)]:
            s.append(p+(0.,))
        r = s.append(node=5)
        self.assertFalse(s.chain)
        self.assertIsNone(r.grid)
        self.assertEqual('crossing',r.issue)
        self.assertTrue(boundary(r.loop) <= s.visible()[1])
        self.assertEqual(original,s.output())
        r.locked = True
        self.assertRaises(Problem,s.move,5,(3.,0.,0.))
        r.locked = False
        r.visible = False
        self.assertFalse(boundary(r.loop) & s.visible()[1])
        r.visible = True
        s.move_many({6:(4.,2.,0.),7:(6.,2.,0.)})
        self.assertIsNone(r.issue)
        self.assertEqual(128,len(s.output()[1]))

    def test_explicit_crossing_stays_closed_across_multiple_drags(self):
        s = self.s
        before = self.r.grid
        draw(s,[(1,-1),(3,-1),(3,1),(1,1)])
        r = s.finish()
        self.assertFalse(s.chain)
        self.assertEqual('crossing',r.issue)
        self.assertIsNone(r.grid)
        s.rebuild()
        self.assertIsNone(r.grid)
        s.move(5,(2.5,-1.,0.))
        self.assertIsNone(r.grid)
        s.move(8,(2.5,1.,0.))
        self.assertTrue(r.grid)
        self.assertIs(before,self.r.grid)

    def test_repair_dense_and_degenerate(self):
        s = Sketch(Plane())
        draw(s,[(0,0),(1,0),(2,0)])
        r = s.finish()
        self.assertIsNone(r.grid)
        self.assertRaises(Problem,s.output)
        s.move(2,(1.,1.,0.))
        self.assertIsNotNone(r.grid)
        s = Sketch(Plane(),(128,True,35))
        draw(s,[(0,0),(1,0),(2,0),(2,1),(2,2),(1,2),(0,2),(0,1),(-1,.5)])
        r = s.finish()
        self.assertEqual('dense', r.issue)
        s.rebuild((6,True,35))
        self.assertIsNone(r.grid)
        s.selected = {r.key}
        s.set_rules(paving.Rule(6,True,35,paving.AUTO,0))
        self.assertTrue(r.grid)

    def test_merged_guides_and_samples_are_preserved(self):
        s = self.s
        draw(s,[2,(4,0),(4,2),3])
        s.selected.add('A1')
        s.relax(square[0], 5, .23, lambda p:True)
        edges = s.edges.copy()
        def quads():
            v,f = s.output()
            return [tuple(v[i] for i in face) for face in f]
        before = quads()
        r = s.merge()
        self.assertEqual(before,quads())
        self.assertEqual(edges, r.guides)
        self.assertEqual(edges, s.edges)
        self.assertEqual(9,len(r.grid.seams[2,3]))
        i = s.split((2,3),(2.,1.,0.))
        self.assertTrue(all(i in part for part in r.parts))
        s.move(i,(2.,.9,0.))
        s.selected = {r.key}
        s.set_rules(paving.Rule(6,True,35,paving.AUTO,0))
        self.assertEqual(72,len(r.grid.faces))
        self.assertEqual({(2,i),(3,i)},set(r.grid.seams))
        old = {j:r.grid.vertices[j] for ids in r.grid.seams.values() for j in ids}
        s.relax((2.,1.,0.),40,.3,lambda p:True)
        self.assertTrue(all(p==r.grid.vertices[j] for j,p in old.items()))
        r.visible = False
        self.assertEqual((set(),set()),s.visible())
        r.visible,r.locked = True,True
        self.assertRaises(Problem,s.erase,[],[(2,i)])
        self.assertRaises(Problem,s.move,i,(2.,1.,0.))
        copy = s.mirror(0)[0]
        self.assertEqual(2,len(copy.grid.seams))
        self.assertTrue(set(copy.grid.seams)<=s.edges)

    def test_merge_incompatible_samples_is_atomic(self):
        s = self.s
        s.selected = {'A1'}
        s.set_rules(paving.Rule(7,True,35,paving.AUTO,0))
        draw(s,[2,(3,1),3])
        s.selected.add('A1')
        before = clone(s)
        self.assertRaises(Problem,s.merge)
        self.assertTrue(same(s,before))
        merged = s.merge(remesh=True)
        self.assertEqual(9,len(merged.grid.seams[2,3]))

    def test_shared_guide_split_move_and_lock(self):
        s = self.s
        right = draw(s,[2,(4,0),(4,2),3])
        other = rect(s,6.)
        old = other.grid
        i = s.split((2,3),(2.,1.,0.))
        self.assertTrue(all(i in r.loop for r in (self.r,right)))
        left_grid, right_grid = self.r.grid, right.grid
        s.move(i,(2.,1.2,0.))
        self.assertIsNot(self.r.grid,left_grid)
        self.assertIsNot(right.grid,right_grid)
        self.assertIs(other.grid,old)
        right.locked = True
        before = clone(s)
        self.assertRaises(Problem,s.move_many,{1:(-.1,0.,0.),i:(2.,1.1,0.)})
        self.assertTrue(same(s,before))

    def test_join_edge_and_split_existing_face(self):
        s = self.s
        draw(s,[2,(4,0),(4,1)])
        new = s.connect_edge((2,3), (2.,1.,0.))
        self.assertEqual('A2', new.key)
        self.assertIn((6,7), s.edges)
        self.assertEqual({(2,7)}, boundary(new.loop) & boundary(s.regions['A1'].loop))
        self.assertFalse(s.chain)
        s.connect_edge((1,2), (1.,0.,0.))
        self.assertEqual([8], s.chain)
        s.connect_edge((3,4), (1.,2.,0.))
        self.assertFalse(s.chain)
        self.assertEqual(3, len(s.regions))
        self.assertEqual(2,sum((8,9) in boundary(r.loop) for r in s.regions.values()))

    def test_shared_samples_stay_together(self):
        s = self.s
        def rim(r, a, b):
            index = r.loop.index(a)
            if r.loop[(index+1)%len(r.loop)] != b:
                index = r.loop.index(b)
            return sorted(r.grid.vertices[j] for j in r.grid.rims[index])
        right = draw(s,[2,(8,0),(8,2),3])
        self.assertEqual(rim(self.r,2,3),rim(right,2,3))
        i = s.split((2,3),(2.,.83,0.))
        s.rebuild((2./7,False,35))
        s.relax((2.,0.,0.), 10, .25, lambda p:True)
        for a,b in ((2,i),(i,3)):
            self.assertEqual(rim(self.r,a,b),rim(right,a,b))
            self.assertIn(s.points[i],rim(right,a,b))

    def test_locked_chord_and_crossing_transaction(self):
        s = self.s
        self.r.locked = True
        s.append(node=1)
        before = clone(s)
        self.assertRaises(Problem,s.append,None,3)
        self.assertTrue(same(s,before))
        s.cancel()
        self.r.locked = False
        draw(s,[2,(4,0),(0,3)])
        before = clone(s)
        self.assertRaises(Problem, s.connect_edge, (1,4), (0.,1.,0.))
        self.assertTrue(same(s,before))

    def test_crossings_are_in_3d(self):
        lines = {(1,2):[(0,0,0),(1,1,0)],(3,4):[(0,1,.1),(1,0,.1)]}
        self.assertFalse(crossings(lines,10))
        lines[(3,4)] = [(0,1,0),(.5,.5,0),(1,0,0)]
        self.assertEqual(set(lines),crossings(lines,10))

    def test_crossing_cannot_be_committed_as_an_open_stroke(self):
        s = self.s
        draw(s,[(-1,1),(3,1)])
        before = clone(s)
        self.assertRaises(Problem,s.finish)
        self.assertTrue(same(before,s))

    def test_no_revival_or_outer_loop(self):
        s = self.s
        rect(s,4.)
        s.remove()
        draw(s,[2,(3,0),(3,2),3])
        self.assertEqual(['A1','A3'],list(s.regions))
        self.assertEqual(4,len(s.regions['A3'].loop))
