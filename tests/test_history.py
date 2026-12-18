# -*- coding: utf-8 -*-
import unittest
from test_geometry import Plane, square, Problem
from topoline.model import Sketch
from topoline.history import History, Frame


class Surface(Plane):
    alive = True

    def valid(self):
        return self.alive


class Steps(unittest.TestCase):
    def test_stroke(self):
        h = History()
        s = Sketch(Surface())
        start = Frame(s, (8,))
        for p in square:
            s.append(p)
        s.finish()
        old = Frame(s, (8,))
        h.push(start, old)
        for i in range(10):
            s.relax(square[0], 8, .1, lambda p: True)
        h.push(old, Frame(s, (9,)))
        original, args = h.step(False)
        self.assertEqual(0, original.regions['A1'].grid.version)
        self.assertEqual((8,), args)
        original.regions['A1'].name = 'different'
        self.assertEqual(10, h.step(True)[0].regions['A1'].grid.version)
        restored = h.step(False)[0]
        self.assertEqual('A1', restored.regions['A1'].name)
        restored.remove()
        h.push(old, Frame(restored, (8,)))
        self.assertFalse(h.future)

    def test_capacity_and_invalid_target(self):
        h = History()
        s = Sketch(Surface())
        for i in range(150):
            h.push(Frame(s, (i,)), Frame(s, (i+1,)))
        self.assertEqual(100, len(h.past))
        s.surface.alive = False
        self.assertRaises(Problem, h.step, False)
        self.assertEqual(100, len(h.past))
        self.assertEqual(0, len(h.future))

    def test_generation_error(self):
        h = History()
        class Command(object):
            def undo(self):
                raise Problem('changed')
        h.push(Frame(None, ()), Frame(None, ()), Command())
        self.assertRaises(Problem, h.step, False)
        self.assertEqual(1, len(h.past))
        self.assertFalse(h.future)
