# -*- coding: utf-8 -*-
from __future__ import division
from math import cos, sin, pi, sqrt
import unittest

from test_advanced import Tube, Sketch, adv, chain
from topoline.geometry import Problem, add, sub, unit
from topoline.interaction import AxisDrag


class Sweep(Tube):
    """World-axis tube with a variable radius, oval aspect and translated center."""
    center = (10.,-4.,2.)
    size = 6.
    def __init__(self,axis=2,slope=0.,aspect=1.):
        self.axis,self.slope,self.aspect = axis,slope,aspect

    def rotate(self,x,y,z):
        v = (x,y,z)
        k = self.axis+1
        return v[-k:]+v[:-k]

    def local(self,p):
        v = sub(p,self.center)
        k = self.axis+1
        return v[k:]+v[:k]

    def point(self,a,z):
        r = 1.+self.slope*z
        return add(self.center,self.rotate(r*cos(a),self.aspect*r*sin(a),z))

    def normal(self,p):
        x,y,z = self.local(p)
        return unit(self.rotate(x,y/self.aspect**2,-self.slope*(1+self.slope*z)))

    def closest(self,p):
        x,y,z = self.local(p)
        r = (1+self.slope*z)/(sqrt(x*x+(y/self.aspect)**2) or 1.)
        return add(self.center,self.rotate(r*x,r*y,z))

    def triangles(self):
        return ([self.point(2*pi*i/48,z) for z in (-3.,0.,3.) for i in range(48)],
                Tube.triangles(self)[1])


def placed(tube,count=12,height=.25):
    s = Sketch(tube)
    ring = adv.section(s,tube.point(pi/24,height),count,tube.axis+2)
    return adv.place_loop(s,ring)


class AxisSnap(unittest.TestCase):
    def test_projected_drag_filters_off_axis_pixels_and_rejects_end_on(self):
        class View(object):
            def project(self,p):
                return 50+40*p[0],70-40*p[1]
        v = View()
        drag = AxisDrag(v,(0.,0.,0.),10.,1)
        self.assertEqual((0.,-2.,0.),drag.offset((1,1),(400,81)))
        self.assertEqual((0.,2.,0.),drag.offset((1,1),(-200,-79)))
        self.assertIsNone(drag.offset((0,0),(75,1)))
        self.assertRaises(Problem,AxisDrag,v,(0.,0.,0.),10.,2)

    def test_open_edges_snap_or_move_freely(self):
        s = chain()
        for axis,x in ((None,.35),(1,0.)):
            draft = adv.Extrusion(s,3,axis).build(s,(.35,-1.,.2))
            self.assertEqual((x,-1.,0.),draft.points[3])
            self.assertEqual(3,len(draft.output()[1]))
            self.assertIsNone(draft.ring_guide)

    def test_all_axes_both_directions_and_twenty_rows(self):
        for k in range(3):
            tube = Sweep(k)
            s = placed(tube)
            for direction in (-1.,1.):
                op = adv.Extrusion(s,20,k)
                res = op.build(s,tube.rotate(.4,-.6,2.*direction))
                g = res.regions['A1'].grid
                self.assertEqual((252,240,80),(len(g.vertices),len(g.faces),len(op.anchors)))
                self.assertEqual(k,res.ring_guide.axis)
                for p in g.vertices:
                    x,y,z = tube.local(p)
                    self.assertAlmostEqual(round((z-.25)*10),(z-.25)*10)
                    self.assertAlmostEqual(x*x+y*y,1.)
                for i,j in g.edges:
                    a,b = tube.local(g.vertices[i]),tube.local(g.vertices[j])
                    if abs(a[2]-b[2])>1.e-6:
                        self.assertAlmostEqual(a[0],b[0])
                        self.assertAlmostEqual(a[1],b[1])
            self.assertFalse(s.regions)

    def test_tapered_oval_keeps_every_row_in_plane_across_drags(self):
        tube = Sweep(2,.18,.65)
        s = placed(tube)
        for i in range(4):
            op = adv.Extrusion(s,3,2)
            s = op.build(s,(.12,.3,.6))
            self.assertEqual(12,len(op.anchors))
            for j,p in enumerate(op.anchors):
                x,y,z = tube.local(p)
                self.assertAlmostEqual(z,.25+i*.6+(1+j//4)*.2)
                self.assertAlmostEqual(x*y,0.)
                self.assertAlmostEqual(x*x+(y/.65)**2,(1.+.18*z)**2)
            self.assertEqual(s.nodes,set(s.ring_guide.ids))
        self.assertEqual(144,len(s.output()[1]))

    def test_reselection_recovers_orientation_and_single_plane(self):
        s = placed(Sweep(),10)
        previous = s.ring_guide
        self.assertEqual(1,len(previous.planes))
        s.ring_guide = None
        op = adv.Extrusion(s,2,2)
        self.assertEqual(previous,op.guide)
        result = op.build(s,(1.,-.4,.5))
        self.assertEqual(4,len(op.anchors))
        self.assertEqual(previous.planes,result.ring_guide.planes)
        self.assertIsNone(adv.Extrusion(s,1,0).guide)
        self.assertIsNone(adv.Extrusion(result,1).guide)

    def test_open_end_preserves_last_valid_preview_only_in_same_direction(self):
        s = placed(Sweep())
        op = adv.Extrusion(s,3,2)
        self.assertRaises(Problem,op.build,s,(0.,0.,4.))
        valid = op.build(s,(0.,0.,1.))
        self.assertIs(valid,op.build(s,(0.,0.,4.)))
        self.assertTrue(op.limited)
        self.assertRaises(Problem,op.build,s,(0.,0.,-4.))
        op.build(s,(0.,0.,.75))
        self.assertFalse(op.limited)
        self.assertFalse(s.regions)

    def test_disconnected_shell_cannot_replace_an_ending_tube(self):
        class Gap(Sweep):
            def triangles(self):
                points,faces = Sweep.triangles(self)
                return points+[add(p,(0.,0.,6.05)) for p in points],faces+[
                    tuple(i+len(points) for i in f) for f in faces]
        s = placed(Gap())
        op = adv.Extrusion(s,1,2)
        with self.assertRaises(Problem) as caught:
            op.build(s,(0.,0.,3.))
        self.assertEqual('ring_end',caught.exception.args[0])

    def test_loss_of_one_required_plane_stops_both_plane_guide(self):
        class Bend(Sweep):
            def point(self,a,z):
                return add(Sweep.point(self,a,z),(.25*max(z,0.),0.,0.))
        s = placed(Bend(),height=-.5)
        op = adv.Extrusion(s,2,2)
        self.assertEqual(2,len(op.guide.planes))
        with self.assertRaises(Problem) as caught:
            op.build(s,(0.,0.,1.5))
        self.assertEqual('ring_end',caught.exception.args[0])
