# -*- coding: utf-8 -*-
"""Versioned, data-only TopoLine documents. Decode into a detached sketch."""
from __future__ import division
import json
from .geometry import Grid, Problem, edge, length, rim_edges, sub
from .model import Region, Sketch
from .paving import Rule, AUTO, FIXED_RIM

LIMIT = 128*1024*1024
EDIT_PARAMS = slice(25,35)
RULE_AUTO, RULE_COUNT, RULE_SIZE = range(3)
RULE_ORDER = 2
try:
    integer_types, text_type = (int, long), basestring
except NameError:
    integer_types, text_type = (int,), str


def settings(params, surface):
    rule,count,spacing,angle = params[:4]
    if rule == RULE_AUTO:
        return count,True,angle,FIXED_RIM
    if rule == RULE_COUNT:
        return count,True,angle,AUTO
    return spacing*getattr(surface,'unit_scale',1.),False,angle,AUTO


def pack_grid(g):
    if g is not None:
        return dict(vertices=g.vertices,faces=g.faces,pinned=sorted(g.pinned),
                    rims=g.rims,seams=sorted(g.seams.items()),version=g.version,adaptive=g.adaptive,cut=g.cut)


def encode(s, params):
    surface = s.surface
    source = dict(name=surface.name,center=surface.center,size=surface.size,
                  unit=getattr(surface,'unit_scale',1.))
    regions = [dict(key=r.key,name=r.name,visible=r.visible,locked=r.locked,
                    parts=r.parts,issue=r.issue,grid=pack_grid(r.grid))
               for r in s.regions.values()]
    for record,r in zip(regions,s.regions.values()):
        if any(r.rules):
            record['rules'] = r.rules
    data = dict(format='TopoLine',version=1,rule_order=RULE_ORDER,source=source,params=params[:6],
                point_id=s.point_id,serial=s.serial,points=sorted(s.points.items()),
                edges=sorted(s.edges),chain=s.chain,fresh=sorted(s.fresh),
                nodes=[] if s.continuation else sorted(s.nodes),
                lines=[] if s.continuation else sorted(s.lines),selected=sorted(s.selected),
                regions=regions,selection_kind=s.selection_kind,faces=sorted(s.faces))
    if len(params) > 6:
        data['brushes'] = params[6:18]
    if len(params) > 18:
        data['advanced'] = params[18:25]
    if len(params) > EDIT_PARAMS.start:
        data['editing'] = params[EDIT_PARAMS]
    if len(params) > EDIT_PARAMS.stop:
        data['ring_mirror'] = params[EDIT_PARAMS.stop]
    if len(params) > EDIT_PARAMS.stop+1:
        data['axis_snap'] = params[EDIT_PARAMS.stop+1]
    if len(params) > EDIT_PARAMS.stop+2:
        data['weld_merge'] = params[EDIT_PARAMS.stop+2]
    if s.welded:
        data['welded'] = sorted(s.welded.intersection(s.points))
    if s.welded_edges:
        data['welded_edges'] = sorted(s.welded_edges.intersection(s.edges))
    raw = json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
    if len(raw) > LIMIT:
        raise Problem('file_size')
    return raw


def check(ok):
    if not ok:
        raise Problem('file_invalid')


def integer(x, minimum=0):
    check(type(x) in integer_types and minimum <= x <= 2147483647)
    return x


def number(x):
    check(type(x) in integer_types+(float,) and abs(x) < 1.e30)
    return x


def point(p):
    check(isinstance(p,list) and len(p) == 3)
    return tuple(number(x) for x in p)


def ids(items, valid, minimum=0):
    check(isinstance(items,list) and len(items) >= minimum)
    check(all(integer(i) in valid for i in items) and len(set(items)) == len(items))
    return items


def line(items, points):
    a,b = ids(items,points,2)
    check(a < b)
    return a,b


def unpack_grid(data, r):
    vertices = [point(p) for p in data['vertices']]
    valid = set(range(len(vertices)))
    faces = data['faces']
    check(faces and all(len(ids(f,valid,4)) == 4 for f in faces))
    g = Grid(vertices,[tuple(f) for f in faces])
    g.cut = data.get('cut',False)
    check(type(g.cut) is bool and (g.cut or len(g.neighbors) == len(vertices)))
    g.validate()
    g.version = integer(data['version'])
    g.adaptive = data.get('adaptive',False)
    check(type(g.adaptive) is bool)
    g.pinned = set(ids(data['pinned'],valid))
    anchors = {}

    def run(a,b,values):
        path = tuple(ids(values,valid,2))
        check(g.cut or all(edge(i,j) in g.edges for i,j in zip(path,path[1:])))
        check(anchors.setdefault(a,path[0]) == path[0] and anchors.setdefault(b,path[-1]) == path[-1])
        return path

    outer = list(rim_edges(r.loops))
    check(len(outer) == len(data['rims']))
    g.rims = [run(a,b,path) for (a,b),path in zip(outer,data['rims'])]
    for segment,path in data['seams']:
        a,b = line(segment,r.nodes)
        check((a,b) not in g.seams)
        g.seams[a,b] = run(a,b,path)
    check(set(g.seams) == r.guides-set(edge(a,b) for a,b in outer))
    referenced = set(g.neighbors)
    referenced.update(i for run in g.rims+list(g.seams.values()) for i in run)
    check(referenced==valid)
    return g


def unpack_rule(values,surface):
    if values is None:
        return None
    check(isinstance(values,list) and len(values)==5)
    amount,fixed,angle,mode,rows = values
    check(type(fixed) is bool and 0<=number(angle)<=180 and integer(mode)<=2 and integer(rows)<=128)
    if fixed:
        check(integer(amount,1)<=128)
    else:
        scale = getattr(surface,'unit_scale',1.)
        check(.0001*scale<=number(amount)<=1.e8*scale)
    return Rule(*values)


def restore(data, surface):
    check(data['format'] == 'TopoLine')
    if integer(data['version']) != 1:
        raise Problem('file_version')
    src = data['source']
    tol = surface.size*1.e-5
    if (abs(number(src['size'])-surface.size) > tol or
            length(sub(point(src['center']),surface.center)) > tol or
            number(src['unit']) != getattr(surface,'unit_scale',1.)):
        raise Problem('file_model')
    params = tuple(data['params'])
    rule,count,spacing,angle,radius,power = params
    order = data.get('rule_order',1)
    check(integer(order,1) in (1,RULE_ORDER))
    if order == RULE_ORDER:
        check(integer(rule) <= 2)
    else:
        check(integer(rule) <= 1)
        params = (rule+1,)+params[1:]
    check(integer(count,1) <= 128 and .0001 <= number(spacing) <= 1.e8
          and 0 <= number(angle) <= 180 and .1 <= number(radius) <= 100 and 0 <= number(power) <= 1)
    if 'brushes' in data:
        extra = data['brushes']
        check(isinstance(extra,list) and len(extra) == 12)
        for i in (0,2,4):
            check(.1 <= number(extra[i]) <= 100 and 0 <= number(extra[i+1]) <= 1)
        check(integer(extra[6]) <= 1 and integer(extra[7]) <= 1 and .0001 <= number(extra[8]) <= 1.e8)
        check(all(type(flag) is bool for flag in extra[9:]))
        params += tuple(extra)
    if 'advanced' in data:
        extra = data['advanced']
        check(len(params) == 18 and isinstance(extra,list) and len(extra) == 7)
        turn,radius,fill,rows,method,count,auto = extra
        check(0 <= number(turn) <= 180 and 0 <= number(radius) <= 50 and type(fill) is bool
              and integer(rows,1) <= 128 and integer(method) <= 5 and integer(count,3) <= 256
              and type(auto) is bool)
        params += tuple(extra)
    if 'editing' in data:
        extra = data['editing']
        check(len(params)==25 and isinstance(extra,list) and len(extra)==10)
        mode,limit,rule,spacing,rows,merge,strength,border,creases,seams = extra
        check(integer(mode)<=2 and 0<=number(limit)<=1.e8 and integer(rule)<=2
              and .0001<=number(spacing)<=1.e8 and integer(rows,1)<=128
              and integer(strength)<=100 and all(type(x) is bool for x in (merge,border,creases,seams)))
        params += tuple(extra)
    if 'ring_mirror' in data:
        check(len(params) == EDIT_PARAMS.stop and type(data['ring_mirror']) is bool)
        params += (data['ring_mirror'],)
    if 'axis_snap' in data:
        check(len(params) == EDIT_PARAMS.stop+1 and integer(data['axis_snap']) <= 4)
        params += (data['axis_snap'],)
    if 'weld_merge' in data:
        check(len(params) == EDIT_PARAMS.stop+2 and type(data['weld_merge']) is bool)
        params += (data['weld_merge'],)
    if 'update_existing' in data:
        check(type(data['update_existing']) is bool)
    base_settings = settings(params,surface)
    fallback = Rule(base_settings[0],base_settings[1],base_settings[2],base_settings[3],0)
    s = Sketch(surface,base_settings)
    s.point_id, s.serial = integer(data['point_id']), integer(data['serial'])
    for i,p in data['points']:
        check(integer(i,1) <= s.point_id and i not in s.points)
        s.points[i] = point(p)
    s.welded = frozenset(ids(data.get('welded',[]),s.points))
    s.edges = set(line(e,s.points) for e in data['edges'])
    s.welded_edges = frozenset(e for e in (line(e,s.points) for e in data.get('welded_edges',[])) if e in s.edges)
    s.chain = ids(data['chain'],s.points)
    s.fresh = set(ids(data['fresh'],set(s.chain)))
    check(not any(s.fresh.intersection(e) for e in s.edges))
    for record in data['regions']:
        key = record['key']
        check(isinstance(key,text_type) and key.startswith('A') and key not in s.regions
              and 0 < int(key[1:]) <= s.serial and key == 'A%d' % int(key[1:]))
        parts = [ids(loop,s.points,3) for loop in record['parts']]
        r = Region(key,parts[0],None)
        r.replace(parts,None,record['issue'])
        if 'rules' in record:
            rules = record['rules']
            check(isinstance(rules,list) and len(rules)==len(parts))
            r.rules = tuple(unpack_rule(v,surface) or fallback for v in rules)
        else:
            r.rules = (fallback,)*len(parts)
        check(r.guides <= s.edges)
        r.name = record['name']
        r.visible,r.locked = record['visible'],record['locked']
        check(isinstance(r.name,text_type) and type(r.visible) is bool and type(r.locked) is bool)
        if record['grid'] is None:
            check(r.issue in ('outline','fold','project','dense','crossing','inset','seam'))
        else:
            check(r.issue is None)
            r.grid = unpack_grid(record['grid'],r)
        s.regions[key] = r
    s.selected = set(data['selected'])
    check(s.selected <= set(s.regions))
    s.nodes = set(ids(data['nodes'],s.points))
    s.lines = set(line(e,s.points) for e in data['lines'])
    check(s.lines <= s.all_edges())
    s.selection_kind = data.get('selection_kind','guide')
    check(s.selection_kind in ('guide','face','region'))
    for k,i in data.get('faces',[]):
        check(k in s.regions and s.regions[k].grid and s.regions[k].visible and
              integer(i)<len(s.regions[k].grid.faces))
        s.faces.add((k,i))
    check(bool(s.faces)==(s.selection_kind=='face'))
    # Names can change across sessions. Verify geometry in world space.
    for p in s.points.values():
        if length(sub(p,surface.closest(p))) > tol:
            raise Problem('file_model')
    return s,params


def decode(raw, surface):
    if len(raw) > LIMIT:
        raise Problem('file_size')
    try:
        return restore(json.loads(raw.decode('utf-8-sig')),surface)
    except Problem as exc:
        if exc.args[0] in ('file_model','file_version','file_invalid'):
            raise
        raise Problem('file_invalid')
    except (TypeError,ValueError,IndexError,KeyError,AttributeError,OverflowError,RuntimeError):
        raise Problem('file_invalid')
