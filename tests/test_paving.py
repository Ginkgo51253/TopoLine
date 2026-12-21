# -*- coding: utf-8 -*-
from __future__ import division
import json
import unittest
from test_history import Surface
from test_network import draw,rect
from test_joins import plates
from test_transition import Transitions as _Checks
from topoline import paving,joins
from topoline.geometry import Problem,edge
from topoline.history import clone,same,Frame,History
from topoline.model import Sketch
from topoline.project import encode,decode

check_grid = getattr(_Checks.check_grid,'im_func',_Checks.check_grid)
del _Checks
params = (0,8,1.,35.,5.,.3)


def count(n,mode=paving.AUTO,rows=0):
    return paving.Rule(n,True,35,mode,rows)


def run(r,e):
    return next(line if a<b else line[::-1] for (a,b),line in paving.paths(r) if edge(a,b)==e)


def group(k):
    s = Sketch(Surface())
    a = rect(s)
    draw(s,[2,(4,0),(4,2),3])
    if k>1:
        draw(s,[4,(-2,2),(-2,0),1])
    if k>2:
        draw(s,[3,(2,4),(0,4),4])
        draw(s,[1,(0,-2),(2,-2),2])
    s.selected = {a.key}
    return s


class LocalRules(unittest.TestCase):
    def test_preserve_external_samples_and_rebuild(self):
        for k in (1,2,4):
            for n in (8,11,12,16,24):
                s = group(k)
                a = s.regions['A1']
                old = clone(s)
                s.set_rules(count(n))
                check_grid(self,a.grid)
                self.assertEqual(a.grid.adaptive,n!=8)
                if n==12:
                    self.assertEqual({1:118,2:116,4:128}[k],len(a.grid.faces))
                faces = a.grid.faces
                s.rebuild()
                self.assertEqual(faces,a.grid.faces)
                for key,r in s.regions.items():
                    if r is not a:
                        self.assertIs(old.regions[key].grid,r.grid)
                        for e in r.guides & a.guides:
                            self.assertEqual(run(a,e),run(r,e))
                s.selected = set(s.regions)
                check_grid(self,s.merge().grid)

    def test_global_change_only_updates_followers(self):
        s = group(1)
        a,b = s.regions.values()
        s.set_rules(count(12))
        old_a, old_b = a.grid, b.grid
        s.rebuild((6,True,35))
        self.assertIs(a.grid,old_a)
        self.assertIs(b.grid,old_b)
        self.assertEqual(run(a,(2,3)),run(b,(2,3)))
        s.set_rules(count(6))
        self.assertEqual((count(6),),a.rules)
        self.assertTrue(6 in [len(p)-1 for p in a.grid.rims])

    def test_freeze_and_restore(self):
        s = group(1)
        s.set_rules(count(12))
        old = s.output()
        s.rebuild((5,True,35))
        self.assertEqual(old,s.output())
        self.assertEqual((count(8,paving.FIXED_RIM),),s.regions['A2'].rules)
        self.assertEqual((count(12),),s.regions['A1'].rules)
        self.assertEqual(25,len(rect(s,8.).grid.faces))

    def test_auto_rule_matches_opposite_without_poles(self):
        s = Sketch(Surface())
        a = rect(s)
        self.assertEqual((count(8,paving.FIXED_RIM),),a.rules)
        s.settings = (12,True,35,paving.FIXED_RIM)
        b = draw(s,[2,(4,0),(4,2),3])
        self.assertFalse(b.grid.adaptive)
        self.assertEqual([8,8,12,12],sorted(len(p)-1 for p in b.grid.rims))
        self.assertEqual((count(12,paving.FIXED_RIM),),b.rules)
        # Adjacent shared edges: bottom=8, left=6 -> opposite edges match them.
        c_sketch = Sketch(Surface(),(6,True,35,paving.FIXED_RIM))
        c1 = rect(c_sketch)
        c_sketch.settings = (8,True,35,paving.FIXED_RIM)
        draw(c_sketch,[2,(4,0),(4,2),3])
        c_sketch.settings = (12,True,35,paving.FIXED_RIM)
        c3 = draw(c_sketch,[4,(0,4),(2,4),3])
        self.assertFalse(c3.grid.adaptive)
        self.assertEqual([6,6,12,12],sorted(len(p)-1 for p in c3.grid.rims))
        c4 = draw(c_sketch,[3,(4,2)])  # not closed
        self.assertIsNone(c4)
        s.selected = {b.key}
        s.set_rules(count(16,paving.FIXED_RIM))
        self.assertEqual([8,8,16,16],sorted(len(p)-1 for p in b.grid.rims))
        self.assertEqual(64,len(a.grid.faces))

    def test_protected_neighbor(self):
        s = group(1)
        b = s.regions['A2']
        s.relax((3.75,0.,0.),1,.3,lambda p:True)
        self.assertGreater(b.grid.version,0)
        b.locked,b.visible = True,False
        old = b.grid
        s.set_rules(count(12))
        s.rebuild()
        self.assertIs(b.grid,old)
        s.selected.add('A2')
        before = clone(s)
        self.assertRaises(Problem,s.set_rules,count(9))
        self.assertTrue(same(s,before))

    def test_coordinate_and_merged_roundtrip(self):
        s = group(1)
        s.set_rules(count(12))
        s.selected.add('A2')
        s.set_rules(coordinate=True)
        a,b = s.regions.values()
        self.assertEqual(11,len(run(a,(2,3))))
        self.assertEqual(run(a,(2,3)),run(b,(2,3)))
        merged = s.merge()
        self.assertEqual((count(12),count(8,paving.FIXED_RIM)),merged.rules)
        loaded = decode(encode(s,params),s.surface)[0]
        loaded.rebuild()
        r = loaded.regions['A1']
        self.assertEqual(merged.grid.faces,r.grid.faces)
        self.assertEqual(merged.rules,r.rules)
        self.assertEqual(merged.rules,loaded.mirror(1)[0].rules)

    def test_existing_bridge_and_guide_transition_survive_rebuild(self):
        for merge in (False,True):
            s = joins.bridge(plates(6,8),{2,3},{5,8},merge=merge,adaptive=True).draft
            s.selected = set(s.regions)
            r = s.regions['A1' if merge else 'A3']
            old = r.grid
            s.rebuild()
            new = r.grid
            self.assertTrue(new.adaptive)
            self.assertEqual(old.faces,new.faces)
            self.assertEqual(old.rims,new.rims)
        s = Sketch(Surface())
        rect(s)
        s.settings = (12,True,35)
        for item in [2,(4.,0.,0.),(4.,2.,0.),3]:
            if isinstance(item,int):
                s.append(node=item,transitions=[])
            else:
                s.append(item)
        grid = s.regions['A2'].grid
        self.assertTrue(grid.adaptive)
        s.rebuild()
        self.assertEqual(grid.faces,s.regions['A2'].grid.faces)

    def test_fixed_rim_strict_and_rows(self):
        s = group(1)
        a = s.regions['A1']
        s.set_rules(count(12,paving.FIXED_RIM))
        self.assertEqual(96,len(a.grid.faces))
        old = clone(s)
        for rule in (count(12,paving.STRICT),count(12,rows=2)):
            self.assertRaises(Problem,s.set_rules,rule)
            self.assertTrue(same(old,s))
        s.set_rules(count(12,rows=5))
        self.assertEqual([5,5,8,12],sorted(len(p)-1 for p in a.grid.rims))

    def test_size_and_history(self):
        s = group(1)
        history = History()
        before = Frame(s,params)
        rule = paving.Rule(1./6,False,35,0,0)
        s.set_rules(rule)
        self.assertEqual(118,len(s.regions['A1'].grid.faces))
        history.push(before,Frame(s,params))
        self.assertEqual((count(8,paving.FIXED_RIM),),history.step(False)[0].regions['A1'].rules)
        self.assertEqual((rule,),history.step(True)[0].regions['A1'].rules)

    def test_child_inheritance_and_move(self):
        s = Sketch(Surface())
        a = rect(s)
        s.set_rules(count(6))
        s.move(1,(-.1,0.,0.))
        self.assertEqual(36,len(a.grid.faces))
        s.split((1,2),(1.,0.,0.))
        s.split((3,4),(1.,2.,0.))
        draw(s,[5,6])
        self.assertEqual(2,len(s.regions))
        for r in s.regions.values():
            self.assertEqual((count(6),),r.rules)

    def test_legacy_and_invalid_data(self):
        s = group(1)
        data = json.loads(encode(s,params))
        self.assertEqual([[8,True,35,paving.FIXED_RIM,0]],data['regions'][0]['rules'])
        for invalid in ([],[count(0)],[count(129)],[count(8,99)],[count(8,rows=129)],
                        [[1.,1,30,0,0]],[[float('nan'),False,35,0,0]]):
            data['regions'][0]['rules'] = invalid
            self.assertRaises(Problem,decode,json.dumps(data).encode('utf8'),s.surface)

    def test_cylinder_core_remains_on_surface(self):
        from math import cos,sin
        from test_advanced import Tube
        s = group(4)
        s.surface = Tube()
        def position(p):
            return cos(.19*p[0]),sin(.19*p[0]),.2*p[1]
        s.points = {k:position(p) for k,p in s.points.items()}
        for r in s.regions.values():
            r.grid.vertices = [position(p) for p in r.grid.vertices]
        s.set_rules(count(12))
        a = s.regions['A1']
        check_grid(self,a.grid)
        self.assertEqual(128,len(a.grid.faces))
        self.assertLess(max(abs(x*x+y*y-1) for x,y,z in a.grid.vertices),1.e-7)
        s.selected = set(s.regions)
        self.assertEqual(384,len(s.merge().grid.faces))

    def test_repair_unequal_samples_and_positions(self):
        from topoline.geometry import build
        for n in (8,12):
            s = group(1)
            a,b = s.regions.values()
            a.locked = True
            old = a.grid
            b.grid = build([s.points[i] for i in b.loop],s.surface,(n,True,35))
            if n==8:
                i = b.grid.vertices.index((2.,1.,0.))
                b.grid = b.grid.displaced({i:(2.,1.04,0.)})
            self.assertNotEqual(run(a,(2,3)),run(b,(2,3)))
            s.selected = {b.key}
            s.set_rules(count(n))
            self.assertIs(a.grid,old)
            self.assertEqual(run(a,(2,3)),run(b,(2,3)))

    def test_inset_inherits_and_protects_unselected_parent(self):
        s = Sketch(Surface())
        a = rect(s)
        ids = [s.new_point((x,y,0.)) for x,y in ((.5,.5),(1.5,.5),(1.5,1.5),(.5,1.5))]
        b = s._add(ids,None,'inset')
        s.selected = {b.key}
        old = clone(s)
        self.assertRaises(Problem,s.set_rules,count(6))
        self.assertTrue(same(old,s))
        s.selected.add(a.key)
        s.set_rules(count(6))
        self.assertEqual((count(6),)*4,a.rules)
        self.assertEqual(144,len(a.grid.faces))
        self.assertEqual((count(6),),b.rules)
        self.assertEqual((count(6),)*5,s.merge().rules)

    def test_whole_selection_rolls_back_on_last_patch_failure(self):
        s = group(1)
        other = rect(s,7)
        s.selected.add('A1')
        s.regions['A1'] = s.regions.pop('A1')
        old = clone(s)
        self.assertRaises(Problem,s.set_rules,count(12,paving.STRICT))
        self.assertTrue(same(old,s))
        self.assertIs(other.grid,old.regions[other.key].grid)
        self.assertRaises(Problem,s.set_rules,None,True)
        self.assertTrue(same(old,s))
