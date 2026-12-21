# -*- coding: utf-8 -*-
from __future__ import division
from math import pi, sin, cos, sqrt
import unittest
from test_history import Surface
from test_network import rect
from topoline import advanced as adv
from topoline.geometry import Problem, unit, length, sub
from topoline.model import Sketch
from topoline.project import encode,decode
from topoline.history import clone, same


class Tube(Surface):
    def normal(self,p):
        return unit((p[0],p[1],0.))

    def closest(self,p):
        x,y,_ = self.normal(p)
        return x,y,p[2]

    def triangles(self):
        n = 48
        points = [(cos(i*2*pi/n),sin(i*2*pi/n),z)
                  for z in (-3.,0.,3.) for i in range(n)]
        triangles = []
        for base in (0,n):
            for i in range(n):
                a,b = base+i,base+(i+1)%n
                triangles.extend(((a,b,b+n),(a,b+n,a+n)))
        return points,triangles


def chain(n=2):
    s = Sketch(Surface())
    for i in range(n):
        s.append((float(i),0.,0.))
    s.end_stroke()
    s.nodes = {1,n}
    return s


def extend(s,delta,angle=0):
    op = adv.Extension(s,angle,.3,True)
    return op.build(s,*op.preview(s,delta))


class Extensions(unittest.TestCase):
    def test_groups_reverse_and_continue(self):
        s = chain(3)
        draft = extend(s,(4.,0.,0.))
        self.assertEqual(({5,7},{(5,6),(6,7)}),draft.selection())
        self.assertEqual((8.,0.,0.),extend(draft,(2.,0.,0.)).points[9])
        back = extend(s,(-2.,0.,0.))
        self.assertEqual(({-1.,-2.}),{back.points[i][0] for i in (4,5)})
        self.assertEqual(3,len(s.points))

    def test_angle_zero_limit_and_follow(self):
        d = (.6,.8,0.)
        self.assertEqual((2.,0.,0.),extend(chain(),d).points[3])
        q = extend(chain(),d,30).points[3]
        self.assertAlmostEqual(1+sqrt(3)/2,q[0])
        self.assertAlmostEqual(.5,q[1])
        self.assertAlmostEqual(.8,extend(chain(),d,180).points[3][1])

    def test_snap_without_region(self):
        s = chain()
        s.new_point((3.,.1,0.))
        op = adv.Extension(s,0,.3,True)
        pts,target = op.preview(s,(5.,0.,0.))
        self.assertEqual(3,target)
        self.assertFalse(op.owners.get(target))
        result = op.build(s,pts,target)
        self.assertEqual(({3,4},{(3,4)}),result.selection())
        self.assertEqual(4,len(result.points))

    def test_turn_along_sampled_mouse_path(self):
        s = chain()
        op = adv.Extension(s,45,.3,True)
        op.preview(s,(1.,0.,0.))
        pts,target = op.preview(s,(1.,2.,0.))
        self.assertEqual(3,len(pts))
        self.assertAlmostEqual(sqrt(.5),pts[1][1])
        self.assertAlmostEqual(1+sqrt(.5),pts[2][1])
        self.assertAlmostEqual(1.,length(sub(pts[2],pts[1])))
        self.assertEqual((pts,target),op.preview(s,(1.,2.,0.)))

    def test_cross_curved_boundary_and_reject_disjoint_layer(self):
        surf = Tube()
        a,b = [(cos(t),sin(t),0.) for t in (-.02,.02)]
        c,d = (1.,0.,-.02),(1.,0.,.02)
        self.assertIsNotNone(adv.crossing_point(surf,a,b,c,d,1.e-5))
        class Layers(Surface):
            def closest(self,p):
                return (p[0],p[1],.001 if p[2]>.0005 else 0.)
        self.assertIsNone(adv.crossing_point(Layers(),(0.,0.,0.),(1.,0.,0.),
                                             (.5,-1.,.001),(.5,1.,.001),1.e-5))

    def test_stop_at_first_region_even_if_step_skips_over_it(self):
        s = chain()
        s.points[1],s.points[2] = (-5.,1.,0.),(-1.,1.,0.)
        r = rect(s)
        before = clone(s)
        s.nodes = {1,2}
        before.nodes = {1,2}
        op = adv.Extension(s,0,.05,True)
        pts,target = op.preview(s,(8.,0.,0.))
        self.assertEqual((3,6),target)
        self.assertEqual([r],op.owners[target])
        self.assertTrue(same(before,s))
        draft = op.build(s,pts,target)
        self.assertIn(7,draft.regions['A1'].nodes)
        self.assertIn((2,7),draft.edges)
        self.assertNotIn(target,draft.edges)
        self.assertTrue(same(before,s))
        r.locked = True
        self.assertRaises(Problem,op.preview,s,(8.,0.,0.))

    def test_near_corner_reuses_point(self):
        s = chain()
        r = rect(s,2.)
        s.nodes = {1,2}
        op = adv.Extension(s,0,.3,True)
        pts,target = op.preview(s,(3.,0.,0.))
        self.assertEqual(3,target)
        self.assertIn(r,op.owners[target])
        result = op.build(s,pts,target)
        self.assertEqual((6,{2,3}),(len(result.points),result.nodes))
        self.assertIs(r.grid,result.regions['A1'].grid)

    def test_reject_ambiguous_path(self):
        s = Sketch(Surface())
        rect(s)
        s.nodes = {1,3}
        self.assertRaises(Problem,adv.reference,s)
        s.nodes.add(2)
        self.assertEqual([1,2,3],adv.reference(s))

    def test_extend_crosses_cube_convex_and_oblique_creases(self):
        class Cube(Surface):
            size = 4.
            def _face(self,p):
                x,y,z = p
                faces = [
                    ((max(-1.,min(1.,x)),max(-1.,min(1.,y)),1.),(0.,0.,1.)),
                    ((max(-1.,min(1.,x)),max(-1.,min(1.,y)),-1.),(0.,0.,-1.)),
                    ((1.,max(-1.,min(1.,y)),max(-1.,min(1.,z))),(1.,0.,0.)),
                    ((-1.,max(-1.,min(1.,y)),max(-1.,min(1.,z))),(-1.,0.,0.)),
                    ((max(-1.,min(1.,x)),1.,max(-1.,min(1.,z))),(0.,1.,0.)),
                    ((max(-1.,min(1.,x)),-1.,max(-1.,min(1.,z))),(0.,-1.,0.)),
                ]
                return min(faces,key=lambda fn:length(sub(fn[0],p)))
            def closest(self,p):
                return self._face(p)[0]
            def normal(self,p):
                return self._face(p)[1]
        cube = Cube()
        # Straight across top -> right -> bottom faces (two 90-degree creases).
        q,d = adv.advance(cube,(.5,0.,1.),(1.,0.,0.),1.)
        self.assertAlmostEqual(1.,q[0],places=4)
        self.assertAlmostEqual(.5,q[2],places=4)
        self.assertAlmostEqual(-1.,d[2],places=4)
        q2,d2 = adv.advance(cube,q,d,2.5)
        self.assertAlmostEqual(-1.,q2[2],places=4)
        self.assertAlmostEqual(0.,q2[0],places=4)
        self.assertAlmostEqual(-1.,d2[0],places=4)
        # Oblique 45-degree crossing across the cube edge preserves geodesic direction.
        inv = sqrt(.5)
        qo,do = adv.advance(cube,(.6,0.,1.),(inv,inv,0.),sqrt(2.))
        self.assertAlmostEqual(1.,qo[0],places=3)
        self.assertAlmostEqual(1.,qo[1],places=3)
        self.assertAlmostEqual(.4,qo[2],places=3)
        self.assertAlmostEqual(inv,do[1],places=3)
        self.assertAlmostEqual(-inv,do[2],places=3)
        # Extension.preview wraps onto the right face even when angle limit is 0.
        s = Sketch(cube)
        s.append((0.,0.,1.))
        s.append((.5,0.,1.))
        s.end_stroke()
        s.nodes = {1,2}
        draft = extend(s,(2.,0.,0.),0)
        self.assertEqual(6,len(draft.points))
        self.assertAlmostEqual(1.,draft.points[6][0],places=3)
        self.assertAlmostEqual(-.5,draft.points[6][2],places=3)
        # Reference edge spanning a crease starts from the draped end tangent.
        s2 = Sketch(cube)
        s2.append((.5,0.,1.))
        s2.append((1.,0.,.5))
        s2.end_stroke()
        s2.nodes = {1,2}
        draft2 = extend(s2,(1.,0.,-1.),0)
        self.assertEqual(3,len(draft2.points))
        self.assertAlmostEqual(1.,draft2.points[3][0],places=3)
        self.assertAlmostEqual(-.5,draft2.points[3][2],places=3)

    def test_extend_crosses_concave_and_acute_creases_and_blocks_thin_shell(self):
        # Concave 90-degree L-corner: floor z=0 (x<=1) + wall x=1 (z>=0).
        class Corner(Surface):
            size = 4.
            def _face(self,p):
                x,y,z = p
                floor = ((max(-2.,min(1.,x)),y,0.),(0.,0.,1.))
                wall = ((1.,y,max(0.,min(2.,z))),(-1.,0.,0.))
                return min((floor,wall),key=lambda fn:length(sub(fn[0],p)))
            def closest(self,p):
                return self._face(p)[0]
            def normal(self,p):
                return self._face(p)[1]
        q,d = adv.advance(Corner(),(.6,0.,0.),(1.,0.,0.),1.)
        self.assertAlmostEqual(1.,q[0],places=4)
        self.assertAlmostEqual(.6,q[2],places=4)
        self.assertAlmostEqual(1.,d[2],places=4)
        # Acute 120-degree convex ridge.
        n2 = (sin(2*pi/3),0.,cos(2*pi/3))
        t2 = (cos(2*pi/3),0.,-sin(2*pi/3))
        class Ridge(Surface):
            size = 4.
            def _face(self,p):
                top = ((max(-2.,min(0.,p[0])),p[1],0.),(0.,0.,1.))
                s = max(0.,min(2.,p[0]*t2[0]+p[2]*t2[2]))
                under = ((s*t2[0],p[1],s*t2[2]),n2)
                return min((top,under),key=lambda fn:length(sub(fn[0],p)))
            def closest(self,p):
                return self._face(p)[0]
            def normal(self,p):
                return self._face(p)[1]
        qr,dr = adv.advance(Ridge(),(-.4,0.,0.),(1.,0.,0.),1.)
        self.assertAlmostEqual(.6*t2[0],qr[0],places=3)
        self.assertAlmostEqual(.6*t2[2],qr[2],places=3)
        self.assertAlmostEqual(t2[0],dr[0],places=3)
        self.assertAlmostEqual(t2[2],dr[2],places=3)
        # Thin double-wall shell (opposite normals): must NOT flip to the back face.
        class ThinShell(Surface):
            size = 4.
            def _face(self,p):
                top = ((max(-1.,min(0.,p[0])),p[1],.01),(0.,0.,1.))
                bot = ((max(-1.,min(0.,p[0])),p[1],-.01),(0.,0.,-1.))
                return min((top,bot),key=lambda fn:length(sub(fn[0],p)))
            def closest(self,p):
                return self._face(p)[0]
            def normal(self,p):
                return self._face(p)[1]
        self.assertRaises(Problem,adv.advance,ThinShell(),(-.2,0.,.01),(1.,0.,0.),1.)
        # Open cliff edge: must stop safely instead of jumping across empty space.
        class HalfPlane(Surface):
            size = 4.
            def closest(self,p):
                return (max(-2.,min(0.,p[0])),p[1],0.)
            def normal(self,p):
                return (0.,0.,1.)
        self.assertRaises(Problem,adv.advance,HalfPlane(),(-.2,0.,0.),(1.,0.,0.),1.)


class Extrusions(unittest.TestCase):
    def test_rows_are_one_region_and_only_outer_rim_selected(self):
        s = chain(3)
        s.nodes.add(2)
        result = adv.Extrusion(s,3).build(s,(0.,3.,0.))
        self.assertEqual(1,len(result.regions))
        vertices,faces = result.output()
        self.assertEqual((12,6),(len(vertices),len(faces)))
        self.assertEqual(({4,5,6},{(4,5),(5,6)}),result.selection())
        draft = adv.Extrusion(result,1).build(result,(0.,1.,0.))
        self.assertEqual(8,len(draft.output()[1]))
        draft.selected = set(draft.regions)
        draft.merge()
        self.assertEqual((15,8),tuple(map(len,draft.output())))

    def test_keep_shared_counts_and_reject_overlap(self):
        s = Sketch(Surface())
        rect(s)
        s.nodes = {1,2}
        op = adv.Extrusion(s,2)
        self.assertRaises(Problem,op.build,s,(0.,1.,0.))
        result = op.build(s,(0.,-1.,0.))
        self.assertEqual(16,len(result.regions['A2'].grid.faces))
        result.nodes,result.lines = {1,2},set()
        self.assertRaises(Problem,adv.front,result)
        result.nodes = set(result.points)
        self.assertRaises(Problem,adv.front,result)
        s.regions['A1'].locked = True
        self.assertRaises(Problem,adv.front,s)

    def test_branch_disconnected_and_collinear(self):
        s = chain(3)
        self.assertRaises(Problem,adv.front,s)
        s.nodes.add(2)
        self.assertRaises(Problem,adv.Extrusion(s,1).build,s,(1.,0.,0.))
        s.nodes.add(s.new_point((1.,1.,0.)))
        s.edges.add((2,4))
        self.assertRaises(Problem,adv.front,s)

    def test_ring_methods_and_handoff(self):
        s = Sketch(Tube())
        p = (1.,0.,.25)
        self.assertFalse(adv.section(s,p,12,2))
        self.assertFalse(adv.section(s,p,12,5))
        for method in (0,1,4,5):
            loop = adv.section(s,p,12,method,(0.,0.,2.))
            self.assertEqual(12,len(loop))
            self.assertTrue(all(abs(q[2]-.25)<1.e-5 for q in loop))
        a = adv.place_loop(s,loop)
        self.assertEqual((12,12,0),(len(a.nodes),len(a.lines),len(a.regions)))
        second = adv.section(a,(0.,1.,.5),12,1)
        self.assertAlmostEqual(1.,second[0][0])
        b = adv.Extrusion(a,3).build(a,(0.,0.,1.))
        self.assertEqual((48,36),tuple(map(len,b.output())))
        self.assertEqual(2,len(b.regions['A1'].loops))
        self.assertEqual(12,len(b.nodes))
        params = (0,8,1.,35.,5.,.3,5.,.3,5.,.3,5.,.3,0,0,1.,True,True,True,
                  0.,30.,True,3,5,12,True)
        restored,values = decode(encode(b,params),s.surface)
        self.assertEqual(params,values)
        self.assertEqual(b.selection(),restored.selection())
        c = adv.Extrusion(restored,2).build(restored,(0.,0.,.5))
        self.assertEqual(60,len(c.output()[1]))

    def test_manual_tilted_plane(self):
        s = Sketch(Tube())
        loop = adv.section(s,(1.,0.,.1),16,5,(.5,0.,1.))
        self.assertEqual(16,len(loop))
        for x,y,z in loop:
            self.assertAlmostEqual(.6,z+.5*x,5)
        self.assertEqual(16,len(adv.section(s,(1.,0.,0.),16,4)))
        self.assertRaises(Problem,adv.place_loop,adv.place_loop(s,loop),loop)

    def test_extrude_snaps_reuse_targets_and_keep_rows(self):
        s = chain(2)
        t1 = s.new_point((0.,1.05,0.))
        t2 = s.new_point((1.,0.95,0.))
        op = adv.Extrusion(s,3)
        draft = op.build(s,(0.,1.,0.),snaps={1:t1,2:t2})
        self.assertEqual(len(s.points),len(draft.points))
        self.assertEqual({t1,t2},draft.nodes)
        self.assertEqual((t1,t2),tuple(sorted(draft.lines.pop())))
        self.assertEqual(3,len(draft.output()[1]))
        grid = draft.regions['A1'].grid
        self.assertEqual(s.points[t1],grid.vertices[grid.rims[2][1]])
        self.assertEqual(s.points[t2],grid.vertices[grid.rims[2][0]])
        # Reject self-snap or duplicate target mappings.
        self.assertRaises(Problem,op.build,s,(0.,1.,0.),{1:t1,2:t1})
        self.assertRaises(Problem,op.build,s,(0.,1.,0.),{1:2})

    def test_weld_many_atomic_merge(self):
        s = chain(2)
        a = s.new_point((0.,1.,0.))
        b = s.new_point((1.,1.,0.))
        s.edges.add((a,b))
        s.weld_many([(a,1),(b,2)])
        self.assertEqual({1,2},set(s.points))
        self.assertEqual({(1,2)},s.edges)
        # Duplicate targets or overlapping sources/targets fail atomically.
        c = s.new_point((0.,2.,0.))
        d = s.new_point((1.,2.,0.))
        snapshot = dict(s.points)
        self.assertRaises(Problem,s.weld_many,[(c,1),(d,1)])
        self.assertRaises(Problem,s.weld_many,[(c,d),(d,1)])
        self.assertEqual(snapshot,s.points)
