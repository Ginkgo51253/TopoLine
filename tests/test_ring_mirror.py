# -*- coding: utf-8 -*-
from __future__ import division
import math
import unittest
from test_advanced import Tube, Sketch, adv
from topoline.geometry import add, length, mix, sub
from topoline.sections import _mirror_samples


class Prism(Tube):
    """Triangulated sides with a chosen world axis and model center."""
    def __init__(self, outline, axis=2, center=(0.,0.,0.)):
        self.outline, self.axis, self.center = outline, axis, center

    def point(self, xy, z=.375):
        local = list(xy)+[z]
        k = self.axis+1
        return add(self.center,local[-k:]+local[:-k])

    def triangles(self):
        n = len(self.outline)
        points = [self.point(p,z) for z in (-2.,2.) for p in self.outline]
        faces = []
        for i in range(n):
            j = (i+1)%n
            faces.extend(((i,j,j+n),(i,j+n,i+n)))
        return points,faces


class RingMirror(unittest.TestCase):
    def assertClose(self,a,b):
        self.assertLess(length(sub(a,b)),1.e-7)

    def test_rotating_hit_does_not_rotate_smart_or_fixed_ring(self):
        s = Sketch(Tube())
        for method in (0,4):
            for i in (0,1,7,12,25,31,43):
                a = math.pi*i/24
                hit = math.cos(a),math.sin(a),.25
                anchors = []
                loop = adv.section(s,hit,12,method,anchors=anchors)
                self.assertEqual(4,len(anchors))
                self.assertEqual(12,len(loop))
                for j,p in enumerate(loop):
                    self.assertClose(p,(math.cos(j*math.pi/6),math.sin(j*math.pi/6),.25))
                self.assertClose(hit,adv.section(s,hit,12,method,mirror=False)[0])
        self.assertFalse(s.points)

    def test_cursor_in_middle_of_coplanar_mesh_edge(self):
        s = Sketch(Tube())
        for z in (0.,1.e-7):
            for i in (1,17,24,45):
                a = math.pi*i/48
                anchors = []
                loop = adv.section(s,(math.cos(a),math.sin(a),z),12,4,anchors=anchors)
                self.assertEqual(4,len(anchors))
                self.assertEqual(12,len(loop))
                self.assertTrue(all(abs(p[2]-z)<2.e-6 for p in loop))

    def test_all_world_axes_offset_uneven_triangulation(self):
        for k in range(3):
            tube = Prism([(-2.,-1.),(.37,-1.),(2.,-1.),(2.,1.),(-2.,1.)],
                         k,(1500.,-73.,100.))
            s = Sketch(tube)
            for count in (4,8,12,256):
                anchors = []
                loop = adv.section(s,tube.point((1.2,-1.)),count,k+2,anchors=anchors)
                self.assertEqual(4,len(anchors))
                self.assertEqual(count,len(set(loop)))
                for q,xy in zip(loop[::count//4],[(2,0),(0,1),(-2,0),(0,-1)]):
                    self.assertClose(q,tube.point(xy))

    def test_single_plane_and_two_anchor_fallback(self):
        # Left/right symmetry only. The top point lies on a mesh edge.
        tube = Prism([(-2.,-1.),(2.,-1.),(0.,1.)])
        for count in (6,12,18):
            anchors = []
            loop = adv.section(Sketch(tube),tube.point((.7,-1.)),count,4,anchors=anchors)
            self.assertEqual(2,len(anchors))
            self.assertClose(loop[0],tube.point((0,1)))
            self.assertClose(loop[count//2],tube.point((0,-1)))
            for i,(x,y,z) in enumerate(loop):
                self.assertClose(loop[-i],(-x,y,z))
        anchors = []
        ten = adv.section(Sketch(Tube()),(.8,.6,.25),10,4,anchors=anchors)
        self.assertEqual((10,2),(len(ten),len(anchors)))

    def test_small_asymmetry_keeps_real_surface_and_section(self):
        tube = Prism([(-2.,-1.),(2.,-1.),(.006,1.)])
        anchors = []
        loop = adv.section(Sketch(tube),tube.point((.7,-1.)),12,4,anchors=anchors)
        self.assertEqual(2,len(anchors))
        for x,y,z in loop:
            self.assertAlmostEqual(z,.375)
            if abs(y+1.)>1.e-8:
                end = 2. if x>.006 else -2.
                self.assertAlmostEqual(x,end+(.006-end)*(y+1.)/2)

    def test_asymmetry_offset_and_ambiguous_cuts_preserve_plain_sampling(self):
        for outline in (
                [(-2.,-1.),(2.,-1.),(.75,1.)],
                [(2.,2.),(3.,2.),(3.,3.),(2.,3.)],
                [(-2.,-1.),(2.,-1.),(2.,-.5),(-1.,-.5),(-1.,.25),(2.,.25),(2.,1.),(-2.,1.)]):
            tube = Prism(outline)
            s, hit = Sketch(tube),mix(tube.point(outline[0]),tube.point(outline[1]))
            anchors = []
            plain = adv.section(s,hit,12,4,mirror=False)
            self.assertEqual(len(plain),12)
            self.assertEqual(plain,adv.section(s,hit,12,4,anchors=anchors))
            self.assertFalse(anchors)

    def test_continuous_manual_and_odd_unchanged(self):
        s = Sketch(Tube())
        hit = (.8,.6,.25)
        for method,count in ((0,11),(4,3),(1,12),(5,12)):
            anchors = []
            plain = adv.section(s,hit,count,method,(0.,0.,1.),False)
            loop = adv.section(s,hit,count,method,(0.,0.,1.),True,anchors)
            self.assertEqual(count,len(loop))
            self.assertEqual(plain,loop)
            self.assertFalse(anchors)

    def test_smart_near_axis_preserves_tilt_but_oblique_is_skipped(self):
        for angle in (.5,12.):
            a = math.radians(angle)
            n = math.sin(a),0.,math.cos(a)
            pts = [(x*math.cos(a),y,-x*math.sin(a))
                   for x,y in [(-2.,-1.),(2.,-1.),(2.,1.),(-2.,1.)]]
            aligned = _mirror_samples(pts,12,n,(0.,0.,0.),1.e-7)
            if angle>2.:
                self.assertIsNone(aligned)
            else:
                self.assertTrue(aligned)
                for x,y,z in aligned[0]:
                    self.assertAlmostEqual(z,-x*math.tan(a))
