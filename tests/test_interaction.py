# -*- coding: utf-8 -*-
import unittest
from test_geometry import Plane, square
from topoline.model import Sketch
from topoline.interaction import (Gesture, Preview, pick, region_at, trace,
                                  PINK, YELLOW, CLOSE, FOCUS)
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

    def currentIndex(self):
        return 0

    def paint(self):
        self.preview.groups()

    refresh = paint

    def added(self, region):
        self.region = region

    def click(self, xy, drag=None):
        self.g.press(self.view, xy, False, False, False, False)
        if drag:
            self.g.move(self.view, drag)
        self.g.release(self.view, drag or xy)

    def test_depth(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s, v = self.sketch, self.view
        self.assertEqual('A1', self.region.key)
        self.assertEqual(144, sum(len(path)-1 for path in trace(self.region.grid)))
        self.assertEqual((None,None), pick(s, self.preview, v, (200,0)))
        self.assertEqual((None,None), pick(s, self.preview, v, (200,80)))
        self.assertEqual('A1', region_at(s, v, (70,100), None, None))
        self.click((0,100))
        self.assertEqual(5, len(s.points))
        self.click((0,0), (-20,-10))
        self.assertEqual((-.2,-.1,0.), s.points[1])
        self.assertEqual([5],s.chain)
        self.assertFalse(s.fresh)

    def test_hover_edge_snap_and_chord(self):
        for p in square+[square[0]]:
            self.click(self.view.project(p))
        s = self.sketch
        v = self.view
        before = clone(s)
        def hint(xy, shift=False, alt=False):
            return self.preview.hover(v,xy,False,shift,alt,5)[0]
        self.assertEqual(FOCUS,hint((50,5))[0])
        self.assertEqual((.5,0.,0.),hint((50,5))[2][0])
        self.assertEqual(PINK,hint((6,0),alt=True)[0])
        self.assertEqual(33,len(hint((0,0),shift=True)[1][0]))
        self.assertTrue(same(s,before))
        self.click((50,5))
        self.assertEqual((.5,0.,0.),s.points[5])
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
