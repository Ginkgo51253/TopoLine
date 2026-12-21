# -*- coding: utf-8 -*-
import unittest
from test_geometry import Plane, square, Problem
from topoline.model import Sketch, edge
from topoline import paving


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

    def test_weld_adjacent_corner_rebuilds_and_preserves_selection(self):
        s = self.s
        s.nodes = {1}
        s.lines = {(1,2),(1,4)}
        original = s.points[2]
        s.weld(1,2)
        self.assertNotIn(1,s.points)
        self.assertEqual(original,s.points[2])
        self.assertEqual({2},s.nodes)
        self.assertEqual({(2,4)},s.lines)
        r = s.regions['A1']
        self.assertEqual({2,3,4},r.nodes)
        self.assertEqual({(2,3),(3,4),(2,4)},s.edges)
        r.grid.validate()

    def test_weld_open_chain_can_fill_and_remove_duplicate_edges(self):
        s = Sketch(Plane())
        for p in square+[(.02,0.,0.)]:
            s.append(p)
        s.weld(5,1)
        self.assertEqual(4,len(s.edges))
        self.assertEqual(64,len(s.output()[1]))
        self.assertFalse(s.chain or s.fresh)
        s.append(node=2)
        s.append((.01,0.,0.))
        s.weld(6,1)
        self.assertEqual(4,len(s.edges))
        self.assertEqual(1,len(s.regions))

    def test_weld_protection(self):
        from topoline.history import clone, same
        s = self.s
        for locked,visible,node in ((True,True,2),(False,False,2),(False,True,3)):
            self.r.locked,self.r.visible = locked,visible
            old = clone(s)
            self.assertRaises(Problem,s.weld,1,node)
            self.assertTrue(same(old,s))
        s.weld(1,2)
        old = clone(s)
        self.assertRaises(Problem,s.weld,2,3)
        self.assertTrue(same(old,s))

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
        self.assertEqual(64, len(s.output()[1]))
        s.set_rules(paving.Rule(4, True, 35, paving.AUTO, 0))
        self.assertEqual(16, len(s.output()[1]))
        s.remove()
        self.assertFalse(s.points or s.edges)
        for point in square:
            s.append(point)
        self.assertEqual('A2', s.finish().name)

    def test_mirror_merge(self):
        s = self.s
        s.relax((1.75,0.,0.), 1, .3, lambda p: True)
        self.assertEqual(1, self.r.grid.version)
        s.mirror(0)
        self.assertEqual(128, len(s.output()[1]))
        s.selected.add('A1')
        r = s.merge()
        self.assertEqual(6, len(r.loop))
        self.assertEqual(1, len(s.regions))
        self.assertIn(edge(1,4), s.edges)
        self.assertEqual((153, 128), tuple(map(len,s.output())))

    def test_erase_shared_edge_keeps_merged_l_shape_region(self):
        # Build two adjacent quads forming a bent L-shape (6 vertices), then delete the shared edge.
        s = Sketch(Plane())
        for p in ((0.,0.,0.), (1.,0.,0.), (1.,2.,0.), (0.,2.,0.)):
            s.append(p)
        r1 = s.finish()
        s.append(node=3)
        s.append((3.,2.6,0.))
        s.append((3.,3.6,0.))
        r2 = s.append(node=4)
        self.assertEqual(2, len(s.regions))
        shared_edge = edge(3, 4)
        self.assertIn(shared_edge, r1.guides & r2.guides)
        s.erase([], [shared_edge])
        # The outer L-shape stays an active region and rebuilds into 128 regular quads.
        self.assertEqual(1, len(s.regions))
        kept = next(iter(s.regions.values()))
        self.assertEqual(6, len(kept.loop))
        self.assertIsNotNone(kept.grid)
        self.assertEqual(128, len(kept.grid.faces))
        self.assertNotIn(shared_edge, s.edges)

    def test_erase_internal_seam_of_merged_region_rebuilds(self):
        s = Sketch(Plane())
        for p in ((0.,0.,0.), (1.,0.,0.), (1.,2.,0.), (0.,2.,0.)):
            s.append(p)
        r1 = s.finish()
        s.append(node=3)
        s.append((3.,2.6,0.))
        s.append((3.,3.6,0.))
        r2 = s.append(node=4)
        s.selected = {r1.key, r2.key}
        merged = s.merge()
        self.assertEqual(2, len(merged.parts))
        s.erase([], [edge(3, 4)])
        self.assertEqual(1, len(s.regions))
        self.assertEqual(1, len(merged.parts))
        self.assertEqual(128, len(merged.grid.faces))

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

    def test_erase_two_points_preserves_intact_merged_part(self):
        from test_joins import plates
        from topoline import joins
        from topoline.history import clone
        from topoline.project import encode, decode
        s = plates(8, 8)
        res = joins.bridge(s, {2, 3}, {5, 8}, rule=2, rows=5, merge=True, adaptive=False)
        d = res.draft
        self.assertEqual(len(d.regions), 1)
        orig_region = next(iter(d.regions.values()))
        self.assertEqual(len(orig_region.parts), 3)
        self.assertEqual(len(orig_region.grid.faces), 168)
        # Erase both points of the 3rd vertical seam at once (Figure 1 -> Figure 2).
        d1 = clone(d)
        d1.erase({5, 8}, set())
        self.assertEqual(len(d1.regions), 1)
        kept = next(iter(d1.regions.values()))
        self.assertEqual(len(kept.parts), 1)
        self.assertIsNotNone(kept.grid)
        self.assertEqual(len(kept.grid.faces), 64)
        self.assertEqual(set(kept.nodes), {1, 2, 3, 4})
        # Round-trip save/load verifies rims, seams, and vertex references are valid.
        restored, _ = decode(encode(d1, (0, 8, 1., 35., 5., .3)), d1.surface)
        self.assertEqual(len(restored.regions), 1)
        self.assertEqual(len(next(iter(restored.regions.values())).grid.faces), 64)
        # Erase them one by one also keeps the intact left quad part and its 64 faces.
        d2 = clone(d)
        d2.erase({5}, set())
        d2.erase({8}, set())
        self.assertEqual(len(d2.regions), 1)
        kept2 = next(iter(d2.regions.values()))
        self.assertEqual(len(kept2.parts), 1)
        self.assertEqual(len(kept2.grid.faces), 64)

    def test_erase_middle_seam_splits_merged_region(self):
        from test_joins import plates
        from topoline import paving
        from topoline.history import clone
        from topoline.project import encode, decode
        s = Sketch(plates().surface)
        pts, pid = {}, 1
        for y in range(4):
            for x in range(3):
                pts[pid] = (float(x), float(y), 0.)
                pid += 1
        s.points, s.point_id = pts, 12
        for y in range(3):
            for x in range(2):
                a = y*3+x+1
                lp = [a, a+1, a+4, a+3]
                g = paving.patch([s.points[i] for i in lp], s.surface,
                                 paving.Rule(4,True,35.,paving.AUTO,0), {})
                s._add(lp, g)
                for i in range(4):
                    u, v = lp[i], lp[(i+1)%4]
                    s.edges.add((min(u,v), max(u,v)))
        s.selected = set(s.regions.keys())
        s.merge()
        self.assertEqual(len(s.regions), 1)
        # Deleting left or right stays as 1 connected region (5 parts).
        for edge_to_del in ({(4,7)}, {(6,9)}):
            d = clone(s)
            d.erase(set(), edge_to_del)
            self.assertEqual(len(d.regions), 1)
            self.assertEqual(len(next(iter(d.regions.values())).parts), 5)
        # Deleting middle seam or all three splits into 2 intact regions (2 parts each).
        for edges_to_del in ({(5,8)}, {(4,7),(5,8),(6,9)}):
            d = clone(s)
            d.erase(set(), edges_to_del)
            self.assertEqual(len(d.regions), 2)
            for r in d.regions.values():
                self.assertEqual(len(r.parts), 2)
                self.assertIsNotNone(r.grid)
                self.assertEqual(len(r.grid.faces), 32)
            restored, _ = decode(encode(d, (0, 8, 1., 35., 5., .3)), d.surface)
            self.assertEqual(len(restored.regions), 2)

    def test_erase_disconnected_and_multi_shared_edges(self):
        from topoline.history import clone
        # Two disconnected pairs each deleting their internal shared edge.
        s = Sketch(Plane())
        for ox in (0., 5.):
            s.append((ox, 0., 0.))
            a = s.point_id
            s.append((ox+1., 0., 0.))
            s.append((ox+1., 1., 0.))
            s.append((ox, 1., 0.))
            s.append(node=a)
            s.append(node=a+1)
            s.append((ox+2., 0., 0.))
            s.append((ox+2., 1., 0.))
            s.append(node=a+2)
        self.assertEqual(len(s.regions), 4)
        e1 = edge(2, 3)
        e2 = edge(8, 9)
        d = clone(s)
        d.erase(set(), {e1, e2})
        self.assertEqual(len(d.regions), 2)
        for r in d.regions.values():
            self.assertIsNotNone(r.grid)
            self.assertEqual(len(r.loop), 6)
        # Deleting internal seam on pair 1 and an outer edge on pair 2 does not drop pair 1.
        d2 = clone(s)
        d2.erase(set(), {e1, edge(7, 8)})
        self.assertEqual(sorted(d2.regions.keys()), ['A1', 'A4'])
        self.assertEqual(len(d2.regions['A1'].loop), 6)
        # Three regions in a row deleting both internal shared edges keeps one 8-point outer region.
        s3 = Sketch(Plane())
        for pt in ((0.,0.,0.),(1.,0.,0.),(1.,1.,0.),(0.,1.,0.)):
            s3.append(pt)
        s3.append(node=1)
        s3.append(node=2); s3.append((2.,0.,0.)); s3.append((2.,1.,0.)); s3.append(node=3)
        s3.append(node=5); s3.append((3.,0.,0.)); s3.append((3.,1.,0.)); s3.append(node=6)
        s3.erase(set(), {edge(2, 3), edge(5, 6)})
        self.assertEqual(len(s3.regions), 1)
        only = next(iter(s3.regions.values()))
        self.assertIsNotNone(only.grid)
        self.assertEqual(len(only.loop), 8)


if __name__ == '__main__':
    unittest.main()
