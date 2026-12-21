# -*- coding: utf-8 -*-
from __future__ import division
import unittest
from math import cos, sin, pi
from test_history import Surface
from test_network import rect
from test_advanced import Tube
from topoline import joins
from topoline.model import Sketch
from topoline.history import clone, same
from topoline.geometry import Problem, edge, pairs, length, sub
from topoline.project import encode, decode
from topoline.refine import Relaxation


def lines(s,pts):
    ids = [s.new_point(p) for p in pts]
    s.edges.update(joins.links(ids))
    return set(ids)


def plates(n=8,m=8):
    s = Sketch(Surface(),(n,True,35))
    rect(s)
    s.settings = (m,True,35)
    rect(s,3)
    return s


def roundtrip(test,s):
    data = encode(s,(0,8,1.,35.,5.,.3))
    loaded = decode(data,s.surface)[0]
    test.assertEqual(s.output(),loaded.output())
    test.assertEqual(s.edges,loaded.edges)
    test.assertEqual(s.welded,loaded.welded)


class Welding(unittest.TestCase):
    def test_double_click_reuses_sample_without_repaving(self):
        from test_network import draw
        for merged in (False,True):
            s = Sketch(Surface())
            rect(s)
            draw(s,[2,(4,0),(4,2),3])
            if merged:
                s.selected = set(s.regions)
                s.merge()
            original = s.output()
            sample = joins.handle_sample(s,(2,3),(2.,1.04,0.))
            node = joins.insert_handle(s,(2,3),sample)
            self.assertEqual((2.,1.,0.),s.points[node])
            self.assertEqual(original,s.output())
            for r in s.regions.values():
                self.assertNotIn((2,3),r.guides)
                self.assertTrue({(2,node),(3,node)}<=r.guides)
            roundtrip(self,s)
        s = plates()
        r = s.regions['A1']
        r.locked = True
        self.assertRaises(Problem,joins.insert_handle,s,(2,3),(2.,1.,0.))
        r.locked = False
        original = s.output()
        joins.insert_handle(s,(2,3),(2.,1.,0.))
        self.assertEqual(original,s.output())
        roundtrip(self,s)

    def test_explicit_edges_and_shared_corner(self):
        s = plates()
        result = joins.weld_edges(s,{(2,3)},{(5,8)})
        self.assertEqual(9,len(result.pairs))
        self.assertEqual((153,128),tuple(map(len,result.draft.output())))
        no_merge = joins.weld_edges(s,{(2,3)},{(5,8)},merge=False)
        self.assertEqual(9,len(no_merge.pairs))
        self.assertEqual([],no_merge.merges)
        self.assertEqual(2,len(no_merge.draft.regions))
        # Two regions stay independent, sharing the welded guide corners and seam samples (81+81-9=153).
        self.assertEqual((153,128),tuple(map(len,no_merge.draft.output())))
        self.assertEqual(frozenset([(2,3)]),no_merge.draft.welded_edges)
        r1,r2 = no_merge.draft.regions['A1'],no_merge.draft.regions['A2']
        p1 = [r1.grid.vertices[i] for i in joins.runs(r1)[(2,3)]]
        p2 = [r2.grid.vertices[i] for i in joins.runs(r2)[(2,3)]]
        self.assertEqual(p1,p2)
        self.assertEqual({2,3},no_merge.draft.welded)
        shared = joins.weld(s,{2},{5}).draft
        result = joins.weld_edges(shared,{(2,3)},{(2,8)})
        self.assertEqual(8,len(result.pairs))
        self.assertEqual([('A1','A2')],result.merges)
        self.assertEqual((153,128),tuple(map(len,result.draft.output())))
        roundtrip(self,result.draft)

    def test_rejected_edge_weld_is_atomic(self):
        s = plates()
        before = clone(s)
        for b in (set(),{(2,3)},{(1,2)},{(5,6),(7,8)}):
            self.assertRaises(Problem,joins.weld_edges,s,{(2,3)},b)
            self.assertTrue(same(s,before))
        with self.assertRaises(Problem) as ctx:
            joins.weld_edges(plates(8,12),{(2,3)},{(5,8)})
        self.assertEqual(('weld_segments',8,12),ctx.exception.args)
        for field,value in (('locked',True),('visible',False)):
            s = plates()
            setattr(s.regions['A2'],field,value)
            self.assertRaises(Problem,joins.weld_edges,s,{(2,3)},{(5,8)})

    def test_patch_fills_are_cached_and_display_only(self):
        from topoline.interaction import Preview, Tiles, FILL, FILL_ACTIVE, FILL_LOCKED
        s = plates()
        preview = Preview(s)
        def fills():
            return [(c,paths) for c,paths,dots in preview.groups() if isinstance(paths,Tiles)]
        s.selected.clear()
        original = s.output()
        first = fills()
        self.assertEqual([FILL,FILL],[c for c,paths in first])
        self.assertTrue(all(len(paths)>=128 for c,paths in first))
        s.selected.add('A1')
        s.regions['A2'].locked = True
        changed = fills()
        self.assertEqual({FILL_ACTIVE,FILL_LOCKED},{c for c,paths in changed})
        self.assertIs(first[0][1],changed[0][1])
        self.assertEqual(original,s.output())
        s.regions['A2'].visible = False
        self.assertEqual([FILL_ACTIVE],[c for c,paths in fills()])

    def test_wire_preview_skips_face_sampling_and_keeps_lines(self):
        from topoline.interaction import Preview, Tiles
        s = plates()
        s.selected = {'A1'}
        s.regions['A2'].locked = True
        preview = Preview(s)
        filled = preview.groups(True)
        lines = [group for group in filled if not isinstance(group[1],Tiles)]
        self.assertEqual(2,len(preview.tiles))
        self.assertEqual(lines,preview.groups(True,render_faces=False))
        self.assertFalse(preview.tiles)
        # Cached wires need no more projection. Rebuilding fills would sample the surface.
        s.surface.closest = lambda p: self.fail('unexpected face projection')
        self.assertEqual(lines,preview.groups(True,render_faces=False))
        del s.surface.closest
        self.assertEqual(filled,preview.groups(True))

    def test_position_and_disjoint_points(self):
        s = Sketch(Surface())
        for i in (1.,2.,0.,100.):
            s.new_point((i,0.,0.))
        self.assertEqual([(1,3),(2,4)],joins.assignment(s,{1,2},{3,4},0))
        self.assertRaises(Problem,joins.weld,s,{1,2},{3,4},limit=3.)
        for pos,x in enumerate((.5,1.,0.)):
            result = joins.weld(s,{1,2},{3,4},position=pos)
            self.assertEqual(x,result.draft.points[1][0])
            self.assertEqual(2,len(result.draft.points))
            self.assertFalse(result.merges)
        self.assertEqual(4,len(s.points))

    def test_two_lines_and_reversed_chain(self):
        s = Sketch(Surface())
        a = lines(s,[(0.,0.,0.),(1.,0.,0.),(2.,0.,0.)])
        b = lines(s,[(2.,1.,0.),(1.,1.,0.),(0.,1.,0.)])
        result = joins.weld(s,set(),a|b)
        self.assertEqual({(1,2),(2,3)},result.draft.edges)
        self.assertEqual((0.,.5,0.),result.draft.points[1])
        self.assertRaises(Problem,joins.weld,s,a,{4,5})
        self.assertRaises(Problem,joins.weld,s,a,a)
        self.assertEqual(6,len(s.points))
        self.assertRaises(Problem,joins.weld,s,a,b,reverse=True)

    def test_boundary_merge_and_output(self):
        s = plates()
        before = clone(s)
        result = joins.weld(s,{2,3},{5,8})
        self.assertEqual([('A1','A2')],result.merges)
        self.assertTrue(same(s,before))
        draft = result.draft
        self.assertEqual((153,128),tuple(map(len,draft.output())))
        self.assertEqual(9,len(draft.regions['A1'].grid.seams[2,3]))
        self.assertTrue(all(draft.points[i][0]==2.5 for i in (2,3)))
        roundtrip(self,draft)
        self.assertRaises(Problem,joins.weld,plates(8,12),{2,3},{5,8})
        self.assertRaises(Problem,joins.weld,s,{1},{2})
        s.regions['A2'].locked = True
        self.assertRaises(Problem,joins.weld,s,{2,3},{5,8})

    def test_single_boundary_point_is_shared_without_merging_regions(self):
        s = plates()
        result = joins.weld(s,set(),{2,5})
        self.assertFalse(result.merges)
        self.assertEqual(161,len(result.draft.output()[0]))
        roundtrip(self,result.draft)
        self.assertEqual(162,len(s.output()[0]))

    def test_promote_samples_preserves_manual_grid(self):
        s = plates()
        refs = dict(joins.samples_on_rims(s))
        find = lambda p:next(k for k,v in refs.items() if v==p)
        result = joins.weld(s,{find((2.,1.,0.))},{find((3.,1.,0.))})
        self.assertEqual((161,128),tuple(map(len,result.draft.output())))
        self.assertEqual(8,len(s.points))
        roundtrip(self,result.draft)

    def test_reject_thin_layer(self):
        class Layers(Surface):
            def closest(self,p):
                return p[0],p[1],.01 if p[2]>.005 else 0.
        s = Sketch(Layers())
        s.new_point((0.,0.,0.))
        s.new_point((0.,0.,.01))
        self.assertRaises(Problem,joins.weld,s,{1},{2})


class Bridging(unittest.TestCase):
    def test_merge_opt_out_and_actual_rim_density(self):
        s = plates()
        before = clone(s)
        for flag in (True,False):
            res = joins.bridge(s,set(),{2,3,5,8},merge=flag)
            self.assertEqual((8,4),(res.columns,res.rows))
            self.assertEqual(1 if flag else 3,len(res.draft.regions))
            self.assertEqual(189 if flag else 207,len(res.draft.output()[0]))
            self.assertEqual(160,len(res.draft.output()[1]))
            self.assertEqual([('A1','A2','A3')] if flag else [],res.merges)
            roundtrip(self,res.draft)
            self.assertTrue(same(s,before))
        self.assertRaises(Problem,joins.bridge,s,{1,4},{5,8})
        self.assertRaises(Problem,joins.bridge,s,{2,3},{5,8},reverse=True)

    def test_partial_window_and_no_remesh(self):
        s = plates(8,12)
        for offset,y in ((0,1/3),(-2,0.),(2,2/3)):
            res = joins.bridge(s,{2,3},{5,8},rule=2,rows=4,offset=offset)
            self.assertEqual(4,res.unused)
            self.assertAlmostEqual(y,min(pt[1] for pt in res.target))
            self.assertEqual(64+144+32,len(res.draft.output()[1]))
            self.assertEqual(81+169+27,len(res.draft.output()[0]))
            roundtrip(self,res.draft)
        self.assertRaises(Problem,joins.bridge,s,{2,3},{5,8},offset=3)
        self.assertEqual(8,len(s.points))

    def test_bare_wire_and_one_sided_bridge(self):
        s = Sketch(Surface())
        rect(s)
        b = lines(s,[(3.,0.,0.),(3.,2.,0.)])
        r = joins.bridge(s,{2,3},b)
        self.assertEqual((8,4),(r.columns,r.rows))
        self.assertEqual([('A1','A2')],r.merges)
        roundtrip(self,r.draft)
        s = Sketch(Surface())
        a = lines(s,[(0.,0.,0.),(2.,0.,0.)])
        b = lines(s,[(0.,2.,0.),(1.,2.,0.),(2.,2.,0.)])
        r = joins.bridge(s,a,b,amount=.5)
        self.assertEqual((2,4),(r.columns,r.rows))
        self.assertFalse(r.merges)
        roundtrip(self,r.draft)
        self.assertRaises(Problem,joins.bridge,s,a,b,amount=.001)

    def test_drag_free_and_target(self):
        s = Sketch(Surface())
        a = lines(s,[(0.,0.,0.),(2.,0.,0.)])
        trail = [(1.,0.,0.),(1.4,1.,0.),(1.,2.,0.)]
        for b in (set(),lines(s,[(0.,3.,0.),(2.,3.,0.)])):
            result = joins.bridge(s,a,b,rule=2,rows=4,trail=trail)
            self.assertEqual(4,len(result.draft.output()[1]))
            self.assertAlmostEqual(2.4,max(p[0] for p in result.draft.output()[0]))
            roundtrip(self,result.draft)

    def test_ring_shift(self):
        s = Sketch(Tube())
        def ring(z):
            pts = [(cos(i*pi/6),sin(i*pi/6),z) for i in range(12)]
            a = lines(s,pts)
            s.edges.add(edge(min(a),max(a)))
            return a
        a,b = ring(0.),ring(1.)
        for shift in (0,1):
            res = joins.bridge(s,a,b,rule=2,rows=4,offset=shift)
            self.assertEqual((60,48),tuple(map(len,res.draft.output())))
            for p in res.draft.output()[0]:
                self.assertAlmostEqual(1.,length(p[:2]+(0.,)))
            roundtrip(self,res.draft)
        self.assertEqual(12,len(joins.weld(s,a,b).draft.points))

    def test_two_sided_aspect_ratio_gradation(self):
        s = Sketch(Surface(),(4,True,35))
        rect(s)
        for x,y in [(5,0),(9,0),(9,2),(5,2)]:
            s.append((x,y,0.))
        s.finish()
        result = joins.bridge(s,{2,3},{5,8},merge=False)
        self.assertEqual(4,result.rows)
        v = result.draft.regions['A3'].grid.vertices
        xs = sorted(set(round(p[0],7) for p in v))
        self.assertEqual(5,len(xs))
        self.assertAlmostEqual(.5,xs[1]-xs[0])
        self.assertAlmostEqual(1.,xs[4]-xs[3])

    def test_curved_surface_spacing(self):
        s = Sketch(Tube())
        a = lines(s,[(1.,0.,0.),(1.,0.,1.)])
        b = lines(s,[(0.,1.,0.),(0.,1.,1.)])
        result = joins.bridge(s,a,b,amount=.25)
        self.assertEqual(6,result.rows)
        pts = [p for p in result.draft.output()[0] if p[2]==0]
        lengths = [length(sub(i,j)) for i,j in zip(pts,pts[1:])]
        self.assertLess(max(lengths)-min(lengths),.001)


class Smooth(unittest.TestCase):
    def test_unfixed_border_slides_and_pins_are_optional(self):
        s = plates()
        r = s.regions['A1']
        i = r.grid.vertices.index((1.,1.,0.))
        j = r.grid.vertices.index((1.,0.,0.))
        r.grid = r.grid.displaced({i:(1.1,1.,0.),j:(1.1,0.,0.)})
        r.grid.pinned.add(i)
        fixed = Relaxation(s,{'A1'}).preview(100).regions['A1'].grid.vertices
        free = Relaxation(s,{'A1'},False,False).preview(100).regions['A1'].grid.vertices
        self.assertEqual((1.1,1.1),(fixed[i][0],fixed[j][0]))
        self.assertTrue(free[i][0]<1.1 and free[j][0]<1.1 and not free[j][1])

    def test_independent_previews_and_pins(self):
        s = plates()
        r = s.regions['A1']
        i = r.grid.vertices.index((1.,1.,0.))
        r.grid = r.grid.displaced({i:(1.15,1.,0.)})
        before = s.output()
        op = Relaxation(s,{'A1'})
        mid = op.preview(50)
        self.assertEqual(before,op.preview(0).output())
        self.assertNotEqual(mid.output(),op.preview(100).output())
        self.assertEqual(mid.output(),op.preview(50).output())
        self.assertEqual(before,s.output())
        self.assertIs(mid.regions['A2'].grid,s.regions['A2'].grid)
        for rim in r.grid.rims:
            for j in rim:
                self.assertEqual(r.grid.vertices[j],mid.regions['A1'].grid.vertices[j])
        self.assertLess(mid.regions['A1'].grid.vertices[i][0],1.15)
        roundtrip(self,mid)
        s.regions['A2'].visible = False
        self.assertRaises(Problem,Relaxation,s,{'A1','A2'})
        self.assertRaises(Problem,op.preview,101)

    def test_multi_segment_chain_weld_and_bridge(self):
        from topoline import paving, editing
        def make_two_chains(right2_count):
            s = Sketch(plates().surface)
            s.points = {1:(-2,0,0),2:(-1,0,0),3:(-1,1,0),4:(-2,1,0),5:(-1,2,0),6:(-2,2,0),
                        7:(1,0,0),8:(2,0,0),9:(2,1,0),10:(1,1,0),11:(1,2,0),12:(2,2,0)}
            s.point_id = 12
            s.edges = {(1,2),(2,3),(3,4),(4,1),(3,5),(5,6),(6,4),
                       (7,8),(8,9),(9,10),(10,7),(9,12),(12,11),(11,10)}
            for loop, c in (([1,2,3,4],4),([4,3,5,6],4),([7,8,9,10],4)):
                g = paving.patch([s.points[i] for i in loop], s.surface,
                                 paving.Rule(c,True,35.,paving.AUTO,0), {})
                s._add(loop, g)
            r3 = s.regions['A3']
            shared = {(s.points[10],s.points[9]):[r3.grid.vertices[i] for i in r3.grid.rims[2][::-1]],
                      (s.points[9],s.points[10]):[r3.grid.vertices[i] for i in r3.grid.rims[2]]}
            g4 = paving.patch([s.points[i] for i in [10,9,12,11]], s.surface,
                              paving.Rule(right2_count,True,35.,paving.AUTO,0), shared)
            s._add([10,9,12,11], g4)
            return s
        s_eq = make_two_chains(4)
        s_eq.lines = {(2,3),(3,5),(7,10),(10,11)}
        self.assertTrue(editing.two_edge_chains(s_eq))
        left, right = editing._split_edge_groups(s_eq.lines)
        rw = joins.weld_edges(s_eq, left, right, 0, 0., False, 0, merge=True)
        self.assertEqual(len(rw.pairs), 9)
        rb = joins.bridge(s_eq, {2,3,5}, {7,10,11}, rule=2, rows=2, merge=True, adaptive=True)
        self.assertEqual((rb.columns, rb.rows), (8, 2))
        s_un = make_two_chains(6)
        s_un.lines = {(2,3),(3,5),(7,10),(10,11)}
        self.assertTrue(editing.two_edge_chains(s_un))
        self.assertRaises(Problem, joins.weld_edges, s_un, left, right, 0, 0., False, 0, merge=True)
        rbu = joins.bridge(s_un, {2,3,5}, {7,10,11}, rule=2, rows=4, merge=True, adaptive=True)
        self.assertTrue(rbu.transitions)

    def test_bridge_protects_hard_crease(self):
        class LSurface(object):
            name = 'L'
            center = (0., 0., 0.)
            size = 4.
            unit_scale = 1.
            def valid(self):
                return True
            def closest(self, p):
                x, y, z = p
                if z >= x:
                    return (max(0., min(2., x)), max(0., min(2., y)), 2.)
                return (2., max(0., min(2., y)), max(0., min(2., z)))
            def normal(self, p):
                x, _, z = p
                return (0., 0., 1.) if z >= x else (1., 0., 0.)
        from topoline import paving
        surf = LSurface()
        s = Sketch(surf)
        # Top patch on z=2 (x in [0.5, 1.5], y in [0, 1]) and side patch on x=2 (z in [0.5, 1.5], y in [0, 1]).
        s.points = {1:(0.5,0.,2.), 2:(1.5,0.,2.), 3:(1.5,1.,2.), 4:(0.5,1.,2.),
                    5:(2.,0.,1.5), 6:(2.,0.,0.5), 7:(2.,1.,0.5), 8:(2.,1.,1.5)}
        s.point_id = 8
        s.edges = {(1,2),(2,3),(3,4),(4,1),(5,6),(6,7),(7,8),(8,5)}
        for lp in ([1,2,3,4], [5,6,7,8]):
            g = paving.patch([s.points[i] for i in lp], surf, paving.Rule(4,True,35.,paving.AUTO,0), {})
            s._add(lp, g)
        res = joins.bridge(s, {2,3}, {5,8}, rule=2, rows=4, merge=False, adaptive=False)
        grid = res.bridge_grid
        self.assertTrue(grid.pinned)
        pinned_pts = [grid.vertices[i] for i in grid.pinned]
        self.assertTrue(len(pinned_pts) >= 5)
        for p in pinned_pts:
            self.assertLess(abs(p[0] - 2.), 1.e-4)
            self.assertLess(abs(p[2] - 2.), 1.e-4)

    def test_weld_without_merge_shares_seam_samples(self):
        from topoline.project import encode, decode
        from test_geometry import Plane
        s = Sketch(Plane())
        for pt in ((0.,0.,0.),(1.,0.,0.),(1.,1.,0.),(0.,1.,0.)):
            s.append(pt)
        s.append(node=1)
        for pt in ((1.1,0.,0.),(2.1,0.,0.),(2.1,1.,0.),(1.1,1.,0.)):
            s.append(pt)
        s.append(node=5)
        res = joins.weld_edges(s, {edge(2,3)}, {edge(5,8)}, position=0, merge=False)
        d = res.draft
        self.assertEqual(sorted(d.regions.keys()), ['A1', 'A2'])
        self.assertFalse(res.merges)
        self.assertEqual(d.welded_edges, frozenset([edge(2, 3)]))
        verts, faces = d.output()
        self.assertEqual((len(verts), len(faces)), (153, 128))
        restored, _ = decode(encode(d, (0, 8, 1., 35., 5., .3)), d.surface)
        self.assertEqual(restored.welded_edges, frozenset([edge(2, 3)]))
        rv, rf = restored.output()
        self.assertEqual((len(rv), len(rf)), (153, 128))
        restored.selected = {'A1', 'A2'}
        restored.merge()
        self.assertEqual(len(restored.regions), 1)
        mv, mf = restored.output()
        self.assertEqual((len(mv), len(mf)), (153, 128))
