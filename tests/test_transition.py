# -*- coding: utf-8 -*-
from __future__ import division
from collections import Counter
from math import sin, cos, pi
import unittest
import json
from test_history import Surface
from test_advanced import Tube
from test_joins import plates, lines, roundtrip
from test_network import draw, rect
from topoline import joins, transition, paving
from topoline.geometry import Problem, edge, pairs, length, quad_quality
from topoline.history import clone, same
from topoline.interaction import guide_edit
from topoline.model import Sketch
from topoline.project import encode,decode


class Transitions(unittest.TestCase):
    def check_grid(self,g,holes=0):
        directed = Counter(e for f in g.faces for e in pairs(f))
        self.assertEqual(1,max(directed.values()))
        self.assertEqual(1-holes,len(g.vertices)-len(g.edges)+len(g.faces))
        self.assertTrue(all(len(set(f))==4 and quad_quality([g.vertices[i] for i in f])>1.e-6
                            for f in g.faces))
        outside = {edge(*e) for e in directed if e[::-1] not in directed}
        self.assertEqual(outside,{edge(i,j) for run in g.rims for i,j in zip(run,run[1:])})

    def test_full_width_with_two_interior_poles(self):
        s = plates(6,8)
        before = clone(s)
        result = joins.bridge(s,{2,3},{5,8},rule=2,rows=5,merge=False,adaptive=True)
        self.assertTrue(same(s,before))
        self.assertEqual((0,5,[('A3',6,8)]),(result.unused,result.rows,result.transitions))
        g = result.draft.regions['A3'].grid
        self.assertEqual(35,len(g.faces))
        interior = set(g.neighbors)-{i for path in g.rims for i in path}
        self.assertEqual([3,5],sorted(len(g.neighbors[i]) for i in interior if len(g.neighbors[i])!=4))
        self.check_grid(g)
        roundtrip(self,result.draft)

    def test_welded_rims_match_without_rebuilding_neighbors(self):
        for m,n in ((6,8),(8,6),(6,10),(6,16),(6,7),(9,6),(2,4)):
            s = plates(m,n)
            old = s.output()
            out = joins.bridge(s,{2,3},{5,8},adaptive=True)
            self.assertEqual(old,s.output())
            self.assertEqual([('A1','A2','A3')],out.merges)
            grid = out.draft.regions['A1'].grid
            self.assertEqual([m,n],[len(grid.seams[e])-1 for e in ((2,3),(5,8))])
            self.assertEqual(len(grid.faces)*4,sum(len(f) for f in grid.faces))
            self.check_grid(grid)
            roundtrip(self,out.draft)

    def test_drag_uses_full_rims_and_extra_free_side(self):
        s = plates(6,7)
        result = joins.bridge(s,{2,3},{5,8},rule=2,rows=5,merge=False,adaptive=True,
                              trail=[(2.,1.,0.),(2.5,1.08,0.),(3.,1.,0.)])
        r = result.draft.regions['A3']
        self.assertEqual(8,len(result.target))
        self.assertEqual([1]*11+[6,7],sorted(len(run)-1 for run in r.grid.rims))
        self.assertTrue(any(y>2.05 for x,y,z in r.grid.vertices))
        self.check_grid(r.grid)
        roundtrip(self,result.draft)

    def test_invalid_or_protected_input(self):
        s = plates(6,8)
        before = clone(s)
        for options in (dict(offset=1),dict(reverse=True),dict(rule=2,rows=2),dict(amount=0)):
            self.assertRaises(Problem,joins.bridge,s,{2,3},{5,8},adaptive=True,**options)
        self.assertRaises(Problem,joins.bridge,s,{1,4},{5,8},adaptive=True,merge=False)
        self.assertTrue(same(s,before))
        s.regions['A1'].locked = True
        self.assertRaises(Problem,joins.bridge,s,{2,3},{5,8},adaptive=True)

    def test_drag_after_reload_keeps_faces_and_sample_correspondence(self):
        for merged in (True,False):
            s = joins.bridge(plates(6,8),{2,3},{5,8},merge=merged,adaptive=True).draft
            s = decode(encode(s,(0,8,1.,35.,5.,.3)),s.surface)[0]
            old,faces = s.output()
            s.move(2,(2.05,0.,0.))
            updated,current = s.output()
            self.assertNotEqual(old,updated)
            self.assertEqual(faces,current)
            if not merged:
                s.selected = set(s.regions)
                s.merge()
            grid = s.regions['A1'].grid
            self.assertTrue(grid.adaptive)
            self.assertEqual([6,8],[len(grid.seams[e])-1 for e in ((2,3),(5,8))])
            self.check_grid(grid)

    def test_old_grid_and_malformed_transition_flag(self):
        s = plates()
        data = json.loads(encode(s,(0,8,1.,35.,5.,.3)))
        grid = data['regions'][0]['grid']
        del grid['adaptive']
        restored = decode(json.dumps(data).encode('ascii'),s.surface)[0]
        self.assertFalse(restored.regions['A1'].grid.adaptive)
        grid['adaptive'] = 1
        self.assertRaises(Problem,decode,json.dumps(data).encode('ascii'),s.surface)

    def test_equal_and_local_modes(self):
        s = plates()
        self.assertFalse(joins.bridge(s,{2,3},{5,8},adaptive=True).transitions)
        result = joins.bridge(plates(6,8),{2,3},{5,8},adaptive=False)
        self.assertEqual(2,result.unused)
        self.assertFalse(result.transitions)

    def test_tube_and_multiple_guide_segments(self):
        s = Sketch(Tube())
        a = lines(s,[(1.,0.,i/6) for i in range(7)])
        b = lines(s,[(0.,1.,1.-i/8) for i in range(9)])
        result = joins.bridge(s,a,b,adaptive=True,amount=.2)
        g = result.draft.regions['A1'].grid
        self.check_grid(g)
        self.assertTrue(all(abs(length((x,y,0.))-1.)<1.e-6 for x,y,z in g.vertices))
        roundtrip(self,result.draft)

    def test_full_annulus_and_impossible_parity(self):
        for n in (7,8,10):
            s = Sketch(Tube())
            def ring(count,z):
                ids = lines(s,[(cos(i*2*pi/count),sin(i*2*pi/count),z) for i in range(count)])
                s.edges.add(edge(min(ids),max(ids)))
                return ids
            a,b = ring(6,0.),ring(n,1.)
            if n==7:
                with self.assertRaises(Problem) as exc:
                    joins.bridge(s,a,b,adaptive=True)
                self.assertEqual('transition_ring',exc.exception.args[0])
                continue
            draft = joins.bridge(s,a,b,adaptive=True).draft
            g = draft.regions['A1'].grid
            self.check_grid(g,1)
            self.assertEqual(6+n,len(g.rims))
            roundtrip(self,draft)

    def test_odd_difference_cannot_change_fixed_rails(self):
        def vertical(x,n):
            return [(x,i/n,0.) for i in range(n+1)]
        def horizontal(y):
            return [(i/5,y,0.) for i in range(6)]
        self.assertRaises(Problem,transition.weave,Surface(),vertical(0.,6),vertical(1.,7),
                          horizontal(0.),horizontal(1.))


class Manual(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.approve = False
        self.sketch = plates(6,8)

    def added(self,r):
        self.added_region = r

    def confirm_transition(self,changes,manual=False):
        self.calls.append((changes,manual))
        return self.approve

    def test_gap_final_click_cancel_and_accept(self):
        s = self.sketch
        draw(s,[2,5,3])
        before = clone(s)
        self.assertFalse(guide_edit(self,'append',node=8))
        self.assertTrue(same(before,s))
        self.assertEqual([([('A3',6,8)],True)],self.calls)
        self.approve = True
        self.assertTrue(guide_edit(self,'append',node=8))
        self.assertFalse(s.chain)
        self.assertIs(self.added_region,s.regions['A3'])
        self.assertIs(before.regions['A1'].grid,s.regions['A1'].grid)
        s.selected = set(s.regions)
        s.merge()
        self.assertEqual(2,len(s.regions['A1'].grid.seams))
        roundtrip(self,s)

    def test_edge_insertion_cancel_is_atomic(self):
        self.sketch = s = Sketch(Surface(),(8,True,35,paving.AUTO))
        rect(s)
        draw(s,[2,(4,0),(4,1)])
        before = clone(s)
        self.assertFalse(guide_edit(self,'connect_edge',(2,3),(2.,1.,0.)))
        self.assertEqual(1,len(self.calls))
        self.assertTrue(same(s,before))
        self.assertEqual(before.point_id,s.point_id)

    def test_enter_preserves_shared_run_and_requested_free_density(self):
        self.sketch = s = Sketch(Surface(),(6,True,35))
        old = rect(s).grid
        s.settings = 8,True,35
        draw(s,[2,3,(4,2),(4,0)])
        before = clone(s)
        self.assertFalse(guide_edit(self,'finish'))
        self.assertTrue(same(before,s))
        self.approve = True
        guide_edit(self,'finish')
        self.assertIs(s.regions['A1'].grid,old)
        self.assertEqual([6,8,8,8],sorted(len(p)-1 for p in s.regions['A2'].grid.rims))
        roundtrip(self,s)

    def test_no_prompt_on_equal_counts_or_loose_connection(self):
        self.sketch = s = plates()
        s.append(node=2)
        guide_edit(self,'append',node=5)
        s.append(node=3)
        guide_edit(self,'append',node=8)
        self.assertEqual([],self.calls)
        self.assertEqual(3,len(s.regions))

    def test_one_center_line_creates_two_different_densities(self):
        self.sketch = s = Sketch(Surface(),(.25,False,35))
        ring = [s.new_point(p+(0.,)) for p in ((0,0),(2,0),(5,0),(5,3),(2,2),(0,1))]
        s.edges = {edge(i,j) for i,j in pairs(ring)}
        s.append(node=2)
        before = clone(s)
        self.assertFalse(guide_edit(self,'append',node=5))
        self.assertTrue(same(before,s))
        self.assertEqual([([('A2',6,10)],True)],self.calls)
        self.approve = True
        guide_edit(self,'append',node=5)
        s.selected = set(s.regions)
        self.assertEqual(7,len(s.merge().grid.seams[2,5]))
