# -*- coding: utf-8 -*-
"""Surface operations. Previews never write to the active sketch."""
from __future__ import division
from collections import Counter, defaultdict, deque, namedtuple
from math import cos, radians, sin

from .geometry import (Grid, Problem, add, cross, dot, edge, length, mean, mix, mul,
                       normal, pairs, path_length, quad_quality, rim_edges, samples, stitch, sub, unit)
from .history import clone
from .model import boundary, perimeters
from .paving import FIXED_RIM, Rule
from .network import bounds, crossings, guide, overlaps
from .sections import AlignedRing, SurfaceLoopFinder

RingGuide = namedtuple('RingGuide','axis planes ids')

EDIT_TOOLS = ('join_weld','bridge','auto_relax')
TOOLS = ('extend', 'extrude', 'section')+EDIT_TOOLS
METHODS = ('smart', 'parallel', 'axis_x', 'axis_y', 'axis_z', 'manual')


def links(path):
    return set(edge(i,j) for i,j in zip(path, path[1:]))


def adjacency(lines):
    graph = defaultdict(set)
    for a,b in lines:
        graph[a].add(b)
        graph[b].add(a)
    return graph


def selected(s):
    return s.nodes | set(i for e in s.lines for i in e)


def order(ids, lines):
    """Return one simple chain, repeating the first node for a cycle."""
    graph = adjacency(e for e in lines if set(e) <= ids)
    ends = sorted(i for i in graph if len(graph[i]) == 1)
    if (not ids or set(graph) != ids or len(ends) not in (0,2) or
            any(len(nb) > 2 for nb in graph.values())):
        raise Problem('one_rim')
    route = [ends[0] if ends else min(ids)]
    seen = set()
    while route[-1] not in seen:
        i = route[-1]
        seen.add(i)
        choices = graph[i]-set(route[-2:-1])
        if not choices:
            break
        route.append(min(choices))
    if seen != ids:
        raise Problem('one_rim')
    return route


def reference(s):
    """Two distant endpoints select their unique shortest guide path."""
    ids = selected(s)
    lines = s.visible()[1]
    if len(ids) == 2:
        a,b = sorted(ids)
        graph = adjacency(lines)
        todo, depth, parent = deque([a]), {a:0}, {}
        while todo:
            i = todo.popleft()
            if i == b:
                route = [b]
                while route[-1] != a:
                    j = parent[route[-1]]
                    if j is None:
                        raise Problem('reference')
                    route.append(j)
                return route[::-1]
            for j in graph[i]:
                if j not in depth:
                    todo.append(j)
                    parent[j],depth[j] = i,depth[i]+1
                elif depth[j] == depth[i]+1:
                    parent[j] = None
    else:
        try:
            route = order(ids,lines)
            if route[0] != route[-1]:
                return route
        except Problem:
            pass
    raise Problem('reference')


def free_edges(s):
    used = Counter(e for r in s.regions.values() for part in r.parts for e in boundary(part))
    return {e for e in s.visible()[1] if used[e] < 2}


def front(s,ids=None):
    if ids is None:
        ids = selected(s)
    lines = free_edges(s)
    # A box covering both long sides of a one-quad strip also includes
    # its short ends, which otherwise looks like an unoccupied closed ring.
    if (any(set(e) <= ids for e in s.visible()[1]-lines) or
            any(set(part) <= ids for r in s.regions.values() for part in r.parts)):
        raise Problem('one_rim')
    path = order(ids,lines)
    s.check(ids,links(path))
    return path


def validate(draft, fresh):
    if crossings(draft.paths(draft.visible()[1]), draft.surface.size, fresh):
        raise Problem('crossing')


def prior_loop(s):
    try:
        ids = order(selected(s),s.visible()[1])
    except Problem:
        return []
    return [s.points[i] for i in ids[:-1]] if ids[0] == ids[-1] else []


def section_finder(surface):
    if not hasattr(surface,'section_finder'):
        points, triangles = surface.triangles()
        surface.section_finder = SurfaceLoopFinder(points,triangles,surface.center)
    return surface.section_finder


def section(s, p, count, method, axis=None, mirror=True, anchors=None):
    if p is None:
        return []
    previous = prior_loop(s) if method == 1 else []
    loop = section_finder(s.surface).find_loop(p,count,previous,method,axis,mirror,anchors)
    if not loop:
        return []
    if previous and len(previous) == count:
        if dot(normal(previous),normal(loop)) < 0:
            loop.reverse()
        k = min(range(count),key=lambda k:sum(length(sub(a,loop[(i+k)%count]))
                                              for i,a in enumerate(previous)))
        loop = loop[k:]+loop[:k]
    return loop


def place_loop(s, loop):
    if len(loop) < 3:
        raise Problem('no_section')
    draft = clone(s)
    draft.end_stroke()
    draft.clear_selection()
    ids = [draft.new_point(p) for p in loop]
    draft.ring_guide = (RingGuide(loop.axis,loop.planes,tuple(ids))
                        if isinstance(loop,AlignedRing) else None)
    draft.nodes, draft.lines = set(ids), boundary(ids)
    draft.edges.update(draft.lines)
    validate(draft,draft.lines)
    return draft


def add_loop(s, loop):
    if len(loop) < 3:
        raise Problem('no_section')
    draft = clone(s)
    draft.end_stroke()
    ids = [draft.new_point(p) for p in loop]
    fresh = boundary(ids)
    draft.edges.update(fresh)
    validate(draft, fresh)
    return draft, ids


class RingSession(object):
    """Multi-ring staging area. Leaves the active sketch untouched until commit."""

    def __init__(self, base):
        self.base = base
        self.steps = []
        self._allow_row_edit = False

    @property
    def active_draft(self):
        return self.steps[-1]['draft'] if self.steps else self.base

    @property
    def active_ids(self):
        return self.steps[-1]['ids'] if self.steps else ()

    @property
    def active_ring_guide(self):
        return self.active_draft.ring_guide if self.steps else None

    @property
    def ring_count(self):
        return len(self.steps)

    @property
    def band_keys(self):
        return [step['key'] for step in self.steps if step.get('key')]

    @property
    def band_count(self):
        return len(self.band_keys)

    @property
    def face_count(self):
        if not self.steps:
            return 0
        draft = self.active_draft
        return sum(len(draft.regions[k].grid.faces) for k in self.band_keys
                   if k in draft.regions and draft.regions[k].grid)

    @property
    def last_band_editable(self):
        return bool(self._allow_row_edit and self.steps and
                    self.steps[-1]['kind'] in ('extrude', 'connect'))

    def place_first(self, loop):
        draft = place_loop(self.base, loop)
        ids = (tuple(draft.ring_guide.ids) if draft.ring_guide
               else tuple(sorted(draft.nodes)))
        # Keep the loop vertices ordered for predictable display and checks.
        if not draft.ring_guide:
            ids = tuple(order(draft.nodes, draft.lines)[:-1])
        draft.continuation = 'extrude'
        self.steps.append({
            'kind': 'first',
            'draft': draft,
            'ids': ids,
            'key': None,
            'anchors': list(loop.anchors()) if isinstance(loop, AlignedRing) else [],
        })
        self._allow_row_edit = False
        return draft

    def push_extrude(self, draft, op, offset, rows):
        key = 'A%d' % draft.serial
        ids = (tuple(draft.ring_guide.ids) if draft.ring_guide
               else tuple(op.last_copied[i] for i in op.path[:-1]))
        draft.continuation = 'extrude'
        self.steps.append({
            'kind': 'extrude',
            'draft': draft,
            'ids': ids,
            'key': key,
            'source': self.active_draft,
            'axis': op.axis,
            'offset': offset,
            'rows': int(rows),
            'anchors': list(op.anchors),
        })
        self._allow_row_edit = True
        return draft

    def connect_preview(self, loop, rows, connector):
        if not self.steps:
            raise Problem('no_section')
        if not 1 <= rows <= 128:
            raise Problem('dense')
        prev = self.active_draft
        prev_ids = set(self.active_ids)
        staged, new_ids = add_loop(prev, loop)
        result = connector(staged, prev_ids, set(new_ids), 2, 1., int(rows),
                           False, 0, False, None, True)
        draft = result.draft
        key = 'A%d' % draft.serial
        ordered = tuple(new_ids)
        draft.ring_guide = (RingGuide(loop.axis, loop.planes, ordered)
                            if isinstance(loop, AlignedRing) else None)
        draft.nodes = set(new_ids)
        draft.lines = boundary(new_ids)
        draft.continuation = 'extrude'
        return draft, result, ordered, key

    def push_connect(self, draft, result, ids, key, loop, rows):
        self.steps.append({
            'kind': 'connect',
            'draft': draft,
            'ids': tuple(ids),
            'key': key,
            'source': self.active_draft,
            'loop': loop,
            'rows': int(rows),
            'anchors': list(loop.anchors()) if isinstance(loop, AlignedRing) else [],
            'transitions': list(result.transitions),
        })
        self._allow_row_edit = True
        return draft

    def update_last_rows(self, rows, connector):
        if not self.last_band_editable:
            return False
        step = self.steps[-1]
        rows = int(rows)
        if not 1 <= rows <= 128:
            return False
        if step['kind'] == 'extrude':
            op = Extrusion(step['source'], rows, step['axis'])
            draft = op.build(step['source'], step['offset'])
            key = 'A%d' % draft.serial
            ids = (tuple(draft.ring_guide.ids) if draft.ring_guide
                   else tuple(op.last_copied[i] for i in op.path[:-1]))
            draft.continuation = 'extrude'
            step.update(draft=draft, ids=ids, key=key, rows=rows, anchors=list(op.anchors))
            return True
        prev_step = self.steps[-2]
        staged, new_ids = add_loop(prev_step['draft'], step['loop'])
        result = connector(staged, set(prev_step['ids']), set(new_ids), 2, 1., rows,
                           False, 0, False, None, True)
        draft = result.draft
        key = 'A%d' % draft.serial
        ordered = tuple(new_ids)
        loop = step['loop']
        draft.ring_guide = (RingGuide(loop.axis, loop.planes, ordered)
                            if isinstance(loop, AlignedRing) else None)
        draft.nodes = set(new_ids)
        draft.lines = boundary(new_ids)
        draft.continuation = 'extrude'
        step.update(draft=draft, ids=ordered, key=key, rows=rows,
                    transitions=list(result.transitions))
        return True

    def pop(self):
        if not self.steps:
            return None
        self._allow_row_edit = False
        return self.steps.pop()

    def commit(self):
        if not self.steps:
            return None
        draft = clone(self.active_draft)
        keys = self.band_keys
        if not keys:
            return draft
        if len(keys) >= 2:
            draft.selection_kind = 'region'
            draft.selected = set(keys)
            keep = draft.merge()
            key = keep.key
        else:
            key = keys[0]
        draft.nodes.clear()
        draft.lines.clear()
        draft.faces.clear()
        draft.continuation = None
        draft.ring_guide = None
        draft.selection_kind = 'region'
        draft.selected = {key}
        return draft


def source_runs(s, path):
    """Reuse actual rim samples, including any hand edits. Reject inward drags."""
    need = links(path)
    runs, inside = {}, {}
    for r in s.regions.values():
        if not need.intersection(r.guides):
            continue
        if not r.grid:
            raise Problem('one_rim')
        g = r.grid
        sides = {}
        for (a,b),run in zip(rim_edges(r.loops),g.rims):
            if edge(a,b) in need:
                points = [g.vertices[i] for i in run]
                runs[a,b],runs[b,a] = points,points[::-1]
                sides[edge(*run[:2])] = edge(a,b)
        for face in g.faces:
            for i,j in pairs(face):
                key = sides.get(edge(i,j))
                if key:
                    inside[key] = mean([g.vertices[v] for v in face])
    return [(runs.get((a,b),[s.points[a],s.points[b]]),inside.get(edge(a,b)))
            for a,b in zip(path,path[1:])]


def strip(surface, run, offset, rows, inside, rings=None, column=0):
    n = len(run)
    vertices = list(run)
    faces = []
    winding = None
    for j in range(1, rows+1):
        delta = mul(offset,j/rows)
        for i,p in enumerate(run):
            q = (rings[j-1][(column+i)%len(rings[j-1])] if rings
                 else surface.closest(add(p,delta)))
            if dot(surface.normal(q),surface.normal(vertices[-n])) < -.01:
                raise Problem('fold')
            k = len(vertices)
            vertices.append(q)
            if not i:
                continue
            face = (k-n-1,k-n,k,k-1)
            coords = [vertices[v] for v in face]
            side = dot(normal(coords),surface.normal(mean(coords)))
            if quad_quality(coords) < 1.e-6 or not side:
                raise Problem('fold')
            if winding is None:
                winding = side
                if inside is not None:
                    inward = cross(sub(run[-1],run[0]),sub(inside,run[0]))
                    if dot(inward,normal(coords)) >= 0:
                        raise Problem('outward')
            if winding*side <= 0:
                raise Problem('fold')
            faces.append(face if side > 0 else face[::-1])
    grid = Grid(vertices,faces)
    grid.rims = [tuple(range(n)), tuple(range(n-1,len(vertices),n)),
                 tuple(range(len(vertices)-1,n*rows-1,-1)), tuple(range(n*rows,-1,-n))]
    grid.validate()
    return grid,winding


def match_ring(s,path,axis):
    """Recognize a manually reselected ring only if its existing columns fit."""
    ids = path[:-1]
    if len(ids)%2 or not hasattr(s.surface,'triangles'):
        return None
    pts = [s.points[i] for i in ids]
    if max(p[axis] for p in pts)-min(p[axis] for p in pts) > s.surface.size*1.e-5:
        return None
    loop = section(s,pts[0],len(ids),axis+2)
    if not isinstance(loop,AlignedRing):
        return None
    if normal(pts)[axis] < 0:
        ids = ids[::-1]
    first = min(range(len(ids)),key=lambda j:length(sub(s.points[ids[j]],loop[0])))
    ids = ids[first:]+ids[:first]
    tol = .1*path_length(loop+loop[:1])/len(ids)
    if all(length(sub(s.points[i],p)) <= tol for i,p in zip(ids,loop)):
        return RingGuide(axis,loop.planes,tuple(ids))


class Extrusion(object):
    def __init__(self,s,rows,axis=None,path=None):
        self.path = list(path) if path is not None else front(s)
        self.rows = rows
        self.axis, self.guide = axis,None
        self.anchors, self.limited = [],False
        self.last_valid = None
        self.runs = source_runs(s,self.path)
        if not 1 <= rows <= 128 or sum(len(run)-1 for run,_ in self.runs)*rows > 32768:
            raise Problem('dense')
        if (axis is not None and self.path[0]==self.path[-1] and
                all(len(run)==2 for run,_ in self.runs)):
            guide = s.ring_guide
            if not guide or guide.axis!=axis or links(self.path)!=boundary(list(guide.ids)):
                guide = match_ring(s,self.path,axis)
            if guide:
                self.guide = guide
                self.path = list(guide.ids)+[guide.ids[0]]
                self.runs = source_runs(s,self.path)
                self.finder = section_finder(s.surface)
                self.seed = self.finder._seed_triangle(s.points[self.path[0]])[0]
                self.level = mean([s.points[i] for i in guide.ids])[axis]

    def ring_rows(self,distance):
        rings = []
        start,seed = self.level,self.seed
        for j in range(1,self.rows+1):
            end = self.level+distance*j/self.rows
            ring,seed = self.finder.follow_ring(seed,self.axis,start,end,
                                                len(self.guide.ids),self.guide.planes)
            rings.append(ring)
            start = end
        return rings

    def build(self,s,offset,snaps=None):
        self.limited = False
        if self.axis is not None:
            offset = tuple(v if i==self.axis else 0. for i,v in enumerate(offset))
            if length(offset) <= s.surface.size*1.e-7:
                raise Problem('short_drag')
        if not self.guide:
            return self._build(s,offset,None,snaps)
        distance = offset[self.axis]
        try:
            rings = self.ring_rows(distance)
        except Problem as exc:
            if exc.args[0]!='ring_end' or not self.last_valid:
                raise
            previous,draft = self.last_valid
            if previous*distance <= 0 or abs(previous)>abs(distance):
                raise
            self.limited = True
            return draft if not snaps else self._build(s,mul(unit(offset),abs(previous)),None,snaps)
        draft = self._build(s,offset,rings,snaps)
        self.anchors = ([] if snaps else [p for ring in rings for p in ring.anchors()])
        if not snaps:
            self.last_valid = distance,draft
        return draft

    def _snap_tile(self, surface, tile, n, left_target, right_target):
        rows = self.rows
        vertices = list(tile.vertices)
        dl = sub(left_target, vertices[rows*n]) if left_target is not None else (0.,0.,0.)
        dr = sub(right_target, vertices[rows*n+n-1]) if right_target is not None else (0.,0.,0.)
        for j in range(1, rows+1):
            t = j/rows
            for i in range(n):
                u = 0. if n == 1 else i/(n-1)
                idx = j*n+i
                if j == rows and i == 0 and left_target is not None:
                    vertices[idx] = left_target
                elif j == rows and i == n-1 and right_target is not None:
                    vertices[idx] = right_target
                else:
                    shift = mul(mix(dl, dr, u), t)
                    if length(shift) > 0.:
                        vertices[idx] = surface.closest(add(vertices[idx], shift))
        for face in tile.faces:
            coords = [vertices[v] for v in face]
            if quad_quality(coords) < 1.e-6 or dot(normal(coords), surface.normal(mean(coords))) <= 0:
                raise Problem('weld_invalid')
        snapped = Grid(vertices, tile.faces)
        snapped.rims = list(tile.rims)
        snapped.validate()
        return snapped

    def _build(self,s,offset,rings,snaps=None):
        snaps = dict(snaps) if snaps else {}
        if snaps:
            targets = list(snaps.values())
            if (len(set(targets)) != len(targets) or
                    set(targets).intersection(self.path) or
                    not set(targets) <= set(s.points) or
                    not set(snaps) <= set(self.path)):
                raise Problem('weld_invalid')
            s.check(set(targets), set())
        draft = clone(s)
        draft.end_stroke()
        previous = draft.edges.copy()
        copied,parts,tiles = {},[],[]
        winding = None
        for column,((a,b),(run,inside)) in enumerate(zip(zip(self.path,self.path[1:]),self.runs)):
            tile,side = strip(s.surface,run,offset,self.rows,inside,rings,column)
            if snaps and (a in snaps or b in snaps):
                left_t = s.points[snaps[a]] if a in snaps else None
                right_t = s.points[snaps[b]] if b in snaps else None
                tile = self._snap_tile(s.surface, tile, len(run), left_t, right_t)
            if winding is not None and side*winding <= 0:
                raise Problem('fold')
            winding = side
            for key,index in ((a,-len(run)),(b,-1)):
                if key not in copied:
                    copied[key] = snaps[key] if key in snaps else draft.new_point(tile.vertices[index])
            part = [a,b,copied[b],copied[a]]
            if len(set(part)) != len(part):
                raise Problem('weld_invalid')
            parts.append(part)
            tiles.append(([part],tile))
        if snaps:
            target_set = set(snaps.values())
            owners, outlines = defaultdict(int), set()
            for r in draft.regions.values():
                for part in r.parts:
                    outline = frozenset(boundary(part))
                    if target_set.intersection(part):
                        outlines.add(outline)
                        for e in outline:
                            if target_set.intersection(e):
                                owners[e] += 1
            for part in parts:
                outline = frozenset(boundary(part))
                if target_set.intersection(part):
                    if outline in outlines:
                        raise Problem('weld_invalid')
                    outlines.add(outline)
                    for e in outline:
                        if target_set.intersection(e):
                            owners[e] += 1
                            if owners[e] > 2:
                                raise Problem('weld_invalid')
            existing_nodes = set(i for r in draft.regions.values() for i in r.nodes)
            draft.welded = draft.welded | target_set.intersection(existing_nodes)
        grid = stitch(perimeters(parts),tiles,s.surface.size)
        angle = draft.settings[2] if len(draft.settings) > 2 else 35.
        rule = Rule(int(self.rows), True, angle, FIXED_RIM, 0)
        region = draft._add(parts[0],grid,rules=(rule,))
        region.replace(parts,grid,rules=(rule,)*len(parts))
        draft.edges.update(region.guides)
        draft.nodes = set(copied.values())
        draft.ring_guide = (None if snaps else
                            (self.guide._replace(ids=tuple(copied[i] for i in self.guide.ids))
                             if self.guide else None))
        draft.lines = links([copied[i] for i in self.path])
        draft.selected = {region.key}
        self.last_copied = dict(copied)
        validate(draft,draft.edges-previous)
        return draft


def tangent(v,n):
    return unit(sub(v,mul(n,dot(v,n))))


def steer(base,delta,n,degrees):
    forward = tangent(base,n)
    target = tangent(delta,n)
    if not degrees or not dot(target,target):
        return forward
    angle = radians(degrees)
    if dot(forward,target) >= cos(angle):
        return target
    side = cross(n,forward)
    return add(mul(forward,cos(angle)),mul(side,sin(angle) if dot(side,target)>0 else -sin(angle)))


MIN_FOLD_DOT = -.87  # ~150 deg max dihedral turn; blocks opposite thin-shell jumps.


def fold_tangent(direction, n1, n2):
    """Parallel-transport a tangent vector across a dihedral between normals n1 and n2."""
    axis = cross(n1, n2)
    if dot(axis, axis) <= 1.e-18:
        return tangent(direction, n2)
    axis = unit(axis)
    along = dot(direction, axis)
    across = dot(direction, cross(axis, n1))
    folded = add(mul(axis, along), mul(cross(axis, n2), across))
    return unit(folded) if dot(folded, folded) > 1.e-18 else tangent(direction, n2)


def _crease_corner(surface, p, n1, q, n2, direction, max_dist):
    cosine = dot(n1, n2)
    if cosine <= MIN_FOLD_DOT:
        return None
    denom = dot(n2, direction)
    if abs(denom) <= 1.e-6:
        return None
    tol = max(surface.size*2.e-5, 1.e-5)
    t = dot(n2, sub(q, p))/denom
    if t < -tol or t > max_dist+tol:
        return None
    t = max(0., min(max_dist, t))
    corner = add(p, mul(direction, t))
    if length(sub(surface.closest(corner), corner)) > tol:
        return None
    if length(sub(q, corner)) > max_dist*2.5+tol:
        return None
    return t, corner


def _probe_adjacent_face(surface, p, n1, direction, h):
    """When stepping into a crease stalls at p, probe both convex (-n1) and concave (+n1) turns."""
    candidates = (
        (.5, -.5), (.2, -.85), (-.35, -.9),  # convex ridge / overhang
        (.5, .5), (.2, .85), (-.35, .9),     # concave inner corner / wall
    )
    for forward, along_n in candidates:
        probe = add(p, add(mul(direction, h*forward), mul(n1, h*along_n)))
        q = surface.closest(probe)
        if length(sub(q, p)) <= surface.size*1.e-6:
            continue
        n2 = unit(surface.normal(q))
        if not dot(n2, n2):
            continue
        cosine = dot(n1, n2)
        if cosine <= MIN_FOLD_DOT or cosine > cos(radians(25.)):
            continue
        found = _crease_corner(surface, p, n1, q, n2, direction, h*1.5)
        if found is not None:
            return found[0], found[1], n2
    return None


def _advance(surface, p, direction, step, n=None):
    """Transport the tangent along the surface, folding cleanly across sharp creases."""
    if step <= 0.:
        return p, direction, n if n is not None else unit(surface.normal(p))
    if n is None:
        n = unit(surface.normal(p))
    direction = tangent(direction, n)
    if not dot(direction, direction):
        raise Problem('project')
    sharp = cos(radians(35.))
    eps = max(surface.size*1.e-6, step*1.e-5)
    remain = step
    base_h = step*.25
    for _ in range(24):
        if remain <= eps:
            return p, direction, n
        h = min(remain, base_h)
        raw = add(p, mul(direction, h))
        q = surface.closest(raw)
        n2 = unit(surface.normal(q))
        if not dot(n2, n2):
            raise Problem('project')
        cosine = dot(n, n2)
        dist = length(sub(q, p))
        moved = dot(sub(q, p), direction)
        err = sub(q, raw)
        err_t = sub(err, mul(n, dot(err, n)))
        if cosine >= sharp and moved >= h*.4 and dist <= h*1.6 and length(err_t) <= h*.08:
            p, n = q, n2
            direction = tangent(direction, n)
            remain -= dist
            continue
        # Sharp crease or concave corner hit directly on the adjacent face.
        if cosine < sharp:
            found = _crease_corner(surface, p, n, q, n2, direction, remain)
            if found is None:
                raise Problem('project')
            t, corner = found
            p = corner
            remain -= t
            direction = fold_tangent(direction, n, n2)
            n = n2
            if remain <= eps:
                return p, direction, n
            push = min(remain, base_h)
            nxt = surface.closest(add(p, mul(direction, push)))
            if dot(unit(surface.normal(nxt)), n) >= sharp and dot(sub(nxt, p), direction) >= push*.4:
                remain -= length(sub(nxt, p))
                p = nxt
                n = unit(surface.normal(p))
                direction = tangent(direction, n)
            continue
        # Convex or concave crease stall: closest() snapped back near p or stayed on the same face.
        adj = _probe_adjacent_face(surface, p, n, direction, max(h, step*.25))
        if adj is None:
            raise Problem('project')
        t, corner, n2 = adj
        if t > remain:
            nxt = surface.closest(add(p, mul(direction, remain)))
            if dot(sub(nxt, p), direction) < remain*.4:
                raise Problem('project')
            return nxt, tangent(direction, unit(surface.normal(nxt))), unit(surface.normal(nxt))
        p = corner
        remain -= t
        direction = fold_tangent(direction, n, n2)
        n = n2
        if remain <= eps:
            return p, direction, n
        push = min(remain, base_h)
        nxt = surface.closest(add(p, mul(direction, push)))
        if dot(unit(surface.normal(nxt)), n) >= sharp and dot(sub(nxt, p), direction) >= push*.4:
            remain -= length(sub(nxt, p))
            p = nxt
            n = unit(surface.normal(p))
            direction = tangent(direction, n)
    raise Problem('project')


def advance(surface,p,direction,step):
    """Transport the tangent in short increments, folding across sharp creases."""
    q,direction,_ = _advance(surface,p,direction,step)
    return q,direction


def crossing_point(surface,a,b,c,d,tol):
    # Intersection parameters of two finite segments on the draped guides.
    u,v,w = sub(b,a),sub(d,c),sub(c,a)
    n = cross(u,v)
    denom = dot(n,n)
    if denom <= dot(u,u)*dot(v,v)*1.e-12:
        return
    t = dot(cross(w,v),n)/denom
    f = dot(cross(w,u),n)/denom
    if -1.e-6 <= t <= 1.000001 and -1.e-6 <= f <= 1.000001:
        p = mix(c,d,max(0.,min(1.,f)))
        q = mix(a,b,t)
        gap = length(sub(q,p))
        if gap <= tol:
            return t,p
        # Chords of intersecting surface curves may pass above one another.
        # Check both projected hits locally to avoid connecting adjacent shells.
        size = min(length(u),length(v))
        if gap <= .2*size:
            left,right = surface.closest(p),surface.closest(q)
            separation = sub(left,right)
            if (length(separation) <= max(tol,.02*size) and
                    abs(dot(separation,surface.normal(left))) <= tol and
                    dot(surface.normal(left),surface.normal(right)) > 0):
                return t,left


class Extension(object):
    def __init__(self,s,angle,snap,fill):
        self.path = reference(s)
        self.angle,self.snap,self.fill = angle,snap,fill
        self.start = None
        self.trail = [(0.,0.,0.)]
        self.nodes,lines = s.visible()
        self.nodes -= set(self.path)
        self.paths = s.paths(lines)
        self.unit = sum(path_length(self.paths[e]) for e in links(self.path))
        if self.unit <= s.surface.size*1.e-6:
            raise Problem('reference')
        self.owners = defaultdict(list)
        self.borders = {}
        self.padding = s.surface.size*1.e-5
        for r in s.regions.values():
            if r.visible:
                for i in r.nodes:
                    self.owners[i].append(r)
                for a,b in rim_edges(r.loops):
                    e = edge(a,b)
                    self.owners[e].append(r)
                    self.borders[e] = bounds(self.paths[e])
                    path = self.paths[e]
                    self.padding = max(self.padding,.2*max(length(sub(p,q)) for p,q in zip(path,path[1:])))

    def contact(self,s,a,b,radius):
        tol = s.surface.size*1.e-5
        route = guide(s.surface,a,b)
        box = bounds(route)
        near = [e for e,bb in self.borders.items() if overlaps(box,bb,self.padding)]
        for p,q in zip(route,route[1:]) if near else ():
            hits = []
            for e in near:
                border = self.paths[e]
                for c,d in zip(border,border[1:]):
                    result = crossing_point(s.surface,p,q,c,d,tol)
                    if result and length(sub(result[1],a)) > tol:
                        hits.append((result[0],e,result[1]))
            if hits:
                _,e,pos = min(hits)
                node = min(e,key=lambda i:length(sub(s.points[i],pos)))
                if length(sub(s.points[node],pos)) <= max(tol,radius):
                    return s.points[node],node
                return s.surface.closest(pos),e
        # Do not snap across the wall of a thin shell.
        close = []
        for i in self.nodes:
            v = sub(s.points[i],b)
            dist = length(v)
            if dist > max(radius,tol):
                continue
            if (dist <= tol or (dot(s.surface.normal(b),s.surface.normal(s.points[i])) > 0 and
                               abs(dot(v,s.surface.normal(b))) < .5*dist)):
                close.append((dist,i))
        if close:
            i = min(close)[1]
            return s.points[i],i
        return b,None

    def preview(self,s,delta):
        path = self.path
        if self.start is None:
            axis = sub(s.points[path[-1]],s.points[path[0]])
            self.start = path[0] if dot(axis,delta) < 0 else path[-1]
        if self.start == path[0]:
            path = path[::-1]
        p = s.points[self.start]
        s.check({self.start},set())
        prev_pt = s.points[path[-2]]
        route = guide(s.surface,prev_pt,p)
        initial_dir = sub(route[-1],route[-2]) if len(route)>=2 else sub(p,prev_pt)
        n = unit(s.surface.normal(p))
        direction = tangent(initial_dir,n)
        if not dot(direction,direction):
            direction = sub(p,prev_pt)
        if self.angle and delta != self.trail[-1]:
            self.trail.append(delta)
        distance = path_length(self.trail) if self.angle else length(delta)
        groups = int(distance/self.unit+.5)
        width = len(path)-1
        if not groups:
            return [],None
        if width*groups > 4096:
            raise Problem('dense')
        step = self.unit/width
        positions = []
        if self.angle:
            trail = samples(self.trail,width*groups)
        for i in range(width*groups):
            motion = sub(trail[i+1],trail[i]) if self.angle else delta
            direction = steer(direction,motion,n,self.angle)
            try:
                q,direction,n = _advance(s.surface,p,direction,step,n)
            except Problem:
                if len(positions) >= width:
                    return positions[:len(positions)//width*width],None
                raise
            q,target = self.contact(s,p,q,self.snap*step)
            if target is not None and length(sub(p,q)) < .3*step and positions:
                positions.pop()
            positions.append(q)
            if target is not None:
                if target in path:
                    raise Problem('crossing')
                s.check(set() if isinstance(target,tuple) else {target},
                        {target} if isinstance(target,tuple) else set())
                return positions,target
            p = q
        return positions,None

    def build(self,s,positions,target):
        if not positions:
            raise Problem('short_drag')
        draft = clone(s)
        draft.end_stroke()
        ids = [self.start]
        if isinstance(target,tuple):
            target = draft.split(target,positions[-1])
        ids.extend(draft.new_point(p) for p in (positions if target is None else positions[:-1]))
        if target is not None:
            ids.append(target)
        fresh = links(ids)
        if fresh.intersection(draft.edges) or len(fresh) != len(ids)-1:
            raise Problem('duplicate')
        if target is not None and self.fill:
            draft._complete(ids)
        else:
            draft.edges.update(fresh)
            validate(draft,fresh)
        width = len(self.path)-1
        last = (len(ids)-2)//width*width
        draft.nodes = {ids[last],ids[-1]}
        draft.lines = links(ids[last:])
        return draft
