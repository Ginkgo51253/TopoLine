# -*- coding: utf-8 -*-
from __future__ import division
import unittest
from test_history import Surface
from test_network import rect,draw
from test_interaction import View
from topoline.geometry import Problem, rim_edges
from topoline.history import clone, same, Frame, History
from topoline.model import Sketch
from topoline.project import encode,decode
from topoline.interaction import Preview,face_index,face_marks,WHITE


class Faces(unittest.TestCase):
    def setUp(self):
        self.s = s = Sketch(Surface())
        self.r = rect(s)
        self.view = View()
        self.view.visible = lambda p:True
        self.preview = Preview(s)
        self.preview.groups()

    def at(self,x,y):
        return face_index(self.s,self.preview,self.view).pick(self.view,(x,y))

    def roundtrip(self):
        s = self.s
        raw = encode(s,(0,8,1.,35.,5.,.3))
        loaded = decode(raw,s.surface)[0]
        self.assertEqual(s.output(),loaded.output())
        self.assertEqual((s.selection_kind,s.faces),(loaded.selection_kind,loaded.faces))
        return loaded

    def test_remove_shared_hidden_neighbor_and_loose_line(self):
        s = self.s
        other = draw(s,[2,(4,0),(4,2),3])
        other.locked,other.visible = True,False
        draw(s,[(6,0),(6,2)])
        s.end_stroke()
        s.select_regions(['A1'])
        s.remove()
        self.assertEqual(set(s.points),other.nodes|{7,8})
        self.assertEqual(s.edges,other.guides|{(7,8)})
        self.assertFalse(s.selected or s.nodes or s.lines)

    def test_drop_multiple_removes_internal_guides(self):
        s = self.s
        draw(s,[2,(4,0),(4,2),3])
        s.select_regions(['A1','A2'])
        s.merge()
        s.select_faces(s.region_faces(['A1']))
        self.assertEqual({'A1'},s.full_faces())
        s.delete_faces()
        self.assertFalse(s.regions or s.edges or s.points or s.faces)

    def test_partial_live_selection_and_box(self):
        s = self.s
        self.view.stamp = lambda:1
        index = face_index(s,self.preview,self.view)
        refs = index.box(self.view,(-1,-1),(51,51))
        self.assertEqual(4,len(refs))
        ref = self.at(11,11)
        self.assertIn(ref,refs)
        s.select_faces(refs)
        s.select_faces({ref},True)
        self.assertEqual(3,len(s.faces))
        self.assertTrue(face_marks(s,s.faces,WHITE))
        self.roundtrip()
        self.view.visible = lambda p:False
        self.assertIsNone(self.at(11,11))
        self.assertFalse(index.box(self.view,(-1,-1),(51,51)))
        s.set_visible([self.r],False)
        self.assertFalse(s.faces)
        self.assertIsNone(self.at(11,11))

    def test_corner_deletion_compact_output_and_roundtrip(self):
        s = self.s
        self.view.stamp = lambda:1
        s.select_faces({self.at(11,11)})
        s.delete_faces()
        verts,faces = s.output()
        self.assertEqual((80,63),(len(verts),len(faces)))
        self.assertEqual(set(range(80)),{i for f in faces for i in f})
        self.assertIsNone(self.at(11,11))
        self.assertIsNotNone(self.at(35,11))
        self.assertEqual(142,len(self.r.grid.edges))
        s.relax((.25,.25,0.),10,.05,lambda p:True)
        self.roundtrip()
        s.move(3,(2.01,2.,0.))
        self.assertEqual(63,len(s.output()[1]))
        self.roundtrip()

    def test_inner_hole_shared_edges_and_undo(self):
        s = self.s
        s.select_faces({self.at(65,65)})
        h = History()
        before = Frame(s,())
        s.delete_faces()
        h.push(before,Frame(s,()))
        self.assertEqual(144,len(self.r.grid.edges))
        self.assertEqual((81,63),tuple(map(len,s.output())))
        self.assertIsNone(self.at(65,65))
        self.roundtrip()
        original = h.step(False)[0]
        self.assertEqual(64,len(original.output()[1]))
        self.assertEqual(before.sketch.faces,original.faces)
        self.assertEqual(h.step(True)[0].output(),s.output())

    def test_multi_drag_once_and_illegal_drag(self):
        s = self.s
        s.select_faces({self.at(35,35),self.at(65,35)})
        saved = clone(s)
        s.move_faces((.03,.04,2.))
        diffs = [(p,q) for p,q in zip(saved.output()[0],s.output()[0]) if p!=q]
        self.assertEqual(6,len(diffs))
        for p,q in diffs:
            self.assertAlmostEqual(.03,q[0]-p[0])
            self.assertAlmostEqual(.04,q[1]-p[1])
            self.assertEqual(0.,q[2])
        old = clone(s)
        self.assertRaises(Problem,s.move_faces,(4.,0.,0.))
        self.assertTrue(same(old,s))
        self.roundtrip()

    def test_shared_rim_motion_and_protection(self):
        s = self.s
        other = draw(s,[2,(4,0),(4,2),3])
        s.select_faces({self.at(190,40)})
        other.locked = True
        old = clone(s)
        self.assertRaises(Problem,s.move_faces,(.01,0.,0.))
        self.assertTrue(same(old,s))
        other.locked = False
        s.move_faces((.01,0.,0.))
        def shared(r):
            run = next(ids for ab,ids in zip(rim_edges(r.loops),r.grid.rims) if set(ab)=={2,3})
            return set(r.grid.vertices[i] for i in run)
        self.assertEqual(shared(self.r),shared(other))
        self.assertTrue(any(v[0]>2 for v in shared(other)))
        self.roundtrip()

    def test_locked_mixed_selection_atomic(self):
        s = self.s
        other = draw(s,[2,(4,0),(4,2),3])
        other.locked = True
        s.select_faces({self.at(10,10),self.at(220,10)})
        old = clone(s)
        self.assertRaises(Problem,s.delete_faces)
        self.assertTrue(same(old,s))

    def test_region_move_keeps_grid_and_holes(self):
        s = self.s
        s.select_faces({self.at(35,35)})
        s.delete_faces()
        s.select_regions(['A1'])
        prev = s.output()
        s.move_faces((.2,.2,0.))
        self.assertEqual(prev[1],s.output()[1])
        self.assertEqual((.2,.2,0.),s.points[1])
        self.roundtrip()
