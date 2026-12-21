# -*- coding: utf-8 -*-
import unittest
from test_geometry import Plane, square
from test_network import rect
from topoline.model import Sketch
from topoline.interaction import (Gesture, Preview, pick, region_at, trace, style,
                                  Mark, DOT_SMALL, DOT_LARGE, edge_chain, extrude_edge_path,
                                  SmartAxisDrag, face_marks, FaceTiles, Tiles,
                                  PINK, WHITE, YELLOW, CLOSE, FOCUS)
from topoline.history import clone, same


class View(object):
    def project(self, p):
        return p[0]*100, p[1]*100

    def hit(self, xy):
        return xy[0]*.01, xy[1]*.01, 0.

    def visible(self, p):
        return p[0] < 1.9


class Interaction(unittest.TestCase):
    def setUp(self):
        self.sketch = Sketch(Plane())
        self.preview = Preview(self.sketch)
        self.g = Gesture(self)
        self.view = View()
        self.tabs = self
        self.box_cache = None
        self.boxes = []
        self.latest_region = None
        self.tool = 'density'
        self.through = type('Check',(),{'isChecked':lambda _:False})()

    def currentIndex(self):
        return 0

    def box(self, view, a=None, b=None):
        self.boxes.append((view,a,b))

    def select_latest_region(self, key):
        self.latest_region = key

    def apply_box_choice(self, cache):
        kind, items = cache['items'][cache['index']]
        s = self.sketch
        s.clear_selection()
        if kind == 'node':
            s.nodes = set(items)
        elif kind == 'line':
            s.lines = set(items)
        elif kind == 'region':
            s.select_regions(items)
        else:
            s.faces = set(items)
            s.selection_kind = 'face'

    def cycle_box(self):
        cache = self.box_cache
        if not cache or len(cache['items']) < 2:
            return False
        cache['index'] = (cache['index'] + 1) % len(cache['items'])
        self.apply_box_choice(cache)
        return True

    def paint(self):
        self.preview.groups()

    refresh = paint

    def added(self, region):
        self.region = region

    def click(self, xy, drag=None, double=False, ctrl=False, right=False, shift=False):
        self.g.press(self.view, xy, ctrl, shift, False, right, double)
        if drag:
            self.g.move(self.view, drag)
        self.g.release(self.view, drag or xy)

    def test_idle_selection_start_continue_and_split(self):
        s = self.sketch
        # Single click on surface starts stroke immediately.
        self.click((0,0))
        self.assertEqual([1],s.chain)
        self.click((100,0))
        self.assertEqual([1,2],s.chain)
        s.end_stroke()
        # Single click on edge splits, selects the new node, and starts drawing from it.
        self.click((50,0))
        self.assertEqual({(1,3),(2,3)},s.edges)
        self.assertEqual({3},s.nodes)
        self.assertEqual([3],s.chain)
        # Esc (end_stroke) keeps the new point and selection while stopping the stroke.
        s.end_stroke()
        self.assertEqual({3},s.nodes)
        self.assertEqual(3,len(s.points))
        self.assertFalse(s.chain)
        # Clicking empty surface while node 3 is selected clears selection instead of creating a point.
        self.click((100,100))
        self.assertFalse(s.nodes or s.lines or s.chain)
        self.assertEqual(3,len(s.points))
        # Single click on existing node starts a new stroke from it.
        self.click((0,0))
        self.assertEqual([1],s.chain)
        s.end_stroke()
        # Ctrl+LMB selects node; Ctrl+RMB deselects it.
        self.click((0,0),ctrl=True)
        self.assertEqual({1},s.nodes)
        self.click((0,0),ctrl=True,right=True)
        self.assertFalse(s.nodes)
        # Clicking surface when selection is empty starts a stroke.
        self.click((100,100))
        self.assertEqual([4],s.chain)
        s.end_stroke()
        # Background miss clears selection.
        s.nodes = {1}
        old_hit = self.view.hit
        self.view.hit = lambda xy: None
        try:
            self.click((500,500))
        finally:
            self.view.hit = old_hit
        self.assertFalse(s.nodes or s.lines or s.chain)
        self.assertEqual(4,len(s.points))

    def test_click_selects_while_previewing_and_after_finish(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s = self.sketch
        s.nodes = {4}
        s.lines = {(1,4)}
        # Single click on node starts stroke; RMB finishes keeping node cleared.
        self.click((0,0))
        self.assertEqual([1],s.chain)
        self.assertTrue(self.preview.hover(self.view,(-50,-50),False,False,False,5))
        self.finish = s.finish
        self.g.press(self.view,(-50,-50),False,False,False,True)
        self.g.release(self.view,(-50,-50))
        self.assertFalse(s.chain)
        # Ctrl+LMB picks node 1 cleanly.
        self.click((0,0),ctrl=True)
        self.assertIn(1,s.nodes)
        s.nodes = {1}
        s.lines.clear()
        s.erase(s.nodes,s.lines)
        self.refresh()
        self.assertEqual({2,3,4},set(s.points))
        self.assertEqual(3,len(s.edges))
        self.click((0,200),ctrl=True)
        s.erase(s.nodes,s.lines)
        self.assertFalse(s.chain or s.nodes or s.regions)
        self.assertEqual({2,3},set(s.points))

    def test_ctrl_click_after_pick_keeps_multiple_selection(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        self.click((0,0),ctrl=True)
        self.click((0,200),ctrl=True)
        self.assertEqual({1,4},self.sketch.nodes)
        self.assertFalse(self.sketch.chain)
        # Ctrl+RMB removes node 4 while keeping node 1.
        self.click((0,200),ctrl=True,right=True)
        self.assertEqual({1},self.sketch.nodes)

    def test_depth(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s, v = self.sketch, self.view
        self.assertEqual('A1', self.region.key)
        self.assertEqual(144, sum(len(path)-1 for path in trace(self.region.grid)))
        self.assertEqual((None,None), pick(s, self.preview, v, (200,0)))
        self.assertEqual((None,None), pick(s, self.preview, v, (200,80)))
        self.assertEqual('A1', region_at(s, v, (70,100), None, None))
        # Ctrl+LMB selects edge (1,4); clicking surface clears selection instead of creating a point.
        self.click((0,100),ctrl=True)
        self.assertEqual({(1,4)},s.lines)
        self.assertEqual(4,len(s.points))
        self.click((100,100))
        self.assertFalse(s.lines or s.chain)
        self.assertEqual(4,len(s.points))
        # Single click on edge splits and starts drawing from new point 5; Esc keeps point 5.
        self.click((0,100))
        self.assertEqual(5, len(s.points))
        self.assertEqual([5], s.chain)
        s.end_stroke()
        self.assertEqual(5, len(s.points))
        self.assertEqual({5}, s.nodes)
        # Newly filled patch keeps table row in s.selected while selection_kind=='guide';
        # clicking surface still starts drawing.
        self.click((0,0), (-20,-10))
        self.assertEqual((-.2,-.1,0.), s.points[1])
        self.assertFalse(s.chain)
        self.assertFalse(s.fresh)

    def test_hover_edge_snap_and_chord(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s = self.sketch
        v = self.view
        before = clone(s)
        def hint(xy, shift=False, alt=False, ctrl=False):
            return self.preview.hover(v,xy,ctrl,shift,alt,5)[0]
        self.assertEqual(FOCUS,hint((50,5))[0])
        self.assertEqual((.5,0.,0.),hint((50,5))[2][0])
        self.assertEqual((.5,0.,0.),hint((54,3))[2][0])
        self.assertAlmostEqual(.61,hint((61,3))[2][0][0])
        self.assertEqual(PINK,hint((6,0),alt=True)[0])
        self.assertEqual(33,len(hint((0,0),shift=True)[1][0]))
        # Ctrl hover over face interior shows yellow face mark.
        self.assertEqual(YELLOW,hint((100,100),ctrl=True)[0])
        self.assertTrue(same(s,before))
        self.click((54,3))
        self.assertEqual((.5,0.,0.),s.points[5])
        self.assertEqual([5],s.chain)
        self.assertEqual({5},s.nodes)
        self.assertEqual(YELLOW,hint((50,120))[0])
        self.assertEqual(PINK,hint((50,240))[0])
        self.assertEqual(CLOSE,hint((50,196))[0])
        self.click((50,196))
        self.assertEqual(2,len(s.regions))
        self.assertFalse(s.chain)
        self.assertEqual((.5,2.,0.),s.points[6])
        self.click((4,4))
        self.assertEqual([1],s.chain)
        self.assertEqual(6,len(s.points))

    def test_press_offset_and_group(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s = self.sketch
        self.click((5,0),(15,0))
        self.assertAlmostEqual(.1,s.points[1][0])
        self.assertFalse(s.chain)
        s.nodes.update((1,4))
        self.click((10,0),(20,0))
        self.assertAlmostEqual(.2,s.points[1][0])
        self.assertAlmostEqual(.1,s.points[4][0])
        self.click((100,4),(100,24))
        self.assertAlmostEqual(.2,s.points[1][1])
        self.assertAlmostEqual(.2,s.points[2][1])
        self.assertEqual(4,len(s.points))
        self.assertFalse(s.chain)

    def test_mixed_selection_from_selected_line_endpoint(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s = self.sketch
        for xy in ((0,200),(90,0)):
            self.click(xy,ctrl=True)
        self.assertEqual(({4},{(1,2)}),s.selection())
        self.click((3,2),(28,27))
        self.assertEqual(({4},{(1,2)}),s.selection())
        self.assertEqual((.25,.25,0.),s.points[1])
        self.assertEqual((2.25,.25,0.),s.points[2])
        self.assertEqual(square[2],s.points[3])
        self.assertEqual((.25,2.25,0.),s.points[4])
        self.assertFalse(s.chain)

    def test_ctrl_drag_shared_vertex_keeps_selection_until_click(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s = self.sketch
        s.lines = {(1,2),(1,4)}
        s.nodes = {1}
        self.g.press(self.view,(0,0),True,False,False,False)
        self.g.move(self.view,(3,0))
        self.assertEqual({1},s.nodes)
        self.g.move(self.view,(10,5))
        self.assertEqual((.1,.05,0.),s.points[1])
        self.g.release(self.view,(25,0))
        self.assertEqual(({1},{(1,2),(1,4)}),s.selection())
        self.assertEqual([.25,2.25,2.,.25],[s.points[i][0] for i in range(1,5)])
        # Ctrl+RMB click removes node 1 while keeping lines.
        self.click((25,0),(27,1),ctrl=True,right=True)
        self.assertEqual((set(),{(1,2),(1,4)}),s.selection())
        self.assertEqual((.25,0.,0.),s.points[1])

    def test_quick_drag_from_edge_between_selected_points(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s = self.sketch
        s.nodes = set(s.points)
        self.g.press(self.view,(75,0),False,False,False,False)
        self.g.release(self.view,(100,25))
        self.assertEqual(({1,2,3,4},set()),s.selection())
        self.assertEqual([(x+.25,y+.25,z) for x,y,z in square],[s.points[i] for i in range(1,5)])
        self.assertFalse(s.chain)
        self.assertEqual(4,len(s.points))

    def test_drag_two_edges_prompts_weld_for_nearby_point(self):
        s = self.sketch
        for p in square+[(.25,.30,0.)]:
            s.new_point(p)
        s.edges = {(1,2),(3,4)}
        self.refresh()
        prompts = []
        accept = [False]
        self.confirm_weld = lambda src, tgt: (prompts.append((src, tgt)) or accept[0])
        for xy in ((90,0),(90,200)):
            self.click(xy,ctrl=True)
        self.click((0,0),(25,25))
        self.assertEqual([(1,5)],prompts)
        self.assertEqual((set(),s.edges),s.selection())
        self.assertEqual((.25,.30,0.),s.points[5])
        self.assertEqual([(x+.25,y+.25,z) for x,y,z in square],[s.points[i] for i in range(1,5)])
        self.click((100,225),(75,200))
        self.assertEqual(square,[s.points[i] for i in range(1,5)])
        # Confirming merges point 1 into point 5.
        accept[0] = True
        self.click((0,0),(25,25))
        self.assertEqual([(1,5),(1,5)],prompts)
        self.assertNotIn(1,s.points)
        self.assertEqual((.25,.30,0.),s.points[5])

    def test_box_select_and_f_cycle_and_ctrl_box(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s = self.sketch
        # Box covering whole region with Select-through on selects nodes first, then F cycles line -> face -> node.
        self.through = type('Check',(),{'isChecked':lambda _:True})()
        old_vis = self.view.visible
        self.view.visible = lambda p: True
        try:
            self.click((-10,-10),(220,220))
            self.assertEqual('guide',s.selection_kind)
            self.assertEqual({1,2,3,4},s.nodes)
            self.assertFalse(s.lines)
            self.assertTrue(self.cycle_box())
            self.assertEqual('guide',s.selection_kind)
            self.assertFalse(s.nodes)
            self.assertEqual(s.edges,s.lines)
            self.assertTrue(self.cycle_box())
            self.assertEqual('face',s.selection_kind)
            self.assertEqual(64,len(s.faces))
            # Ctrl+RMB box removes faces inside a sub-rect.
            self.click((-10,-10),(120,120),ctrl=True,right=True)
            self.assertEqual('face',s.selection_kind)
            self.assertLess(len(s.faces),64)
            self.assertGreater(len(s.faces),0)
            # In-place click inside selected face is a no-op.
            before_faces = set(s.faces)
            self.click((180,180))
            self.assertEqual(before_faces,s.faces)
            self.assertFalse(s.chain)
        finally:
            self.view.visible = old_vis

    def test_ctrl_double_click_edge_chain_and_region(self):
        s = self.sketch
        for p in [(0,0,0),(.5,0,0),(1.,0,0),(1.5,0,0),(0,1.,0),(1.,1.,0)]:
            s.new_point(p)
        s.edges = {(1,2),(2,3),(3,4),(1,5),(3,6)}
        self.refresh()
        # Double-clicking (1,2) continues straight through T-junction 3 to (3,4)
        # and stops at the 90-degree corner at node 1.
        self.click((25,0),ctrl=True,double=True)
        self.assertEqual({(1,2),(2,3),(3,4)},s.lines)
        # Ctrl+RMB double-click removes the same chain.
        self.click((25,0),ctrl=True,right=True,double=True)
        self.assertFalse(s.lines)
        # Region double-click on filled patch.
        s2 = Sketch(Plane())
        self.sketch = s2
        self.preview = Preview(s2)
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        # Immediately after creating A1, s2.selected highlights A1 while selection_kind=='guide'.
        self.assertEqual('guide',s2.selection_kind)
        self.assertEqual({'A1'},s2.selected)
        # Clicking surface when selection_kind=='guide' and no guides selected starts a stroke.
        self.click((100,100))
        self.assertEqual([5],s2.chain)
        s2.back()
        self.refresh()
        self.assertEqual(4,len(s2.points))
        self.click((100,100),ctrl=True,double=True)
        self.assertEqual('region',s2.selection_kind)
        self.assertEqual({'A1'},s2.selected)
        self.assertEqual('A1',self.latest_region)
        # Clicking outside the selected region clears region selection instead of creating a point.
        self.click((300,300))
        self.assertEqual('guide',s2.selection_kind)
        self.assertFalse(s2.selected or s2.chain)
        self.assertEqual(4,len(s2.points))
        # Sequential Ctrl+LMB single-click + double-click adds multiple regions in order.
        self.region_order = []
        self.click((100,100),ctrl=True)
        self.click((100,100),ctrl=True,double=True)
        self.assertEqual({'A1'},s2.selected)
        # Add adjacent region A2 and double-click it while A1 is selected.
        old_vis = self.view.visible
        self.view.visible = lambda p: True
        try:
            s2.clear_selection()
            for p in [(2,0,0),(4,0,0),(4,2,0),(2,2,0)]:
                self.click(self.view.project(p))
            self.assertIn('A2',s2.regions)
            self.click((100,100),ctrl=True)
            self.click((100,100),ctrl=True,double=True)
            self.click((300,100),ctrl=True)
            self.click((300,100),ctrl=True,double=True)
            self.assertEqual('region',s2.selection_kind)
            self.assertEqual({'A1','A2'},s2.selected)
            self.assertEqual(['A1','A2'],self.region_order)
        finally:
            self.view.visible = old_vis

    def test_alt_target_matches_deletion(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s, v = self.sketch, self.view
        def hover(xy):
            return self.preview.hover(v,xy,False,False,True,5)
        self.assertEqual([(PINK,[],[square[0]])],hover((4,0)))
        self.assertEqual([],hover((200,90)))
        self.assertEqual([],hover((50,50)))
        self.assertEqual([(PINK,[self.preview.guides[1,2]],[])],hover((60,4)))
        # Alt+LMB drag >= 4px (e.g. Maya orbit starting near an edge) must NOT delete.
        self.g.press(v,(60,4),False,False,True,False)
        self.g.move(v,(80,4))
        self.g.release(v,(80,4))
        self.assertEqual(4,len(s.edges))
        self.assertTrue(s.regions)
        # Alt+LMB click < 4px deletes the highlighted edge.
        self.g.press(v,(60,4),False,False,True,False)
        self.g.release(v,(60,4))
        self.assertEqual({(1,4),(2,3),(3,4)},s.edges)
        self.assertEqual(4,len(s.points))
        self.assertFalse(s.regions)
        self.assertFalse(hover((60,4)))

    def test_selected_point_small_jitter_still_starts_stroke(self):
        # A 5px jitter when clicking an already-selected point with an attached
        # selected edge must start a stroke instead of entering group drag.
        s = self.sketch
        rect(s)
        s.nodes = {1}
        s.lines = {(1, 2)}
        self.paint()
        self.g.press(self.view, (0, 0), False, False, False, False)
        self.g.move(self.view, (5, 0))
        self.g.release(self.view, (5, 0))
        self.assertEqual([1], s.chain)

    def test_drag_ignores_grazing_silhouette_jump(self):
        # A tiny screen move with an implausibly large 3D hit jump must be ignored.
        s = self.sketch
        rect(s)
        self.paint()
        old_pos = s.points[1]
        self.g.press(self.view, (0, 0), False, False, False, False)
        self.g.move(self.view, (10, 0))
        moved = s.points[1]
        self.assertNotEqual(old_pos, moved)
        original_hit = self.view.hit
        self.view.hit = lambda xy: (100., 100., 0.)
        try:
            self.g.move(self.view, (12, 0))
            self.assertEqual(moved, s.points[1])
        finally:
            self.view.hit = original_hit
        self.g.release(self.view, (12, 0))

    def test_hover_projection_cache_and_camera_change(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        class Camera(View):
            x = calls = 0

            def stamp(self):
                return self.x

            def project(self,p):
                self.calls += 1
                return (p[0]*100+self.x,p[1]*100)
        v = Camera()
        self.assertEqual((1,None),pick(self.sketch,self.preview,v,(0,0)))
        n = v.calls
        for x in range(10,160):
            self.assertEqual((None,(1,2)),pick(self.sketch,self.preview,v,(x,3)))
        self.assertEqual(n,v.calls)
        v.x = -130
        self.assertEqual((1,None),pick(self.sketch,self.preview,v,(-130,0)))
        self.assertGreater(v.calls,n)

    def test_hover_cursor_and_ctrl_styles(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s, v = self.sketch, self.view
        # Idle surface shows a smaller creation dot; suppressed when selection exists.
        idle = self.preview.hover(v, (-40, -40), False, False, False, 0)
        self.assertEqual(1, len(idle))
        self.assertEqual((FOCUS, [], [(-.4, -.4, 0.)]), idle[0])
        self.assertEqual((DOT_SMALL, 1.), style(idle[0]))
        self.assertEqual([], self.preview.hover(v, (-40, -40), False, False, False, 0, allow_create=False))
        # Idle snap to point / edge keeps large dot; edge stays thin (1 px).
        pt_snap = self.preview.hover(v, (4, 0), False, False, False, 0)[0]
        self.assertEqual((DOT_LARGE, 1.), style(pt_snap))
        edge_snap = self.preview.hover(v, (50, 3), False, False, False, 0)[0]
        self.assertEqual((DOT_LARGE, 1.), style(edge_snap))
        self.assertTrue(edge_snap[1] and edge_snap[2])
        # Ctrl hover: point shows large dot only; edge shows thick white line with no dot;
        # face shows yellow marks only when allow_faces is True.
        ctrl_pt = self.preview.hover(v, (4, 0), True, False, False, 0)[0]
        self.assertEqual((FOCUS, [], [square[0]]), ctrl_pt)
        self.assertEqual(DOT_LARGE, style(ctrl_pt)[0])
        ctrl_edge = self.preview.hover(v, (50, 3), True, False, False, 0)[0]
        self.assertEqual((WHITE, [self.preview.guides[(1, 2)]], []), ctrl_edge)
        self.assertEqual(3., style(ctrl_edge)[1])
        self.assertEqual(YELLOW, self.preview.hover(v, (100, 100), True, False, False, 0)[0][0])
        self.assertEqual([], self.preview.hover(v, (100, 100), True, False, False, 0, allow_faces=False))
        # Ctrl hover on empty surface shows no creation dot.
        self.assertEqual([], self.preview.hover(v, (-40, -40), True, False, False, 0))
        # Drawing: free cursor uses small dot, snap uses large dot, duplicate edge shrinks dot.
        self.click((0, 0))
        self.assertEqual([1], s.chain)
        free = self.preview.hover(v, (-40, -40), False, False, False, 0)[0]
        self.assertEqual(DOT_SMALL, style(free)[0])
        dup = self.preview.hover(v, (4, 200), False, False, False, 0)[0]
        self.assertEqual(FOCUS, dup[0])
        self.assertEqual(DOT_SMALL, style(dup)[0])
        on_edge = self.preview.hover(v, (150, 3), False, False, False, 0)[0]
        self.assertEqual(FOCUS, on_edge[0])
        self.assertEqual(DOT_SMALL, style(on_edge)[0])
        # Snapping to an opposite edge not incident to the stroke start keeps large dot.
        snapped = self.preview.hover(v, (100, 197), False, False, False, 0)[0]
        self.assertEqual(CLOSE, snapped[0])
        self.assertEqual(DOT_LARGE, style(snapped)[0])
        # Mark equality accounts for explicit dot_radius / line_width.
        a = Mark(FOCUS, [], [(0., 0., 0.)], dot_radius=DOT_SMALL)
        b = Mark(FOCUS, [], [(0., 0., 0.)], dot_radius=DOT_LARGE)
        self.assertNotEqual(a, b)
        self.assertEqual(a, Mark(FOCUS, [], [(0., 0., 0.)], dot_radius=DOT_SMALL))

    def test_loop_select_three_adjacent_quads_and_angle_threshold(self):
        # Reproduce 3 adjacent quads (A1, A2, A3): clicking bottom edge of A3
        # must select the 3 bottom edges rather than wrapping around A3's right/top edges.
        s = Sketch(Plane(), (1, True, 35, 0))
        ids = {}
        for j, y in enumerate((0., .4)):
            for i, x in enumerate((0., .4, .8, 1.2)):
                ids[(i, j)] = s.new_point((x, y, 0.))
        for i in range(3):
            a, b, c, d = ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]
            for u, v in ((a, b), (b, c), (c, d), (d, a)):
                s.edges.add(tuple(sorted((u, v))))
        s._update([(s._add([ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]], None),
                    [[ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]]]) for i in range(3)])
        bottom = tuple(tuple(sorted((ids[(i, 0)], ids[(i+1, 0)]))) for i in range(3))
        right_edge = tuple(sorted((ids[(3, 0)], ids[(3, 1)])))
        seam_mid = tuple(sorted((ids[(1, 0)], ids[(1, 1)])))
        self.assertEqual(set(bottom), edge_chain(s, bottom[2], 45.))
        # Raising threshold above 90 degrees allows turning the corner.
        turned = edge_chain(s, bottom[2], 100.)
        self.assertIn(right_edge, turned)
        # Selecting an edge chain is additive with an existing selection.
        self.sketch = s
        self.preview = Preview(s)
        self.loop_angle_value = lambda: 45.
        s.nodes.clear()
        s.lines = {seam_mid}
        self.refresh()
        self.click((100, 0), ctrl=True, double=True)
        self.assertEqual({seam_mid} | set(bottom), s.lines)
        # Free smooth 12-point ring stays fully selected at 45 deg (turn = 30 deg).
        from math import cos, sin, pi
        ring = Sketch(Plane())
        r_ids = [ring.new_point((.5+.4*cos(2*pi*k/12), .5+.4*sin(2*pi*k/12), 0.)) for k in range(12)]
        r_edges = {tuple(sorted((r_ids[k], r_ids[(k+1)%12]))) for k in range(12)}
        ring.edges = set(r_edges)
        self.assertEqual(r_edges, edge_chain(ring, next(iter(r_edges)), 45.))
        # Extrude path helper follows the full bottom boundary for middle-drag.
        path = extrude_edge_path(s, [bottom[2]], True, 45.)
        self.assertEqual([ids[(0, 0)], ids[(1, 0)], ids[(2, 0)], ids[(3, 0)]], path)

    def test_extrude_direct_left_and_middle_drag_without_selection(self):
        s = Sketch(Plane(), (1, True, 35, 0))
        ids = {}
        for j, y in enumerate((0., .4)):
            for i, x in enumerate((0., .4, .8, 1.2)):
                ids[(i, j)] = s.new_point((x, y, 0.))
        for i in range(3):
            a, b, c, d = ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]
            for u, v in ((a, b), (b, c), (c, d), (d, a)):
                s.edges.add(tuple(sorted((u, v))))
        s._update([(s._add([ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]], None),
                    [[ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]]]) for i in range(3)])
        s.clear_selection()
        self.sketch = s
        self.preview = Preview(s)
        self.held = 'extrude'
        self.active_tool = None
        self.copy_rows = type('Spin', (), {'value': lambda _: 1})()
        self.axis_snap = type('Group', (), {'checkedId': lambda _: 0})()
        self.loop_angle_value = lambda: 45.
        self.last_extrude = None
        self.host = type('Host', (), {'draw': lambda *_: None})()
        self.refresh()
        # No selection + D+LMB drags only the single edge under cursor (1 column).
        self.g.press(self.view, (100, 0), False, False, False, False, False, False)
        self.g.move(self.view, (100, -40))
        self.g.release(self.view, (100, -40))
        self.assertEqual(4, len(self.sketch.regions))
        self.assertEqual(1, len(self.sketch.regions['A4'].grid.faces))
        # No selection + D+MMB drags the full 3-edge bottom boundary (3 columns).
        s2 = clone(s)
        self.sketch = s2
        self.preview = Preview(s2)
        self.refresh()
        self.g.press(self.view, (100, 0), False, False, False, False, False, True)
        self.g.move(self.view, (100, -40))
        self.g.release(self.view, (100, -40))
        self.assertEqual(4, len(self.sketch.regions))
        self.assertEqual(3, len(self.sketch.regions['A4'].grid.faces))
        # Selection present + D+MMB also expands to the full bottom boundary chain.
        s3 = clone(s)
        s3.lines = {tuple(sorted((ids[(2, 0)], ids[(3, 0)])))}
        self.sketch = s3
        self.preview = Preview(s3)
        self.refresh()
        self.g.press(self.view, (100, 0), False, False, False, False, False, True)
        self.g.move(self.view, (100, -40))
        self.g.release(self.view, (100, -40))
        self.assertEqual(4, len(self.sketch.regions))
        self.assertEqual(3, len(self.sketch.regions['A4'].grid.faces))
        # Cancelling a direct D+LMB drag leaves selection untouched.
        s4 = clone(s)
        self.sketch = s4
        self.preview = Preview(s4)
        self.refresh()
        self.g.press(self.view, (100, 0), False, False, False, False, False, False)
        self.g.move(self.view, (100, -40))
        self.g.mode = None
        self.assertFalse(s4.nodes)
        self.assertFalse(s4.lines)
        self.assertEqual(3, len(s4.regions))

    def test_extrude_continuation_switches_to_new_free_edge(self):
        s = Sketch(Plane(), (1, True, 35, 0))
        ids = {}
        for j, y in enumerate((0., .4)):
            for i, x in enumerate((0., .4, .8)):
                ids[(i, j)] = s.new_point((x, y, 0.))
        for i in range(2):
            a, b, c, d = ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]
            for u, v in ((a, b), (b, c), (c, d), (d, a)):
                s.edges.add(tuple(sorted((u, v))))
        s._update([(s._add([ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]], None),
                    [[ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]]]) for i in range(2)])
        # Simulate just-extruded continuation on the left bottom edge.
        left_edge = tuple(sorted((ids[(0, 0)], ids[(1, 0)])))
        s.selection_kind = 'guide'
        s.nodes = {ids[(0, 0)], ids[(1, 0)]}
        s.lines = {left_edge}
        s.continuation = 'extrude'
        self.sketch = s
        self.preview = Preview(s)
        self.held = 'extrude'
        self.active_tool = None
        self.copy_rows = type('Spin', (), {'value': lambda _: 1})()
        self.axis_snap = type('Group', (), {'checkedId': lambda _: 0})()
        self.loop_angle_value = lambda: 45.
        self.last_extrude = None
        self.host = type('Host', (), {'draw': lambda *_: None})()
        self.refresh()
        # While holding D, pressing another free edge (right bottom at x=60, y=0) starts from it.
        self.g.press(self.view, (60, 0), False, False, False, False, False, False)
        self.assertEqual([ids[(1, 0)], ids[(2, 0)]], sorted(self.g.extrude_path))

    def test_smart_axis_drag_hysteresis_and_switch(self):
        class OrthoView(object):
            def project(self, p):
                return p[0]*100., p[1]*100.
        smart = SmartAxisDrag(OrthoView(), (0., 0., 0.), 1.)
        self.assertIsNone(smart.pick((0., 0.), (1., 0.), None))
        # Near X axis (10 deg) snaps to X (0).
        self.assertEqual(0, smart.pick((0., 0.), (100., 18.), None))
        # Slight veer (28 deg) stays latched on X due to hysteresis (exit > 32 deg).
        self.assertEqual(0, smart.pick((0., 0.), (100., 53.), 0))
        # Intentional veer (45 deg) releases back to free drag (None).
        self.assertIsNone(smart.pick((0., 0.), (100., 100.), 0))
        # Moving clearly toward Y axis (85 deg) snaps to Y (1).
        self.assertEqual(1, smart.pick((0., 0.), (9., 100.), 0))

    def test_box_cycle_region_and_face_marks_modes(self):
        # Two adjacent 2x2 quads so a box captures faces from both A1 and A2.
        s = Sketch(Plane(), (2, True, 35, 0))
        ids = {}
        for j, y in enumerate((0., .4)):
            for i, x in enumerate((0., .4, .8)):
                ids[(i, j)] = s.new_point((x, y, 0.))
        for i in range(2):
            a, b, c, d = ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]
            for u, v in ((a, b), (b, c), (c, d), (d, a)):
                s.edges.add(tuple(sorted((u, v))))
        s._update([(s._add([ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]], None),
                    [[ids[(i, 0)], ids[(i+1, 0)], ids[(i+1, 1)], ids[(i, 1)]]]) for i in range(2)])
        s.clear_selection()
        self.sketch = s
        self.preview = Preview(s)
        self.refresh()
        self.click((-10, -10), (90, 50))
        kinds = [k for k, _ in self.box_cache['items']]
        self.assertEqual(['node', 'line', 'face', 'region'], kinds)
        # Cycle: node -> line -> face -> region
        self.assertTrue(self.cycle_box())
        self.assertTrue(self.cycle_box())
        self.assertEqual('face', s.selection_kind)
        self.assertTrue(self.cycle_box())
        self.assertEqual('region', s.selection_kind)
        self.assertEqual({'A1', 'A2'}, s.selected)
        # Wireframe face marks (Max): deduplicated outer (3px) + inner (1px), no Tiles, no hatching.
        refs = [('A1', 0), ('A1', 1)]
        wire = face_marks(s, refs, YELLOW, fill=False)
        self.assertTrue(all(not isinstance(g[1], Tiles) for g in wire))
        self.assertEqual(2, len(wire))
        inner_g = [g for g in wire if style(g)[1] == 1.][0]
        outer_g = [g for g in wire if style(g)[1] == 3.][0]
        self.assertEqual(YELLOW, outer_g[0])
        self.assertEqual(1, len(inner_g[1]))
        self.assertEqual(6, len(outer_g[1]))
        # Filled face marks (Maya): FaceTiles only, zero outline lines, alpha 0.55.
        filled = face_marks(s, refs, YELLOW, fill=True)
        self.assertEqual(1, len(filled))
        self.assertIsInstance(filled[0][1], FaceTiles)
        self.assertIsInstance(filled[0][1], Tiles)
        self.assertEqual(0.55, filled[0][1].alpha)
        self.assertEqual(4, len(filled[0][1]))
