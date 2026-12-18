# -*- coding: utf-8 -*-
import unittest
from test_geometry import Plane, square
from topoline.model import Sketch
from topoline.interaction import Gesture, Preview, pick, region_at, trace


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
        self.assertFalse(s.chain)
