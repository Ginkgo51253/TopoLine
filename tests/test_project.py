# -*- coding: utf-8 -*-
import json
import unittest
from test_geometry import Plane, Problem, square
from test_creases import Ridge
from test_history import Surface
from test_network import draw, rect
from topoline import paving
from topoline.history import Frame, History
from topoline.model import Sketch
from topoline.project import encode, decode, settings, RULE_AUTO, RULE_COUNT, RULE_SIZE


class Projects(unittest.TestCase):
    params = (0,8,.72,35.,12.,.5)

    def test_ring_mirror_is_an_optional_boolean(self):
        s = Sketch(Plane())
        legacy = self.params+(5.,.3,5.,.3,5.,.3,0,0,1.,True,True,True,
                              0.,30.,True,1,0,12,True,0,0.,0,1.,1,True,50,True,True,True)
        for values in (legacy,legacy+(False,),legacy+(True,),legacy+(True,3),legacy+(True,4),legacy+(True,3,False)):
            raw = encode(s,values)
            self.assertEqual(values,decode(raw,s.surface)[1])
            data = json.loads(raw)
            self.assertEqual(7,len(data['advanced']))
            self.assertEqual(10,len(data['editing']))
        for invalid in (-1,5,True,'x'):
            data['axis_snap'] = invalid
            self.assertRaises(Problem,decode,json.dumps(data).encode('ascii'),s.surface)
        data['axis_snap'] = 0
        data['weld_merge'] = 'yes'
        self.assertRaises(Problem,decode,json.dumps(data).encode('ascii'),s.surface)
        data['weld_merge'] = True
        data['ring_mirror'] = 1
        self.assertRaises(Problem,decode,json.dumps(data).encode('ascii'),s.surface)

    def test_legacy_rule_order_and_frozen_rules(self):
        s = Sketch(Plane(),(8,True,35,paving.AUTO))
        rect(s)
        raw = encode(s,(RULE_COUNT,8,.72,35.,5.,.3))
        data = json.loads(raw)
        # Simulate pre-auto v1 file: no rule_order, 0=count, 1=size, update_existing present, no region rules.
        del data['rule_order']
        data['params'][0] = 0
        data['update_existing'] = False
        del data['regions'][0]['rules']
        restored,vals = decode(json.dumps(data).encode('utf-8'),s.surface)
        self.assertEqual(RULE_COUNT,vals[0])
        self.assertEqual((paving.Rule(8,True,35.,paving.AUTO,0),),restored.regions['A1'].rules)
        data['params'][0] = 1
        restored2,vals2 = decode(json.dumps(data).encode('utf-8'),s.surface)
        self.assertEqual(RULE_SIZE,vals2[0])
        self.assertEqual((paving.Rule(.72,False,35.,paving.AUTO,0),),restored2.regions['A1'].rules)
        # Explicit None rule inside old file is also frozen.
        data['params'][0] = 0
        data['regions'][0]['rules'] = [None]
        restored3,_ = decode(json.dumps(data).encode('utf-8'),s.surface)
        self.assertEqual((paving.Rule(8,True,35.,paving.AUTO,0),),restored3.regions['A1'].rules)

    def test_merged_relaxed_hidden_draft_and_open_stroke(self):
        s = Sketch(Surface())
        rect(s)
        draw(s,[2,(4,0),(4,2),3])
        s.selected.add('A1')
        r = s.merge()
        s.relax(square[0],8,.25,lambda p:True)
        r.name = u'左盖 · Lid'
        r.locked,r.visible = True,False
        draw(s,[(6,0),(8,2),(6,2),(8,0)])
        draft = s.finish()
        s.append((9.,0.,0.))
        s.append((10.,1.,0.))
        s.lines.add(tuple(s.chain))
        s.nodes.add(s.chain[-1])
        payload = encode(s,self.params)
        restored,values = decode(payload,Surface())
        self.assertEqual(self.params,values)
        self.assertEqual(json.loads(payload),json.loads(encode(restored,values)))
        self.assertEqual('crossing',restored.regions[draft.key].issue)
        self.assertTrue(restored.regions['A1'].grid.seams)
        self.assertRaises(Problem,restored.output)
        restored.back()
        self.assertFalse(restored.lines or restored.nodes)
        self.assertEqual(1,len(restored.chain))
        restored.append((11.,1.,0.))
        self.assertGreater(restored.point_id,s.point_id)
        restored.end_stroke()
        restored.selected = {'A1'}
        self.assertRaises(Problem,restored.remove)
        restored.regions['A1'].visible = True
        self.assertEqual(128,len(restored.output()[1]))

    def test_pinned_and_history(self):
        s = Sketch(Ridge())
        for x,y,z in square:
            s.append(s.surface.point(x,y))
        r = s.finish()
        s.surface.valid = lambda:True
        h = History()
        after,params = decode(encode(s,self.params),s.surface)
        h.push(Frame(None,self.params),Frame(after,params))
        self.assertIsNone(h.step(False)[0])
        restored = h.step(True)[0]
        self.assertEqual(r.grid.pinned,restored.regions['A1'].grid.pinned)
        self.assertEqual(s.output(),restored.output())
        restored.rebuild()
        self.assertEqual(s.output(),restored.output())

    def test_reject_invalid_file(self):
        s = Sketch(Plane())
        rect(s)
        raw = encode(s,self.params)
        for bad in (b'not a sketch',b'[]',raw[:-13],b'\xff'):
            self.assertRaises(Problem,decode,bad,s.surface)
        for key,value in [('version',2),('nodes',[0]),('edges',[[1,2]]),('serial',0),
                          ('params',[0,8,1.,35.,12.,1.1]),('points',[[1,[0,0,float('nan')]]])]:
            data = json.loads(raw)
            data[key] = value
            self.assertRaises(Problem,decode,json.dumps(data).encode('ascii'),s.surface)
        for key,value in [('faces',[[0,1,2,-1]]),('rims',[]),('pinned',[1000]),('seams',[[[1,2],[0,1]]])]:
            data = json.loads(raw)
            data['regions'][0]['grid'][key] = value
            self.assertRaises(Problem,decode,json.dumps(data).encode('ascii'),s.surface)
        self.assertEqual(raw,encode(s,self.params))

    def test_model_units_and_source_geometry(self):
        params = (RULE_SIZE,7,.01,35.,5.,.3)
        t = Plane()
        t.unit_scale = 100.
        s = Sketch(t,settings(params,t))
        rect(s)
        raw = encode(s,params)
        self.assertEqual((1.,False,35.,paving.AUTO),decode(raw,t)[0].settings)
        self.assertRaises(Problem,decode,raw,Plane())
        t.center = (1.,0.,0.)
        self.assertRaises(Problem,decode,raw,t)
        t.center = Plane.center
        t.closest = lambda p:(p[0],p[1],.1)
        self.assertRaises(Problem,decode,raw,t)
