# -*- coding: utf-8 -*-
from __future__ import division
import json
import unittest
from test_geometry import Plane, square, Problem
from test_history import Surface
from test_network import rect, draw
from topoline.model import Sketch
from topoline.brushes import Stroke, VertexStroke, commit_push
from topoline.history import Frame, History
from topoline.geometry import length, sub
from topoline.project import encode, decode


def visible(p):
    return True


def dab(s, tool, center, reverse=False, percent=5., power=.3):
    stroke = Stroke(s,tool,center,percent,power,reverse,visible)
    stroke.move(center,visible)
    return stroke


class Brushes(unittest.TestCase):
    def setUp(self):
        self.s = Sketch(Surface())
        self.r = rect(self.s)

    def test_free_outer_rim_and_pinned_endpoints(self):
        r,s = self.r,self.s
        original = r.grid
        dab(s,'relax',(.15,0.,0.))
        self.assertGreater(r.grid.vertices[r.grid.rims[r.loop.index(1)][1]][1],0.)
        dab(s,'density',(.15,.1,0.))
        grab = dab(s,'grab',(.1,0.,0.))
        grab.move((.1,-.15,0.),visible)
        self.assertNotEqual(original.vertices,r.grid.vertices)
        self.assertIs(original.faces,r.grid.faces)
        for node,run in zip(r.loop,r.grid.rims):
            self.assertEqual(s.points[node],r.grid.vertices[run[0]])
        self.assertEqual(square,[s.points[i] for i in range(1,5)])

    def test_density_reverse_and_grab_follows_stroke(self):
        r,s = self.r,self.s
        g = r.grid
        i = g.vertices.index((1.,1.,0.))
        for reverse in (False,True):
            r.grid = g
            dab(s,'density',(.9,1.,0.),reverse)
            self.assertEqual(reverse,r.grid.vertices[i][0]>1.)
        r.grid = g
        grab = dab(s,'grab',(1.,1.,0.),percent=2,power=.1)
        grab.move((1.3,1.,0.),visible)
        grab.move((1.6,1.,0.),visible)
        for x in (1.,1.25,1.5):
            index = g.vertices.index((x,1.,0.))
            self.assertGreater(r.grid.vertices[index][0],x)
        self.assertEqual(g.vertices[0],r.grid.vertices[0])
        current = r.grid
        grab.hold(visible)
        self.assertIs(r.grid,current)

    def test_fast_sweep_covers_intermediate_vertices_and_skips_background(self):
        r,s = self.r,self.s
        g = r.grid
        run = g.rims[r.loop.index(1)]
        for tool in ('relax','density','grab'):
            r.grid = g
            stroke = dab(s,tool,(.1,.05,0.),percent=1.8,power=.2)
            stroke.move((1.9,.05,0.),visible)
            stroke.finish(visible)
            self.assertTrue(all(r.grid.vertices[i] != g.vertices[i] for i in run[1:-1]))
            self.assertEqual([g.vertices[i] for i in run[::8]],[r.grid.vertices[i] for i in run[::8]])
            r.grid = g
            stroke = dab(s,tool,(.1,.05,0.),percent=1.8,power=.2)
            stroke.move(None,visible)
            stroke.move((1.9,.05,0.),visible)
            self.assertEqual(g.vertices[run[4]],r.grid.vertices[run[4]])

    def test_push_sweep_matches_slow_samples(self):
        def line(count):
            s = Sketch(Surface())
            for i in range(1,8):
                s.new_point((i*.25,.1,0.))
            stroke = dab(s,'push',(0.,0.,0.),percent=2)
            for i in range(1,count+1):
                stroke.move((2.*i/count,0.,0.),visible)
            stroke.finish(visible)
            return s.points
        fast,slow = line(1),line(100)
        for i in fast:
            self.assertGreater(fast[i][1],.1)
            self.assertAlmostEqual(length(sub(fast[i],slow[i])),0.)

    def test_hold_repeats_and_dense_grid_stays_valid(self):
        s = Sketch(Surface(),(24,True,35.))
        r = rect(s)
        for tool in ('density','relax'):
            stroke = dab(s,tool,(1.04,.04,0.),percent=2,power=.25)
            old = r.grid
            stroke.hold(visible)
            self.assertNotEqual(old.vertices,r.grid.vertices)
            r.grid.validate()
        i = s.new_point((1.,1.,0.))
        stroke = dab(s,'push',(.9,1.,0.))
        old = s.points[i]
        stroke.hold(visible)
        self.assertGreater(s.points[i][0],old[0])

    def test_fold_at_end_does_not_discard_prior_dabs(self):
        s,r = self.s,self.r
        old = r.grid
        stroke = dab(s,'relax',(1.,0.,0.))
        self.assertIsNot(r.grid,old)
        valid = r.grid
        def reject(*args):
            raise Problem('fold')
        valid.displaced = reject
        stroke.move((1.5,0.,0.),visible)
        self.assertIs(valid,r.grid)

    def test_locks_visibility_and_shared_boundaries(self):
        r,s = self.r,self.s
        other = draw(s,[2,(4,0),(4,2),3])
        for setting in ('locked','hidden'):
            other.locked = setting == 'locked'
            other.visible = setting != 'hidden'
            old = other.grid
            g = r.grid
            dab(s,'density',(1.9,1.,0.))
            run = g.rims[r.loop.index(2)]
            self.assertEqual([g.vertices[i] for i in run],[r.grid.vertices[i] for i in run])
            dab(s,'push',(1.9,0.,0.)).finish()
            self.assertEqual(square[1],s.points[2])
            self.assertIs(other.grid,old)
        old = r.grid
        for tool in ('relax','push','density'):
            Stroke(s,tool,(.1,0.,0.),10,.6,False,visible).move((.1,0.,0.),lambda p:False)
        self.assertIs(old,r.grid)
        self.assertEqual(square[0],s.points[1])

    def test_push_preserves_manual_edits_and_matching_shared_runs(self):
        r,s = self.r,self.s
        other = draw(s,[2,(4,0),(4,2),3])
        unrelated = rect(s,6)
        old = unrelated.grid
        grab = dab(s,'grab',(0.,1.,0.))
        grab.move((-.2,1.,0.),visible)
        g = r.grid
        index = g.rims[r.loop.index(4)][4]
        manual = g.vertices[index]
        self.assertLess(manual[0],0.)
        stroke = dab(s,'push',(1.9,0.,0.))
        self.assertIs(g,r.grid)
        self.assertGreater(s.points[2][0],2.)
        self.assertFalse(stroke.finish())
        self.assertIs(r.grid.faces,g.faces)
        self.assertEqual(manual,r.grid.vertices[index])
        run = g.rims[r.loop.index(2)]
        self.assertEqual(s.points[2],r.grid.vertices[run[0]])
        self.assertEqual([r.grid.vertices[i] for i in run],
                         [other.grid.vertices[i] for i in other.grid.rims[other.loop.index(3)][::-1]])
        self.assertIs(old,unrelated.grid)
        x = s.points[2][0]
        dab(s,'push',(1.9,0.,0.),True).finish()
        self.assertLess(s.points[2][0],x)

    def test_push_invalid_and_fallback(self):
        r,s = self.r,self.s
        original = s.points.copy()
        s.points[1] = (3.,1.,0.)
        self.assertRaises(Problem,commit_push,s,original)
        s.points = original.copy()
        dab(s,'relax',(1.,0.,0.))
        def fold(*args):
            raise Problem('fold')
        r.grid.displaced = fold
        self.assertEqual([r.key],dab(s,'push',(.1,.1,0.)).finish())
        self.assertEqual(0,r.grid.version)
        r.grid.validate()

    def test_parameter_roundtrip_and_bounds(self):
        params = (0,8,1.,35.,5.,.3,11.,.45,10.,.2,15.,.6,1,0,.2,False,True,False)
        dab(self.s,'density',(1.1,1.,0.))
        raw = encode(self.s,params)
        new,values = decode(raw,self.s.surface)
        self.assertEqual(params,values)
        self.assertEqual(self.s.output(),new.output())
        for i,value in ((0,0),(3,2),(6,2),(8,0),(10,1)):
            data = json.loads(raw)
            data['brushes'][i] = value
            self.assertRaises(Problem,decode,json.dumps(data).encode('ascii'),self.s.surface)


class VertexDrawing(unittest.TestCase):
    def line(self, end, step=1., scale=1.):
        s = Sketch(Surface())
        s.surface.unit_scale = scale
        stroke = VertexStroke(s,(None,None,square[0]),step,True)
        stroke.move((.7,0.,0.))
        stroke.finish((None,None,(end,0.,0.)))
        self.assertFalse(s.chain or s.fresh)
        self.assertEqual(len(s.points)-1,len(s.edges))
        return [round(s.points[i][0],9) for i in sorted(s.points)]

    def test_tail_and_fast_stroke(self):
        for end,expected in ((3.1,[0.,1.,2.,3.1]), (3.,[0.,1.,2.,3.]),
                             (3.3,[0.,1.,2.,3.,3.3]), (.8,[0.,.8])):
            self.assertEqual(expected,self.line(end))
        self.assertEqual([0.,2.,4.,6.1],self.line(6.1,.02,100.))

    def test_click_and_turn(self):
        s = Sketch(Plane())
        p = (None,None,square[0])
        VertexStroke(s,p,1.,True).finish(p)
        self.assertEqual(1,len(s.points))
        stroke = VertexStroke(s,(1,None,square[0]),1.,True)
        stroke.move((.5,0.,0.))
        stroke.finish((None,None,(.5,1.5,0.)))
        self.assertAlmostEqual(0.,length(sub((.5,.5,0.),s.points[2])))
        self.assertEqual({(1,2),(2,3)},s.edges)

    def test_close_and_undo(self):
        for fill in (True,False):
            s = Sketch(Surface())
            history = History()
            start = Frame(s,())
            stroke = VertexStroke(s,(None,None,square[0]),2.,fill)
            for p in square[1:]:
                stroke.move(p)
            stroke.finish((1,None,square[0]))
            self.assertEqual(4,len(s.edges))
            self.assertEqual(4,len(s.points))
            self.assertEqual(fill,bool(s.regions))
            self.assertFalse(s.chain)
            history.push(start,Frame(s,()))
            self.assertFalse(history.step(False)[0].points)
            self.assertEqual(s.edges,history.step(True)[0].edges)

    def test_snap_both_edges(self):
        s = Sketch(Plane())
        rect(s)
        stroke = VertexStroke(s,(None,(1,2),(1.,0.,0.)),.5,True)
        stroke.finish((None,(3,4),(1.,2.,0.)))
        self.assertEqual(2,len(s.regions))
        self.assertFalse(s.chain)
        self.assertEqual(9,len(s.points))
        self.assertTrue(all(length(sub(s.points[i],s.points[j]))>.49 for i,j in s.edges))

