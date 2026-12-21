# -*- coding: utf-8 -*-
from __future__ import division
from math import acos, ceil, cos, degrees, radians, sin, pi
from collections import defaultdict
from itertools import chain
from .network import drape, guide, crossings, bounds, overlaps
from .brushes import Stroke, VertexStroke
from . import advanced, joins
from .history import clone
from .geometry import sub, add, mul, unit, cross, dot, mix, pairs, orient, edge, length, Problem

GUIDES, BRUSHES, AREAS, ADVANCED, KEYS_PAGE, FILES, SETTINGS = range(7)
TEAL = (49, 214, 188)
BLUE = (105, 192, 255)
AMBER = (255, 166, 57)
WHITE = (255, 255, 255)
CORAL = (255, 112, 84)
PINK = (255, 56, 150)
YELLOW = (255, 226, 62)
RING_ANCHOR = (255, 128, 32)
NEXT_RIM = (103, 216, 255)
AXIS_COLORS = ((255,77,72),(94,225,99),(65,151,255))
CLOSE = (140, 255, 96)
FOCUS = (255, 255, 245)
LARGE = (PINK, YELLOW, CLOSE, FOCUS, RING_ANCHOR)
GRAY = (153, 162, 179)
FILL = (29, 104, 192)
FILL_ACTIVE = (102, 63, 203)
FILL_LOCKED = (75, 85, 110)


DOT_SMALL = 4
DOT_LARGE = 7


def radius(color):
    return DOT_LARGE if color in LARGE else 5 if color==WHITE else DOT_SMALL


class Mark(tuple):
    """A 3-tuple (color, paths, dots) with optional explicit dot_radius / line_width."""
    def __new__(cls, color, paths, dots, dot_radius=None, line_width=None):
        obj = tuple.__new__(cls, (color, paths, dots))
        obj.dot_radius = dot_radius
        obj.line_width = line_width
        return obj

    def __eq__(self, other):
        if not tuple.__eq__(self, other):
            return False
        if isinstance(other, Mark):
            return (self.dot_radius == other.dot_radius and
                    self.line_width == other.line_width)
        return True

    def __ne__(self, other):
        return not self.__eq__(other)


def style(group):
    """Return (dot_radius, line_width) for a render group tuple or Mark."""
    color = group[0]
    dot_r = getattr(group, 'dot_radius', None)
    line_w = getattr(group, 'line_width', None)
    if dot_r is None:
        dot_r = radius(color)
    if line_w is None:
        line_w = 3. if color in (PINK, WHITE) else 1.
    return dot_r, line_w


class Tiles(list):
    """Display-only triangles. Project intermediate samples onto the source."""
    def __init__(self,surface,grid):
        list.__init__(self)
        # Keep dense grids bounded and avoid cracks between neighboring cells.
        longest = 0.
        for face in grid.faces:
            for i,j in pairs(face):
                longest = max(longest,length(sub(grid.vertices[i],grid.vertices[j])))
        count = max(1,len(grid.faces))
        density = getattr(surface,'preview_density',48)
        steps = max(1,min(8,int(ceil(longest*density/surface.size)),int((18000/count)**.5)))
        samples = {}
        def sample(p):
            if p not in samples:
                samples[p] = surface.closest(p)
            return samples[p]
        for face in grid.faces:
            a,b,c,d = [grid.vertices[i] for i in face]
            if steps==1:
                self.extend(((a,b,c),(a,c,d)))
                continue
            previous = None
            for row in range(steps+1):
                p,q = mix(a,d,row/steps),mix(b,c,row/steps)
                current = [sample(mix(p,q,col/steps)) for col in range(steps+1)]
                if previous:
                    for j in range(steps):
                        self.extend(((previous[j],previous[j+1],current[j+1]),
                                     (previous[j],current[j+1],current[j])))
                previous = current


class FaceTiles(Tiles):
    """Display-only triangles for a subset of selected quad faces."""
    alpha = 0.55

    def __init__(self, surface, sketch, refs):
        list.__init__(self)
        density = getattr(surface, 'preview_density', 48)
        longest = 0.
        for key, i in refs:
            grid = sketch.regions[key].grid
            if not grid or i >= len(grid.faces):
                continue
            face = grid.faces[i]
            for u, v in pairs(face):
                longest = max(longest, length(sub(grid.vertices[u], grid.vertices[v])))
        count = max(1, len(refs))
        steps = max(1, min(8, int(ceil(longest*density/surface.size)), int((18000/count)**.5)))
        samples = {}
        def sample(p):
            if p not in samples:
                samples[p] = surface.closest(p)
            return samples[p]
        for key, i in refs:
            grid = sketch.regions[key].grid
            if not grid or i >= len(grid.faces):
                continue
            a, b, c, d = [grid.vertices[j] for j in grid.faces[i]]
            if steps == 1:
                self.extend(((a, b, c), (a, c, d)))
                continue
            previous = None
            for row in range(steps+1):
                p, q = mix(a, d, row/steps), mix(b, c, row/steps)
                current = [sample(mix(p, q, col/steps)) for col in range(steps+1)]
                if previous:
                    for j in range(steps):
                        self.extend(((previous[j], previous[j+1], current[j+1]),
                                     (previous[j], current[j+1], current[j])))
                previous = current


def guide_edit(ui,method,*args,**kwargs):
    """Keep the pending stroke, split point and selection intact on dismissal."""
    source = ui.sketch
    if not source.chain or not source.edges:
        ui.added(getattr(source,method)(*args,**kwargs))
        return True
    draft = clone(source)
    draft._paths = source._paths
    changes = []
    kwargs['transitions'] = changes
    result = getattr(draft,method)(*args,**kwargs)
    if changes:
        names = {tuple(part):r.key for r in draft.regions.values() for part in r.parts}
        affected = [(names[loop],m,n) for loop,m,n in changes if loop in names]
        if len(affected)!=len(changes):
            raise Problem('conflict')
        if not ui.confirm_transition(affected,manual=True):
            return False
        if ui.sketch is not source or not source.surface.valid():
            raise Problem('conflict')
    source.__dict__.update(draft.__dict__)
    ui.added(result)
    return True


def trace(grid):
    """Batch consecutive edges into walks. Visit each wire exactly once."""
    graph = {i: set(ns) for i, ns in grid.neighbors.items()}
    for start in sorted(graph, key=lambda i: len(graph[i]) % 2, reverse=True):
        while graph[start]:
            i = start
            path = [grid.vertices[i]]
            while graph[i]:
                j = graph[i].pop()
                graph[j].remove(i)
                path.append(grid.vertices[j])
                i = j
            yield path


def ring(surface, p, percent):
    n = unit(surface.normal(p))
    x = unit(cross(n, (0,1,0) if abs(n[0]) > .8 else (1,0,0)))
    y = cross(n, x)
    r = surface.size*percent/100
    path = []
    for i in range(32):
        angle = 2*pi*i/32
        offset = add(mul(x, r*cos(angle)), mul(y, r*sin(angle)))
        path.append(surface.closest(add(p, offset)))
    return path+[path[0]]


class Preview(object):
    def __init__(self, sketch):
        self.s = sketch
        self.wires, self.guides = {}, {}
        self.tiles = {}
        self.base, self.extra = [], []
        self.stamp = None
        self.nodes, self.points, self.bad, self.boxes = set(), {}, set(), {}

    def groups(self, areas=False, show_selection=True, render_faces=True, face_fill=False):
        s = self.s
        cache, groups, closed = {}, [], set()
        tiles, fills = {}, []
        for r in s.regions.values():
            if not r.visible:
                continue
            if not r.grid:
                continue
            closed.update(r.guides)
            k = (r.grid, r.grid.version)
            if k not in self.wires:
                cache[k] = [drape(s.surface, path) for path in trace(r.grid)]
            else:
                cache[k] = self.wires[k]
            color = BLUE if r.key in s.selected else (GRAY if r.locked else TEAL)
            if render_faces:
                tiles[k] = self.tiles[k] if k in self.tiles else Tiles(s.surface,r.grid)
                fill = FILL_LOCKED if r.locked else FILL_ACTIVE if r.key in s.selected else FILL
                fills.append((fill,tiles[k],[]))
            groups.append((color, cache[k], []))
        self.tiles = tiles
        face_sel_fill = []
        face_sel_wire = []
        if show_selection and s.selection_kind=='face' and s.faces:
            marks = face_marks(s, s.faces, YELLOW, fill=face_fill)
            if face_fill:
                face_sel_fill = marks
            else:
                face_sel_wire = marks
        groups = fills+face_sel_fill+groups
        nodes, lines = s.visible()
        guides = s.paths(lines)
        if nodes != self.nodes or guides != self.guides or self.points != s.points:
            self.stamp = None
            self.boxes = {e: bounds(path) for e, path in guides.items()}
            self.bad = crossings(guides, s.surface.size)
            self.nodes, self.guides, self.points = nodes, guides, s.points.copy()
        self.wires = cache
        active,selected_lines = s.selection(areas) if show_selection else (set(),set())
        if show_selection:
            active = active.union(s.chain[-1:])
        highlight = NEXT_RIM if s.continuation and not areas else WHITE
        by_color = defaultdict(list)
        for e, path in guides.items():
            color = PINK if e in self.bad else highlight if e in selected_lines else CORAL if e in closed else AMBER
            by_color[color].append(path)
        for color in (AMBER, CORAL, highlight, PINK):
            dots = [s.points[i] for i in nodes if (i in active) == (color == highlight)] if color in (AMBER,highlight) else []
            if by_color[color] or dots:
                groups.append((color, by_color[color], dots))
        if face_sel_wire:
            groups.extend(face_sel_wire)
        self.base, self.extra = groups, []
        self.connected = None
        return groups

    def reaches(self, start, end):
        if self.connected is None:
            neighbors = defaultdict(set)
            for i,j in self.guides:
                neighbors[i].add(j)
                neighbors[j].add(i)
            todo = [start]
            self.connected = {start}
            while todo:
                for i in neighbors[todo.pop()]-self.connected:
                    self.connected.add(i)
                    todo.append(i)
        return end in self.connected

    def hover(self, view, xy, ctrl, shift, alt, radius, allow_create=True, allow_faces=True, face_fill=False):
        s = self.s
        if shift and not alt:
            p = view.hit(xy)
            return [(FOCUS, [ring(s.surface, p, radius)], [])] if p is not None else []
        node, line, p = target(s, self, view, xy)
        if alt:
            if node is not None:
                return [Mark(PINK, [], [p], dot_radius=DOT_LARGE)]
            return [Mark(PINK, [self.guides[line]], [], line_width=3.)] if line else []
        marker = [self.guides[line]] if line else []
        if line and not s.chain and not ctrl:
            p = split_position(s,line,p,view,xy)
        if ctrl and not s.chain:
            if node is not None:
                return [Mark(FOCUS, [], [p], dot_radius=DOT_LARGE)]
            if line:
                return [Mark(WHITE, marker, [], line_width=3.)]
            if allow_faces:
                ref = face_index(s,self,view).pick(view,xy)
                if ref is not None:
                    return face_marks(s,[ref],YELLOW,fill=face_fill)
            return []
        if not s.chain:
            if node is not None:
                return [Mark(FOCUS, [], [p], dot_radius=DOT_LARGE)]
            if line:
                return [Mark(FOCUS, marker, [p], dot_radius=DOT_LARGE, line_width=1.)]
            if allow_create and p is not None:
                return [Mark(FOCUS, [], [p], dot_radius=DOT_SMALL)]
            return []
        start = s.chain[-1]
        if p is None or start == node:
            return []
        route = guide(s.surface, s.points[start], p)
        end = line[0] if line else node
        closing = end is not None and self.reaches(start, end)
        color = CLOSE if closing else YELLOW
        if (node is not None and edge(start,node) in self.guides) or (line and start in line):
            return [Mark(FOCUS, marker, [p], dot_radius=DOT_SMALL, line_width=1.)]
        key = (start, node if node is not None else -1)
        box = bounds(route)
        candidates = {e:path for e,path in self.guides.items() if e != line and
                      overlaps(box, self.boxes[e], s.surface.size*1.e-5)}
        candidates[key] = route
        if (any(edge(a,b) in self.bad for a,b in zip(s.chain,s.chain[1:])) or
                crossings(candidates, s.surface.size, {key})):
            color = PINK
        dot_r = DOT_LARGE if (node is not None or line) else DOT_SMALL
        return [Mark(color, [route]+marker, [p], dot_radius=dot_r)]


def distance2(a, b):
    return (a[0]-b[0])**2+(a[1]-b[1])**2


def nearest(xy, a, b):
    u, v = b[0]-a[0], b[1]-a[1]
    t = ((xy[0]-a[0])*u+(xy[1]-a[1])*v)/(u*u+v*v or 1)
    t = max(0., min(1., t))
    return distance2(xy, (a[0]+u*t, a[1]+v*t)), t


class Screen(object):
    """Spatial index for the current view. No host projection calls on cache hits."""
    def __init__(self, sketch, preview, view):
        self.nodes, self.segments = defaultdict(list), defaultdict(list)
        self.long = []
        screen = {}

        def project(p):
            if p not in screen:
                screen[p] = view.project(p)
            return screen[p]

        for i in preview.nodes:
            pos = project(sketch.points[i])
            if pos:
                self.nodes[self.cell(pos)].append((i,pos))
        for line,path in preview.guides.items():
            a = project(path[0])
            for p,q in zip(path,path[1:]):
                b = project(q)
                if a and b:
                    x0,y0 = self.cell(a)
                    x1,y1 = self.cell(b)
                    item = line,p,q,a,b
                    if (abs(x0-x1)+1)*(abs(y0-y1)+1) > 48:
                        self.long.append(item)
                    else:
                        for x in range(min(x0,x1),max(x0,x1)+1):
                            for y in range(min(y0,y1),max(y0,y1)+1):
                                self.segments[x,y].append(item)
                a = b

    @staticmethod
    def cell(xy):
        return int(xy[0]//32), int(xy[1]//32)

    def nearby(self, xy, index):
        x,y = self.cell(xy)
        for u in range(x-1,x+2):
            for v in range(y-1,y+2):
                for item in index.get((u,v),()):
                    yield item


def screen_index(sketch, preview, view):
    stamp = view.stamp() if hasattr(view,'stamp') else None
    if stamp is None or stamp != preview.stamp:
        preview.screen = Screen(sketch,preview,view)
        preview.stamp = stamp
    return preview.screen


def same_side(surface, p, q, tol=None):
    """Avoid snapping across the wall of a thin shell."""
    v = sub(q, p)
    dist = length(v)
    if (tol is not None and dist <= tol) or dist <= 1.e-12:
        return True
    np, nq = surface.normal(p), surface.normal(q)
    return dot(np, nq) > 0 and abs(dot(v, np)) < .5 * dist


def near_node(sketch, screen, view, xy, allowed=None, exclude=None):
    best, node = 81., None
    for i,pos in screen.nearby(xy,screen.nodes):
        if i == exclude or (allowed is not None and i not in allowed):
            continue
        d = distance2(xy,pos)
        if d < best and view.visible(sketch.points[i]):
            best, node = d, i
    return node


def match_near_nodes(sketch, preview, view, sources, exclude=None, can_pair=None, allow_target=None, max_world=None):
    """Return one-to-one (source_key, target_node) pairs within 9 px on the same surface side."""
    if not sources:
        return []
    screen = screen_index(sketch, preview, view)
    excluded = set(exclude or ())
    tol = sketch.surface.size * 1.e-5
    candidates = []
    for order, (src, world_pos) in enumerate(sources):
        xy = view.project(world_pos)
        if not xy:
            continue
        for target, pos in screen.nearby(xy, screen.nodes):
            if target in excluded:
                continue
            d2 = distance2(xy, pos)
            if d2 >= 81.:
                continue
            target_pos = sketch.points[target]
            if max_world is not None and length(sub(world_pos, target_pos)) > max_world:
                continue
            if not view.visible(target_pos):
                continue
            if not same_side(sketch.surface, world_pos, target_pos, tol):
                continue
            if allow_target is not None and not allow_target(target):
                continue
            if can_pair is not None and not can_pair(src, target):
                continue
            candidates.append((d2, order, src, target))
    candidates.sort()
    chosen_src, chosen_tgt, pairs_by_order = set(), set(), []
    for _, order, src, target in candidates:
        if src in chosen_src or target in chosen_tgt:
            continue
        chosen_src.add(src)
        chosen_tgt.add(target)
        pairs_by_order.append((order, src, target))
    pairs_by_order.sort()
    return [(src, target) for _, src, target in pairs_by_order]


def target(sketch, preview, view, xy, nodes=True, lines=True, stroke=None):
    screen = screen_index(sketch,preview,view)
    allowed = stroke.snap_nodes if stroke else None
    node = near_node(sketch,screen,view,xy,allowed) if nodes else None
    if node is not None:
        return node, None, sketch.points[node]
    best, line, snapped = 36., None, None
    for e,p,q,a,b in chain(screen.nearby(xy,screen.segments), screen.long):
        if not lines or (stroke and e not in stroke.snap_lines):
            continue
        d,t = nearest(xy,a,b)
        if d < best:
            hit = sketch.surface.closest(mix(p,q,t))
            if not nodes and hit in (sketch.points[e[0]],sketch.points[e[1]]):
                continue
            if view.visible(hit):
                best, line, snapped = d,e,hit
    return None, line, snapped if line else view.hit(xy)


def split_position(s,line,point,view,xy):
    sample = joins.handle_sample(s,line,point)
    if sample is not None:
        pos = view.project(sample)
        if pos and distance2(pos,xy)<=81 and view.visible(sample):
            return sample
    return point


def brush_hint(sketch, tool, p, radius):
    if p is None:
        return []
    if tool == 'vertex':
        path = [guide(sketch.surface,sketch.points[sketch.chain[-1]],p)] if (
            sketch.chain and sketch.points[sketch.chain[-1]] != p) else []
        return [(AMBER,path,[p])]
    color = AMBER if tool == 'push' else BLUE
    return [(color,[ring(sketch.surface,p,radius)],[])]


def pick(sketch, preview, view, xy):
    return target(sketch, preview, view, xy)[:2]


def _edge_turn(s, prev, nxt, node):
    """Turn angle in degrees when continuing from edge prev through node to nxt (0 = straight)."""
    a = prev[0] if prev[1] == node else prev[1]
    b = nxt[1] if nxt[0] == node else nxt[0]
    p = s.points[node]
    va = sub(s.points[a], p)
    vb = sub(s.points[b], p)
    n = unit(s.surface.normal(p)) if getattr(s, 'surface', None) is not None else (0., 0., 0.)
    if dot(n, n) > 1.e-12:
        pa = sub(va, mul(n, dot(va, n)))
        pb = sub(vb, mul(n, dot(vb, n)))
        if dot(pa, pa) > 1.e-16 and dot(pb, pb) > 1.e-16:
            va, vb = pa, pb
    ua, ub = unit(va), unit(vb)
    if not dot(ua, ua) or not dot(ub, ub):
        return 180.
    cosine = max(-1., min(1., -dot(ua, ub)))
    return degrees(acos(cosine))


def _edge_owners(s):
    owners = defaultdict(set)
    for r in s.regions.values():
        for idx, part in enumerate(r.parts):
            tag = (r.key, idx)
            for i in range(len(part)):
                owners[edge(part[i], part[(i+1)%len(part)])].add(tag)
    return owners


def edge_chain(s, start, max_angle=45., allowed=None):
    """Follow an edge loop matching boundary role and keeping turns within max_angle."""
    lines = allowed if allowed is not None else s.visible()[1]
    if start not in lines:
        return {start}
    graph = defaultdict(set)
    for e in lines:
        graph[e[0]].add(e)
        graph[e[1]].add(e)
    owners = _edge_owners(s)
    def role(e):
        return min(len(owners[e]), 2)
    start_role = role(start)
    chain_edges = {start}
    for seed in start:
        node = seed
        prev = start
        while True:
            cands = [e for e in graph[node] if e != prev and e not in chain_edges]
            if not cands:
                break
            same = [e for e in cands if role(e) == start_role]
            if start_role == 2 and len(graph[node]) == 4:
                opposite = [e for e in same if not owners[e].intersection(owners[prev])]
                pool = opposite or same
            elif same:
                pool = same
            else:
                break
            best = min(pool, key=lambda e: _edge_turn(s, prev, e, node))
            if _edge_turn(s, prev, best, node) > max_angle + 1.e-6:
                break
            chain_edges.add(best)
            node = best[1] if best[0] == node else best[0]
            prev = best
    return chain_edges


def free_edge_target(s, preview, view, xy):
    screen = screen_index(s, preview, view)
    free = advanced.free_edges(s)
    best, line, snapped = 36., None, None
    for e, p, q, a, b in chain(screen.nearby(xy, screen.segments), screen.long):
        if e not in free:
            continue
        d, t = nearest(xy, a, b)
        if d < best:
            hit = s.surface.closest(mix(p, q, t))
            if view.visible(hit):
                best, line, snapped = d, e, hit
    return line, snapped


def extrude_edge_path(s, seeds, whole_chain, max_angle=45.):
    free = advanced.free_edges(s)
    seeds = set(seeds)
    if not seeds or not (seeds <= free):
        raise Problem('one_rim')
    if whole_chain:
        chosen = set()
        for e in seeds:
            chosen.update(edge_chain(s, e, max_angle, allowed=free))
    else:
        chosen = seeds
    ids = {i for e in chosen for i in e}
    if (any(set(e) <= ids for e in s.visible()[1] - free) or
            any(set(part) <= ids for r in s.regions.values() for part in r.parts)):
        raise Problem('one_rim')
    path = advanced.order(ids, chosen)
    s.check(ids, chosen)
    return path


def box_collect(s, preview, view, a, b, through):
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    inside = set()
    nodes, lines = s.visible()
    for i in nodes:
        p = s.points[i]
        q = view.project(p)
        if q and x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and (through or view.visible(p)):
            inside.add(i)
    picked_lines = {e for e in lines if set(e) <= inside}
    picked_faces = face_index(s, preview, view).box(view, a, b)
    return inside, picked_lines, picked_faces


def face_marks(s, refs, color, fill=False):
    if not refs:
        return []
    if fill:
        return [(color, FaceTiles(s.surface, s, refs), [])]
    # Wireframe mode (Max, or when Render faces is off): deduplicate shared edges
    # and emphasize only the outer boundary without interior hatching lines.
    counts = defaultdict(int)
    coords = {}
    for key, i in refs:
        grid = s.regions[key].grid
        if not grid or i >= len(grid.faces):
            continue
        face = grid.faces[i]
        for u, v in pairs(face):
            ek = (key, edge(u, v))
            counts[ek] += 1
            if ek not in coords:
                coords[ek] = [grid.vertices[u], grid.vertices[v]]
    outer = [coords[ek] for ek, c in counts.items() if c == 1]
    inner = [coords[ek] for ek, c in counts.items() if c > 1]
    result = []
    if inner:
        result.append(Mark(color, inner, [], line_width=1.))
    if outer:
        result.append(Mark(color, outer, [], line_width=3.))
    return result


class FaceIndex(object):
    def __init__(self,s,view):
        self.cells = defaultdict(list)
        self.large, self.items = [], []
        for r in reversed(list(s.regions.values())):
            if not r.visible or not r.grid:
                continue
            pts = r.grid.vertices
            coords = [view.project(p) for p in pts]
            for i,f in enumerate(r.grid.faces):
                q = [coords[j] for j in f]
                if None in q:
                    continue
                xs,ys = zip(*(Screen.cell(p) for p in q))
                item = ((r.key,i),q,[pts[j] for j in f])
                self.items.append(item)
                if (max(xs)-min(xs)+1)*(max(ys)-min(ys)+1)>64:
                    self.large.append(item)
                else:
                    for x in range(min(xs),max(xs)+1):
                        for y in range(min(ys),max(ys)+1):
                            self.cells[x,y].append(item)

    def pick(self,view,xy):
        for ref,q,pts in chain(self.cells.get(Screen.cell(xy),()),self.large):
            signs = [orient(a,b,xy) for a,b in pairs(q)]
            if min(signs)<0<max(signs) or min(signs)==max(signs)==0:
                continue
            if view.visible(pts[min(range(4),key=lambda i:distance2(xy,q[i]))]):
                return ref

    def box(self,view,a,b):
        x0,x1 = sorted((a[0],b[0]))
        y0,y1 = sorted((a[1],b[1]))
        return {ref for ref,q,pts in self.items if all(x0<=x<=x1 and y0<=y<=y1 for x,y in q)
                and all(view.visible(p) for p in pts)}


def face_index(s,preview,view):
    stamp = view.stamp() if hasattr(view,'stamp') else None
    token = stamp,tuple((r.key,r.grid,r.grid.version) for r in s.regions.values() if r.visible and r.grid)
    if stamp is None or getattr(preview,'face_token',None)!=token:
        preview.face_index = FaceIndex(s,view)
        preview.face_token = token
    return preview.face_index


def region_at(sketch, view, xy, node, line):
    for r in reversed(list(sketch.regions.values())):
        if not r.visible:
            continue
        if node in r.nodes or line in r.guides:
            return r.key
        if node is not None or line or not r.grid:
            continue
        vertices = r.grid.vertices
        coords = [view.project(p) for p in vertices]
        for face in r.grid.faces:
            quad = [coords[i] for i in face]
            if None in quad:
                continue
            signs = [orient(a, b, xy) for a,b in pairs(quad)]
            if min(signs) >= 0 or max(signs) <= 0:
                i = min(face, key=lambda j: distance2(xy, coords[j]))
                if view.visible(vertices[i]):
                    return r.key


def drag_offset(view,s,path,anchor,origin,xy,hit):
    if origin is not None and hit is not None:
        return sub(hit,origin)
    # The gesture may start on empty space. Map pixels onto a local tangent plane.
    p = s.points[path[0]]
    n = unit(s.surface.normal(p))
    x = mul(unit(cross(n,(0,1,0) if abs(n[0])>.8 else (1,0,0))),s.surface.size*.05)
    y = cross(n,x)
    a,b,c = [view.project(q) for q in (p,add(p,x),add(p,y))]
    if not a or not b or not c or abs(orient(a,b,c)) < 1.e-6:
        raise Problem('project')
    q = (a[0]+xy[0]-anchor[0],a[1]+xy[1]-anchor[1])
    return mul(add(mul(x,orient(a,q,c)),mul(y,orient(a,b,q))),1/orient(a,b,c))


class AxisDrag(object):
    """Use a fixed screen-space axis for the whole stroke, even off the mesh."""
    def __init__(self,view,origin,size,axis):
        self.origin = origin
        self.direction = tuple(1. if i==axis else 0. for i in range(3))
        self.color = AXIS_COLORS[axis]
        center = view.project(origin)
        if center is None:
            raise Problem('axis_view')
        for fraction in (.1,.025,.00625):
            span = size*fraction
            vectors = []
            for k in range(3):
                step = tuple(span if k==i else 0. for i in range(3))
                a,b = view.project(sub(origin,step)),view.project(add(origin,step))
                if a and b:
                    vectors.append(((b[0]-a[0])*.5,(b[1]-a[1])*.5))
                elif a or b:
                    a,b = a or center,b or center
                    vectors.append((b[0]-a[0],b[1]-a[1]))
                else:
                    vectors.append((0.,0.))
            x,y = vectors[axis]
            pixels = (x*x+y*y)**.5
            if pixels >= 3. and pixels >= .05*max((u*u+v*v)**.5 for u,v in vectors):
                self.screen = x/pixels,y/pixels
                self.scale = span/pixels
                return
        raise Problem('axis_view')

    def offset(self,anchor,xy):
        d = sum((b-a)*u for a,b,u in zip(anchor,xy,self.screen))
        return mul(self.direction,d*self.scale) if abs(d)>=3. else None

    def line(self,delta):
        return self.color,[[self.origin,add(self.origin,delta)]],[]


SMART_ENTER_COS = cos(radians(22.))
SMART_EXIT_COS = cos(radians(32.))


class SmartAxisDrag(object):
    """Snap near world axes with hysteresis; fall back to free drag when steered away."""
    def __init__(self, view, origin, size):
        self.axes = {}
        for axis in (0, 1, 2):
            try:
                self.axes[axis] = AxisDrag(view, origin, size, axis)
            except Problem:
                pass

    def pick(self, anchor, xy, current=None):
        dx, dy = xy[0] - anchor[0], xy[1] - anchor[1]
        dist2 = dx*dx + dy*dy
        if dist2 < 9. or not self.axes:
            return None
        inv = dist2 ** -.5
        ux, uy = dx*inv, dy*inv
        scores = {a: abs(ux*drag.screen[0] + uy*drag.screen[1])
                  for a, drag in self.axes.items()}
        best_axis = max(scores, key=scores.get)
        best_score = scores[best_axis]
        if current in scores:
            cur_score = scores[current]
            if best_axis != current and best_score >= SMART_ENTER_COS and best_score > cur_score + 0.05:
                return best_axis
            if cur_score >= SMART_EXIT_COS:
                return current
            return best_axis if best_score >= SMART_ENTER_COS else None
        return best_axis if best_score >= SMART_ENTER_COS else None


class Gesture(object):
    def __init__(self, ui):
        self.ui = ui
        self.mode = None
        self.stroke = None
        self.operation = None
        self.right = False

    def _ring_draft(self):
        session = getattr(self.ui, 'ring_session', None)
        if session and session.ring_count:
            return session.active_draft
        return self.ui.sketch

    def section_preview(self,p,axis=None):
        ui = self.ui
        anchors = []
        loop = advanced.section(self._ring_draft(),p,ui.loop_count.value(),ui.method.currentIndex(),
                                axis,ui.ring_mirror.isChecked(),anchors)
        if not loop:
            return [],loop
        groups = [(YELLOW,[loop+loop[:1]],[q for q in loop if q not in anchors])]
        if anchors:
            groups.append((RING_ANCHOR,[],anchors))
        return groups,loop

    def ring_connect_preview(self, loop):
        ui = self.ui
        session = getattr(ui, 'ring_session', None)
        if not session or not session.ring_count or not loop:
            return None, None
        try:
            draft, res, ids, key = session.connect_preview(
                loop, ui.ring_rows.value(), joins.bridge)
        except Problem:
            return None, None
        region = draft.regions[key]
        anchors = list(loop.anchors()) if isinstance(loop, advanced.AlignedRing) else []
        marks = set(anchors)
        groups = [(YELLOW, list(trace(region.grid)) + [loop + loop[:1]],
                   [q for q in loop if q not in marks])]
        if anchors:
            groups.append((RING_ANCHOR, [], anchors))
        return groups, (draft, res, ids, key)

    def advanced_hint(self,view,xy):
        ui = self.ui
        if ui.advanced_tool != 'section':
            ff = ui.uses_face_fill() if hasattr(ui, 'uses_face_fill') else False
            return ui.preview.hover(view,xy,True,False,False,0,
                                    allow_faces=(ui.advanced_tool=='auto_relax'),
                                    face_fill=ff)
        p = view.hit(xy)
        if p is None:
            return []
        method = ui.method.currentIndex()
        if method == 5:
            return [Mark(FOCUS,[],[p],dot_radius=DOT_SMALL)]
        groups,loop = self.section_preview(p)
        if not loop:
            return [(PINK,[],[p])]
        session = getattr(ui, 'ring_session', None)
        if session and session.ring_count:
            connected, _ = self.ring_connect_preview(loop)
            return connected if connected else [(PINK, [loop + loop[:1]], [p])]
        return groups

    def begin_advanced(self,view,xy,ctrl,shift,tool=None,right=False,path=None):
        ui = self.ui
        s = ui.sketch
        self.mode = 'advanced'
        self.anchor,self.ctrl,self.right = xy,ctrl,right
        self.action = tool or ui.advanced_tool
        self.extrude_snaps = []
        self.pending_extend_target = None
        if self.action in advanced.EDIT_TOOLS:
            op = ui.begin_edit()
            self.node,self.line = pick(s,ui.preview,view,xy)
            if self.action=='bridge' and shift and not right:
                self.origin = view.hit(xy)
                if self.origin is None:
                    raise Problem('project')
                self.source = op.first or op.second
                self.destination = op.second if op.first else set()
                if not self.source:
                    raise Problem('one_rim')
                if not op.first:
                    try:
                        self.source,self.destination = joins.groups(s,self.source)
                    except Problem:
                        pass
                path = advanced.front(s,self.source)
                self.loop_source = path[0]==path[-1]
                self.trail = [self.origin]
            else:
                self.action = 'edit_select'
            return
        self.origin = view.hit(xy)
        self.ring_extruding = False
        self.ring_has_active = False
        self.ring_extrude_op = None
        self.ring_axis_drag = None
        self.ring_last_offset = None
        if self.action == 'extend':
            self.operation = advanced.Extension(s,ui.turn_limit.value(),
                                                ui.join_radius.value()/100,ui.extend_fill.isChecked())
        elif self.action == 'extrude':
            snap = ui.axis_snap.checkedId()
            self.axis_drag = None
            self.smart_drag = None
            self.smart_axis = None
            self.smart_ops = {}
            self.limit_shown = False
            if snap == 4:
                self.operation = advanced.Extrusion(s,ui.copy_rows.value(),None,path=path)
                self.smart_ops[None] = self.operation
                self.extrude_path = list(self.operation.path)
                p = self.origin or s.points[self.operation.path[0]]
                self.smart_drag = SmartAxisDrag(view,p,s.surface.size)
            else:
                axis = snap-1 if snap in (1,2,3) else None
                self.operation = advanced.Extrusion(s,ui.copy_rows.value(),axis,path=path)
                self.extrude_path = list(self.operation.path)
                if axis is not None:
                    p = self.origin or s.points[self.operation.path[0]]
                    self.axis_drag = AxisDrag(view,p,s.surface.size,axis)
        elif self.action == 'section':
            session = ui.begin_ring()
            self.ring_has_active = bool(session.ring_count)
            method = ui.method.currentIndex()
            if self.origin is None and not (self.ring_has_active and method != 5):
                raise Problem('project')
        elif self.origin is None:
            raise Problem('project')

    def select_edit(self,view,xy):
        ui,s = self.ui,self.ui.sketch
        op = ui.stage
        op.trail = None
        op.error = None
        remove = self.ctrl and self.right
        if ui.advanced_tool=='auto_relax':
            key = region_at(s,view,xy,self.node,self.line)
            chosen = {key} if key else set()
        else:
            box = distance2(xy,self.anchor)>=16
            if box:
                x0,x1 = sorted((xy[0],self.anchor[0]))
                y0,y1 = sorted((xy[1],self.anchor[1]))
                chosen = set()
                ids = s.visible()[0]
                for i in ids:
                    p = op.point(i)
                    pos = view.project(p)
                    if (pos and x0<=pos[0]<=x1 and y0<=pos[1]<=y1 and
                            (ui.through.isChecked() or view.visible(p))):
                        chosen.add(i)
            else:
                node = self.node
                chosen = {node} if node is not None else set(self.line or ())
            line = self.line if not box and self.node is None else None
            dlg = getattr(ui, 'group_dialog', None)
            if dlg is not None:
                try:
                    op.target_pick(dlg.side,chosen,line,self.ctrl,box,ui.advanced_tool,remove)
                except Problem as exc:
                    op.result = None
                    ui.apply_edit.setEnabled(False)
                    ui.edit_status.setText(ui.t(exc.args[0]))
                    ui.refresh_group_dialog()
                    ui.paint()
                    return
                ui.update_edit()
                return
            if ui.advanced_tool=='join_weld':
                try:
                    op.weld_pick(chosen,line,self.ctrl,box,remove)
                except Problem as exc:
                    op.result = None
                    ui.apply_edit.setEnabled(False)
                    ui.edit_status.setText(ui.t(exc.args[0]))
                    ui.paint()
                    return
                ui.update_edit()
                return
            chosen -= op.first
        if remove:
            op.second.difference_update(chosen)
        elif self.ctrl:
            op.second.update(chosen)
        else:
            op.second = chosen
        ui.update_edit()

    def drag_bridge(self,view,xy):
        ui,s = self.ui,self.ui.sketch
        op = ui.stage
        p = view.hit(xy)
        if p is None:
            op.result = None
            op.error = None
            ui.apply_edit.setEnabled(False)
            ui.edit_status.setText(ui.t('project'))
            ui.paint()
            return
        if len(self.trail)==1 and distance2(xy,self.anchor)<16:
            return
        if length(sub(p,self.trail[-1]))>s.surface.size*1.e-6:
            self.trail.append(p)
        if len(self.trail)<2:
            return
        op.first,op.second = self.source,self.destination
        op.trail = list(self.trail)
        if not self.destination:
            node,line = pick(s,ui.preview,view,xy)
            if node is not None or line:
                edges = advanced.free_edges(s)
                graph = advanced.adjacency(edges)
                if not line and node in graph:
                    line = min((edge(node,i) for i in graph[node]),
                               key=lambda e:distance2(view.project(s.points[e[0]]) or xy,
                                                      view.project(s.points[e[1]]) or xy))
                if line and line in edges and not self.source.intersection(line):
                    # Snap to a whole loose chain/ring, or one sampled boundary edge.
                    group = set(line)
                    if self.loop_source or not any(line in r.guides for r in s.regions.values()):
                        todo = list(group)
                        while todo:
                            neighbors = graph[todo.pop()]
                            if len(neighbors)>2:
                                group = set(line)
                                break
                            todo.extend(neighbors-group)
                            group.update(neighbors)
                    op.second = group
        ui.update_edit()

    def advanced_preview(self,view,xy):
        ui,s = self.ui,self.ui.sketch
        smart = self.action=='extrude' and getattr(self,'smart_drag',None) is not None
        if smart:
            chosen = self.smart_drag.pick(self.anchor, xy, self.smart_axis)
            if chosen != self.smart_axis:
                self.smart_axis = chosen
                self.axis_drag = self.smart_drag.axes.get(chosen)
                self.limit_shown = False
                if chosen not in self.smart_ops:
                    self.smart_ops[chosen] = advanced.Extrusion(
                        s, ui.copy_rows.value(), chosen, path=self.extrude_path)
                self.operation = self.smart_ops[chosen]
        locked = self.action=='extrude' and self.axis_drag is not None
        hit = None if locked else view.hit(xy)
        if self.action == 'section':
            method = ui.method.currentIndex()
            session = ui.ring_session
            # With an active ring in non-manual modes, dragging >= 4px extrudes
            # straight from the active rim; clicking (< 4px) places a new ring
            # and auto-connects it to the active rim.
            if self.ring_has_active and method != 5:
                if distance2(xy, self.anchor) >= 16:
                    self.ring_extruding = True
                    active = session.active_draft
                    if self.ring_extrude_op is None:
                        guide = active.ring_guide
                        axis = guide.axis if guide else None
                        rows = ui.ring_rows.value()
                        self.ring_extrude_op = advanced.Extrusion(active, rows, axis)
                        self.ring_axis_drag = None
                        self.limit_shown = False
                        if axis is not None:
                            origin = self.origin or active.points[self.ring_extrude_op.path[0]]
                            try:
                                self.ring_axis_drag = AxisDrag(view, origin, active.surface.size, axis)
                            except Problem:
                                self.ring_axis_drag = None
                    op = self.ring_extrude_op
                    axis_drag = self.ring_axis_drag
                    if axis_drag is not None:
                        delta = axis_drag.offset(self.anchor, xy)
                        if delta is None:
                            return [], None
                    else:
                        delta = drag_offset(view, active, op.path, self.anchor, self.origin, xy, view.hit(xy))
                    draft = op.build(active, delta)
                    region = draft.regions['A%d' % draft.serial]
                    anchors = op.anchors
                    marks = set(anchors)
                    groups = [(YELLOW, list(trace(region.grid)),
                               [draft.points[i] for i in draft.nodes if draft.points[i] not in marks])]
                    if axis_drag is not None:
                        if op.limited:
                            delta = mul(axis_drag.direction, op.last_valid[0])
                            if not self.limit_shown:
                                ui.log('ring_limit')
                        self.limit_shown = op.limited
                        groups.append(axis_drag.line(delta))
                    if anchors:
                        groups.append((RING_ANCHOR, [], anchors))
                    self.ring_last_offset = delta
                    return groups, ('extrude', draft, op, delta)
                if hit is None:
                    raise Problem('project')
                groups, loop = self.section_preview(hit)
                if not loop:
                    raise Problem('no_section')
                connected, payload = self.ring_connect_preview(loop)
                if not payload:
                    raise Problem('no_section')
                return connected, ('connect', loop, payload)
            axis = None
            if method == 5:
                if distance2(xy,self.anchor) < 16 or hit is None:
                    raise Problem('manual_drag')
                axis = sub(hit,self.origin)
            groups,loop = self.section_preview(self.origin if axis else hit,axis)
            if not loop:
                raise Problem('no_section')
            if self.ring_has_active:
                connected, payload = self.ring_connect_preview(loop)
                if not payload:
                    raise Problem('no_section')
                if axis:
                    connected = connected + [(CLOSE,[[self.origin,hit]],[hit])]
                return connected, ('connect', loop, payload)
            if axis:
                groups.append((CLOSE,[[self.origin,hit]],[hit]))
            return groups, ('first', loop)
        if distance2(xy,self.anchor) < 16:
            return [],None
        if locked:
            delta = self.axis_drag.offset(self.anchor,xy)
            if delta is None:
                return [],None
        else:
            delta = drag_offset(view,s,self.operation.path,self.anchor,self.origin,xy,hit)
        if self.action == 'extrude':
            draft = self.operation.build(s,delta)
            region = draft.regions['A%d' % draft.serial]
            anchors = self.operation.anchors
            marks = set(anchors)
            groups = [(YELLOW,list(trace(region.grid)),[draft.points[i] for i in draft.nodes
                                                        if draft.points[i] not in marks])]
            if locked:
                if self.operation.limited:
                    delta = mul(self.axis_drag.direction,self.operation.last_valid[0])
                    if not self.limit_shown:
                        ui.log('ring_limit')
                self.limit_shown = self.operation.limited
                groups.append(self.axis_drag.line(delta))
            self.last_extrude_offset = delta
            if anchors:
                groups.append((RING_ANCHOR,[],anchors))
            sources = [(src, draft.points[new_id])
                       for src, new_id in sorted(getattr(self.operation, 'last_copied', {}).items())]
            max_world = 0.45 * max(length(delta), s.surface.size * 1.e-4)
            self.extrude_snaps = match_near_nodes(
                s, ui.preview, view, sources, exclude=set(self.operation.path),
                allow_target=lambda i: not any((r.locked or not r.visible)
                                               for r in s.regions.values() if i in r.nodes),
                max_world=max_world)
            if self.extrude_snaps:
                groups.append((CLOSE, [], [s.points[t] for _, t in self.extrude_snaps]))
            return groups,draft
        self.pending_extend_target = None
        pts,target = self.operation.preview(s,delta)
        start = s.points[self.operation.start]
        groups = [(YELLOW,[[start]+pts],pts)] if pts else []
        if target is not None:
            marker = [self.operation.paths[target]] if isinstance(target,tuple) else []
            groups.append((CLOSE,marker,[pts[-1]]))
        elif pts:
            step = self.operation.unit / max(1, len(self.operation.path) - 1)
            max_world = max(0.45, self.operation.snap) * step
            matches = match_near_nodes(
                s, ui.preview, view, [('extend_end', pts[-1])],
                exclude=set(self.operation.path),
                allow_target=lambda i: not any((r.locked or not r.visible)
                                               for r in s.regions.values() if i in r.nodes),
                max_world=max_world)
            if matches:
                self.pending_extend_target = matches[0][1]
                groups.append((CLOSE, [], [s.points[self.pending_extend_target]]))
        return groups,(pts,target)

    def update_advanced(self,view,xy,commit=False):
        ui = self.ui
        if self.action in ('edit_select','bridge'):
            if self.action=='bridge':
                self.drag_bridge(view,xy)
            elif commit:
                self.select_edit(view,xy)
            elif ui.advanced_tool!='auto_relax' and distance2(xy,self.anchor)>=16:
                ui.box(view,self.anchor,xy)
            if commit:
                self.mode = None
            return
        try:
            groups,data = self.advanced_preview(view,xy)
        except Problem:
            if commit:
                raise
            p = view.hit(xy)
            groups = [(PINK,[],[p])] if p is not None else []
        ui.preview.extra = groups
        ui.host.draw(ui.preview.base+groups)
        if not commit:
            return
        if data is None:
            ui.cancel_gesture()
            return
        if self.action == 'section':
            session = ui.begin_ring()
            kind = data[0]
            if kind == 'first':
                session.place_first(data[1])
            elif kind == 'extrude':
                _, draft, op, delta = data
                session.push_extrude(draft, op, delta, ui.ring_rows.value())
            else:
                _, loop, payload = data
                draft, res, ids, key = payload
                session.push_connect(draft, res, ids, key, loop, ui.ring_rows.value())
                if res.transitions:
                    ui.log('transition_preview', res.transitions[0][1], res.transitions[0][2], res.rows)
            self.mode = None
            self.ring_extruding = False
            self.ring_extrude_op = None
            self.ring_axis_drag = None
            ui.update_ring_ui()
            ui.update_status()
            ui.paint()
            return
        elif self.action == 'extend':
            pts,target = data
            near_target = getattr(self, 'pending_extend_target', None)
            self.pending_extend_target = None
            if target is None and near_target is not None:
                owners = self.operation.owners.get(near_target)
                if owners:
                    if ui.confirm_join(owners, near_target):
                        target = near_target
                        pts = list(pts[:-1]) + [ui.sketch.points[near_target]]
                elif ui.confirm_weld_batch([('extend_end', near_target)], 'extend'):
                    target = near_target
                    pts = list(pts[:-1]) + [ui.sketch.points[near_target]]
            elif target is not None:
                owners = self.operation.owners.get(target)
                if owners:
                    accepted = ui.confirm_join(owners, target)
                elif isinstance(target, int):
                    accepted = ui.confirm_weld_batch([('extend_end', target)], 'extend')
                else:
                    accepted = True
                if not accepted:
                    target = None
                    if pts:
                        prev = ui.sketch.points[self.operation.start] if len(pts) == 1 else pts[-2]
                        gap = length(sub(pts[-1], prev))
                        if gap > ui.sketch.surface.size * 1.e-5:
                            pull = min(0.1, max(ui.sketch.surface.size * 1.e-3 / gap, 0.05))
                            pts = list(pts[:-1]) + [ui.sketch.surface.closest(mix(pts[-1], prev, pull))]
            draft = self.operation.build(ui.sketch, pts, target)
            ui.last_extrude = None
        else:
            draft = data
            snaps = list(getattr(self, 'extrude_snaps', ()))
            self.extrude_snaps = []
            snaps_map = None
            if snaps:
                if ui.confirm_weld_batch([('extrude_pt', t) for _, t in snaps], 'extrude'):
                    snaps_map = dict(snaps)
                    draft = self.operation.build(ui.sketch, self.last_extrude_offset, snaps=snaps_map)
            region_key = 'A%d' % draft.serial
            source_copy = clone(ui.sketch)
            if getattr(self, 'extrude_path', None):
                path_ids = list(self.extrude_path)
                source_copy.selection_kind = 'guide'
                source_copy.nodes = set(path_ids)
                source_copy.lines = advanced.links(path_ids)
            ui.last_extrude = {
                'source': source_copy,
                'axis': self.operation.axis,
                'offset': getattr(self,'last_extrude_offset',None),
                'region': region_key,
                'grid': draft.regions[region_key].grid,
                'rows': self.operation.rows,
                'snaps': snaps_map,
            }
            ui._keep_extrude = True
        draft.continuation = self.action
        ui.sketch = draft
        ui.preview = Preview(draft)
        self.mode = None
        if self.action == 'section' and ui.auto_copy.isChecked():
            ui.handoff_ring()
        ui.refresh()

    def endpoint(self, view, xy):
        ui = self.ui
        return target(ui.sketch,ui.preview,view,xy,ui.snap_nodes.isChecked(),
                      ui.snap_edges.isChecked(),self.stroke)

    def vertex_hint(self, view, xy):
        node,line,p = self.endpoint(view,xy)
        if p is None:
            return []
        if node is not None or line:
            return [Mark(FOCUS,[self.ui.preview.guides[line]] if line else [],[p],
                         dot_radius=DOT_LARGE,line_width=1.)]
        return [Mark(AMBER,[],[p],dot_radius=DOT_SMALL)]

    def begin_brush(self, tool, view, xy, ctrl):
        s = self.ui.sketch
        self.stroke = None
        self.mode = 'brush'
        if tool == 'vertex':
            start = self.endpoint(view,xy)
            if start[2] is not None:
                self.stroke = VertexStroke(s,start,self.ui.vertex_step.value(),self.ui.fill.isChecked())
                self.ui.paint(start[2])
        else:
            p = view.hit(xy)
            if p is not None:
                radius,power,reverse = self.ui.brush_options(tool)
                self.stroke = Stroke(s,tool,p,radius,power,reverse != ctrl,view.visible)
                self.path_xy = xy
                self.stroke.move(p,view.visible)
                self.ui.paint(p)
        if self.stroke is None:
            self.mode = None

    def sweep(self, view, xy):
        a = self.path_xy
        if a == xy:
            return
        self.path_xy = xy
        # Hit-test the intervening surface as well. A miss cuts the stroke
        # so it cannot paint a chord through the background.
        steps = max(1,int(ceil(max(abs(xy[0]-a[0]),abs(xy[1]-a[1]))/5)))
        for i in range(1,steps+1):
            pos = tuple(int(round(u+(v-u)*i/steps)) for u,v in zip(a,xy))
            p = view.hit(pos)
            self.stroke.move(p,view.visible)

    def repeat(self, view):
        if self.mode == 'brush' and self.stroke.tool in ('relax','density','push'):
            self.stroke.hold(view.visible)
            self.ui.paint(self.stroke.last)

    def finish_vertex(self, view, xy):
        stroke,s = self.stroke,self.ui.sketch
        if self.ui.snap_nodes.isChecked() and len(s.chain) > 3:
            # A stroke can return to an earlier sample as well as the start.
            # Ignore the recent tail while it is still inside the snap halo.
            left = False
            for i in reversed(s.chain[1:]):
                pos = view.project(s.points[i])
                if not pos or distance2(pos,xy) >= 81.:
                    left = True
                elif left and i not in s.chain[-3:]:
                    stroke.snap_nodes.add(i)
        end = self.endpoint(view,xy)
        node = end[0]
        if node is not None and (node != stroke.start or len(s.chain) >= 3):
            if not self.ui.confirm_weld(None,node):
                # Declining must not snap to an incident edge instead.
                end = None,None,view.hit(xy)
        self.ui.added(stroke.finish(end))

    def drag_weld_matches(self, view, xy):
        if not self.initial:
            return []
        s = self.ui.sketch
        p = view.hit(xy)
        if p is None:
            return []
        offset = sub(p, self.origin or self.hit)
        proposed = {i: s.surface.closest(add(q, offset)) for i, q in self.initial.items()}
        sources = [(i, proposed[i]) for i in sorted(self.initial)]
        return match_near_nodes(
            s, self.ui.preview, view, sources, exclude=set(self.initial),
            can_pair=lambda src, tgt: s.can_weld(src, tgt))

    def weld_drag(self, view, xy):
        matches = self.drag_weld_matches(view, xy)
        if not matches:
            return False
        self.ui.preview.extra = []
        s = self.ui.sketch
        if len(matches) == 1:
            if not self.ui.confirm_weld(matches[0][0], matches[0][1]):
                return False
        elif not self.ui.confirm_weld_batch(matches, 'drag'):
            return False
        s.weld_many(matches)
        return True

    def press(self, view, xy, ctrl, shift, alt, right, double=False, middle=False):
        s = self.ui.sketch
        self.mode = None
        self.pick_only = False
        self.double = double
        self.right = right
        self.ctrl = ctrl
        self.extrude_path = None
        finished = getattr(self,'finished_at',None)
        self.finished_at = None
        if double and not ctrl and finished is not None and distance2(finished,xy)<25:
            return
        self.invalid = None
        hot = getattr(self.ui,'held',None)
        active = getattr(self.ui,'active_tool',None)
        if active:
            if right and not (ctrl and active in advanced.EDIT_TOOLS):
                if active == 'section':
                    self.ui.commit_ring()
                else:
                    self.ui.cancel_edit()
            elif active in advanced.EDIT_TOOLS and not alt and not double and not middle:
                self.begin_advanced(view,xy,ctrl,shift,active,right)
            elif not right and not alt and not double and not middle:
                self.begin_advanced(view,xy,ctrl,shift,active,False)
            return
        if middle:
            if hot == 'extrude' and not right and not alt and not double:
                angle = self.ui.loop_angle_value() if hasattr(self.ui, 'loop_angle_value') else 45.
                if s.selection_kind == 'guide' and s.continuation == 'extrude':
                    line, _ = free_edge_target(s, self.ui.preview, view, xy)
                    if line and line not in s.lines:
                        path = extrude_edge_path(s, [line], True, angle)
                    elif s.lines:
                        path = extrude_edge_path(s, s.lines, True, angle)
                    elif line:
                        path = extrude_edge_path(s, [line], True, angle)
                    else:
                        raise Problem('one_rim')
                elif s.selection_kind == 'guide' and s.lines:
                    path = extrude_edge_path(s, s.lines, True, angle)
                elif s.selection_kind == 'guide' and s.nodes:
                    base_path = advanced.front(s)
                    path = extrude_edge_path(s, advanced.links(base_path), True, angle)
                else:
                    line, _ = free_edge_target(s, self.ui.preview, view, xy)
                    if not line:
                        raise Problem('one_rim')
                    path = extrude_edge_path(s, [line], True, angle)
                self.ui.box_cache = None
                self.begin_advanced(view, xy, ctrl, True, 'extrude', False, path=path)
            return
        if right:
            if shift and not alt and not ctrl:
                if self.ui.tool in ('density','push'):
                    self.ui.box_cache = None
                    self.begin_brush(self.ui.tool,view,xy,True)
            elif ctrl and not alt and not shift and not s.chain:
                self.ui.box_cache = None
                self.anchor = xy
                self.node,self.line,self.hit = target(s,self.ui.preview,view,xy)
                self.ref = face_index(s,self.ui.preview,view).pick(view,xy) if (self.node is None and not self.line) else None
                self.mode = 'ctrl_deselect'
            elif s.continuation:
                s.clear_continuation()
                self.ui.paint()
            elif s.chain:
                self.ui.finish()
            return
        if double and not ctrl:
            return
        if double and (shift or alt or hot):
            return
        if hot in ('extend','extrude'):
            path = None
            if hot == 'extrude':
                if s.selection_kind == 'guide' and s.continuation == 'extrude':
                    line, _ = free_edge_target(s, self.ui.preview, view, xy)
                    if line and line not in s.lines:
                        path = list(line)
                elif s.selection_kind == 'guide' and (s.lines or s.nodes):
                    pass
                else:
                    line, _ = free_edge_target(s, self.ui.preview, view, xy)
                    if not line:
                        raise Problem('one_rim')
                    path = list(line)
            elif s.selection_kind!='guide':
                raise Problem('reference')
            self.ui.box_cache = None
            self.begin_advanced(view,xy,ctrl,True,hot,False,path=path)
            return
        if shift and not alt:
            self.ui.box_cache = None
            if self.ui.tool=='vertex' and s.selection_kind!='guide':
                s.clear_selection()
            self.begin_brush(self.ui.tool,view,xy,False)
            return
        node, line, self.hit = target(s, self.ui.preview, view, xy)
        if alt:
            self.anchor, self.node, self.line = xy, node, line
            self.mode = 'alt_pending'
            return
        if ctrl:
            self.anchor, self.node, self.line = xy, node, line
            self.ref = face_index(s,self.ui.preview,view).pick(view,xy) if (node is None and not line) else None
            ids = {node} if node is not None else set(line or ())
            if ids and s.selection_kind=='guide':
                nodes,lines = s.selection()
                selected = nodes.union(i for e in lines for i in e)
                if ids <= selected:
                    ids = selected
                else:
                    ids = set()
            else:
                ids = set()
            self.initial = {i:s.points[i] for i in ids}
            self.origin = view.hit(xy) if ids else None
            self.last_hit = self.origin or self.hit
            self.last_xy = xy
            self.last_drag = None
            self.mode = 'ctrl_pending'
            return
        if not s.chain and s.selection_kind!='guide':
            ref = face_index(s,self.ui.preview,view).pick(view,xy)
            if ref and ref in s.active_faces():
                self.mode = 'face_pending'
                self.node,self.line = node,line
                self.anchor,self.origin = xy,view.hit(xy)
                return
        ids = {node} if node is not None else set(line or ())
        if ids and s.selection_kind=='guide':
            nodes,lines = s.selection()
            selected = nodes.union(i for e in lines for i in e)
            if ids <= selected:
                ids = selected
        self.anchor, self.node, self.line = xy, node, line
        self.initial = {i:s.points[i] for i in ids}
        self.origin = view.hit(xy) if ids else None
        self.last_hit = self.origin or self.hit
        self.last_xy = xy
        self.last_drag = None
        self.mode = 'pending'

    def move(self, view, xy):
        if self.mode == 'alt_pending':
            if distance2(xy,self.anchor)>=16:
                self.mode = None
            return
        if self.mode in ('face_pending','face_drag'):
            if self.mode=='face_pending' and distance2(xy,self.anchor)<16:
                return
            self.mode = 'face_drag'
            self.ui.box_cache = None
            hit = view.hit(xy)
            if self.origin is None or hit is None:
                self.invalid = 'project'
                return
            draft = clone(self.ui.pending.sketch)
            try:
                draft.move_faces(sub(hit,self.origin))
            except Problem as exc:
                self.invalid = exc.args[0]
                return
            self.invalid = None
            self.ui.sketch,self.ui.preview = draft,Preview(draft)
            self.ui.paint()
            return
        if self.mode == 'advanced':
            return self.update_advanced(view,xy)
        if self.mode == 'ctrl_pending':
            dist2 = distance2(xy,self.anchor)
            if self.initial and dist2 >= 36:
                self.mode = 'drag'
                self.ui.box_cache = None
            elif not self.initial and dist2 >= 16:
                self.mode = 'ctrl_box'
                self.ui.box_cache = None
        if self.mode == 'ctrl_deselect' and distance2(xy,self.anchor) >= 16:
            self.mode = 'ctrl_unbox'
        if self.mode == 'pending':
            dist2 = distance2(xy, self.anchor)
            if self.initial and dist2 >= 36:
                self.ui.box_cache = None
                self.mode = 'drag'
                if self.ui.sketch.selection_kind!='guide':
                    self.ui.sketch.clear_selection()
            elif not self.initial and self.node is None and not self.line and dist2 >= 16:
                self.ui.box_cache = None
                self.mode = 'box'
        if self.mode == 'brush' and self.stroke.tool != 'vertex':
            if self.path_xy != xy:
                self.sweep(view,xy)
                self.ui.paint(self.stroke.last)
        elif self.mode in ('drag', 'brush'):
            p = view.hit(xy)
            if p is not None:
                s = self.ui.sketch
                if self.mode == 'drag':
                    self.last_drag = xy
                    # Ignore sudden ray jumps onto a distant/opposite surface during
                    # a small screen-space move (e.g. grazing a cylinder silhouette).
                    if (self.last_hit is not None and distance2(xy, self.last_xy) <= 256
                            and length(sub(p, self.last_hit)) > s.surface.size * .35):
                        return
                    offset = sub(p, self.origin or self.hit)
                    try:
                        s.move_many({i:s.surface.closest(add(q, offset)) for i,q in self.initial.items()})
                    except Problem as exc:
                        reason = exc.args[0]
                        if self.invalid != reason:
                            self.invalid = reason
                            self.ui.log(*exc.args)
                        extra = [(PINK, [], [s.points[i] for i in self.initial if i in s.points])]
                        matches = self.drag_weld_matches(view, xy)
                        if matches:
                            extra.append((CLOSE, [], [s.points[t] for _, t in matches]))
                        if hasattr(self.ui, 'host'):
                            self.ui.preview.extra = extra
                            self.ui.safe(self.ui.host.draw, self.ui.preview.base+extra)
                        return
                    self.last_hit = p
                    self.last_xy = xy
                    self.invalid = None
                    matches = self.drag_weld_matches(view, xy)
                    self.ui.paint()
                    if matches and hasattr(self.ui, 'host'):
                        extra = [(CLOSE, [], [s.points[t] for _, t in matches])]
                        self.ui.preview.extra = extra
                        self.ui.safe(self.ui.host.draw, self.ui.preview.base+extra)
                else:
                    self.stroke.move(p)
                    self.ui.paint(p)
        elif self.mode in ('box','ctrl_box','ctrl_unbox'):
            self.ui.box(view, self.anchor, xy)

    def release(self, view, xy):
        if self.mode == 'alt_pending':
            self.mode = None
            if distance2(xy,self.anchor)<16 and (self.node is not None or self.line):
                self.ui.box_cache = None
                s = self.ui.sketch
                if s.selection_kind!='guide':
                    s.clear_selection()
                elif s.continuation:
                    s.clear_continuation()
                s.erase([self.node] if self.node is not None else [],
                        [self.line] if self.line else [])
                self.ui.refresh()
            return
        if self.mode in ('face_pending','face_drag'):
            if self.mode=='face_pending':
                self.mode = None
                return
            self.move(view,xy)
            self.mode = None
            if self.invalid:
                self.ui.cancel_gesture()
                raise Problem(self.invalid)
            self.ui.refresh()
            return
        if self.mode == 'advanced':
            return self.update_advanced(view,xy,True)
        if self.mode == 'ctrl_pending' and xy != self.anchor:
            self.move(view,xy)
        if self.mode in ('ctrl_pending','ctrl_box'):
            mode, self.mode = self.mode, None
            if mode == 'ctrl_box':
                self.ui.box(None)
            self.ui.box_cache = None
            s = self.ui.sketch
            if mode == 'ctrl_box':
                nodes,lines,faces = box_collect(s,self.ui.preview,view,self.anchor,xy,self.ui.through.isChecked())
                if len(s.chain)==1:
                    s.end_stroke()
                if s.selection_kind=='face':
                    s.select_faces(s.faces|faces)
                elif s.selection_kind=='region':
                    s.selected.update(k for k,_ in faces)
                else:
                    if s.continuation:
                        s.clear_continuation()
                    if s.lines and not s.nodes:
                        s.lines.update(lines)
                    else:
                        s.nodes.update(nodes)
                        s.lines.update(lines)
            else:
                if len(s.chain)==1:
                    s.end_stroke()
                if self.node is not None:
                    if s.selection_kind!='guide':
                        s.clear_selection()
                    elif s.continuation:
                        s.clear_continuation()
                    s.nodes.add(self.node)
                elif self.line:
                    if s.selection_kind!='guide':
                        s.clear_selection()
                    elif s.continuation:
                        s.clear_continuation()
                    if self.double:
                        angle = self.ui.loop_angle_value() if hasattr(self.ui, 'loop_angle_value') else 45.
                        s.lines.update(edge_chain(s,self.line,angle))
                    else:
                        s.lines.add(self.line)
                elif self.ref:
                    if self.double:
                        key = self.ref[0]
                        prev = getattr(self,'prev_ctrl_face',None)
                        self.prev_ctrl_face = None
                        order = list(getattr(self.ui,'region_order',[]))
                        if prev and prev[0]==self.ref and prev[1]=='region':
                            keys = set(prev[2])|{key}
                            order = [k for k in prev[3] if k in keys]
                            if key not in order:
                                order.append(key)
                            s.select_regions(keys)
                        elif s.selection_kind!='region':
                            s.select_regions({key})
                            order = [key]
                        else:
                            s.selected.add(key)
                            order = [k for k in order if k in s.selected]
                            if key not in order:
                                order.append(key)
                        self.ui.region_order = order
                        self.ui.select_latest_region(key)
                    else:
                        self.prev_ctrl_face = (
                            self.ref, s.selection_kind, set(s.selected),
                            list(getattr(self.ui,'region_order',[])))
                        if s.selection_kind!='face':
                            s.select_faces({self.ref})
                        else:
                            s.faces.add(self.ref)
                        self.ui.select_latest_region(None)
            self.ui.refresh()
            return
        if self.mode == 'ctrl_deselect' and xy != self.anchor:
            self.move(view,xy)
        if self.mode in ('ctrl_deselect','ctrl_unbox'):
            mode, self.mode = self.mode, None
            if mode == 'ctrl_unbox':
                self.ui.box(None)
            self.ui.box_cache = None
            s = self.ui.sketch
            if mode == 'ctrl_unbox':
                nodes,lines,faces = box_collect(s,self.ui.preview,view,self.anchor,xy,self.ui.through.isChecked())
                if s.selection_kind=='face':
                    s.faces.difference_update(faces)
                    if not s.faces:
                        s.selection_kind = 'guide'
                elif s.selection_kind=='region':
                    s.selected.difference_update({k for k,_ in faces})
                    if not s.selected:
                        s.selection_kind = 'guide'
                else:
                    s.nodes.difference_update(nodes)
                    s.lines.difference_update(lines)
            else:
                if s.selection_kind=='guide':
                    if self.node is not None:
                        s.nodes.discard(self.node)
                    elif self.line:
                        if self.double:
                            angle = self.ui.loop_angle_value() if hasattr(self.ui, 'loop_angle_value') else 45.
                            s.lines.difference_update(edge_chain(s,self.line,angle))
                        else:
                            s.lines.discard(self.line)
                elif s.selection_kind=='face':
                    if self.double and self.ref:
                        s.faces = {(k,i) for k,i in s.faces if k!=self.ref[0]}
                    elif self.ref:
                        s.faces.discard(self.ref)
                    if not s.faces:
                        s.selection_kind = 'guide'
                elif s.selection_kind=='region':
                    if self.ref:
                        s.selected.discard(self.ref[0])
                        self.ui.region_order = [k for k in getattr(self.ui,'region_order',[]) if k in s.selected]
                        if not s.selected:
                            s.selection_kind = 'guide'
                            self.ui.select_latest_region(None)
                        else:
                            self.ui.select_latest_region(self.ui.region_order[-1] if self.ui.region_order else None)
            self.ui.refresh()
            return
        if ((self.mode == 'drag' and xy != self.last_drag) or
                (self.mode == 'pending' and (self.initial or xy!=self.anchor))):
            self.move(view,xy)
        mode, self.mode = self.mode, None
        s = self.ui.sketch
        if mode == 'drag':
            try:
                if self.weld_drag(view,xy):
                    self.ui.refresh()
                    return
            except Exception:
                self.ui.cancel_gesture()
                raise
            pending = {e for r in s.regions.values() if not r.grid for e in r.guides}
            if any(i in self.initial for e in self.ui.preview.bad-pending for i in e):
                self.invalid = 'crossing'
            if self.invalid:
                self.ui.cancel_gesture()
                raise Problem(self.invalid)
            self.ui.refresh()
            return
        if mode == 'brush':
            if self.stroke.tool == 'vertex':
                self.finish_vertex(view,xy)
            else:
                self.sweep(view,xy)
                lost = self.stroke.finish(view.visible)
                if lost:
                    self.ui.log('brush_rebuilt',', '.join(lost))
            self.ui.refresh()
            return
        if mode not in ('pending', 'box'):
            return
        if mode == 'box':
            self.ui.box(None)
            nodes,lines,faces = box_collect(s,self.ui.preview,view,self.anchor,xy,self.ui.through.isChecked())
            if len(s.chain) == 1:
                s.end_stroke()
            regions = {k for k,_ in faces}
            items = [(k,v) for k,v in (('node',nodes),('line',lines),('face',faces),('region',regions)) if v]
            if items:
                self.ui.box_cache = {'items':items,'index':0}
                self.ui.apply_box_choice(self.ui.box_cache)
            else:
                self.ui.box_cache = None
                s.clear_selection()
            self.ui.refresh()
            return
        self.ui.box_cache = None
        if not s.chain and self.line:
            if s.selection_kind!='guide':
                s.clear_selection()
            elif s.continuation:
                s.clear_continuation()
            pos = split_position(s,self.line,self.hit,view,self.anchor)
            node = joins.insert_handle(s,self.line,pos)
            s.clear_selection()
            s.nodes.add(node)
            s.append(node=node)
        else:
            has_selection = bool(
                s.nodes or s.lines or
                (s.selection_kind=='face' and s.faces) or
                (s.selection_kind=='region' and s.selected))
            if not s.chain and self.node is None and not self.line and has_selection:
                s.clear_selection()
                self.ui.refresh()
                return
            if s.selection_kind!='guide':
                s.clear_selection()
            elif s.continuation:
                s.clear_continuation()
            node, line = self.node, self.line
            if node is not None:
                if not guide_edit(self.ui,'append',node=node):
                    return
            elif line:
                if not guide_edit(self.ui,'connect_edge',line,self.hit):
                    return
            elif self.hit is not None:
                s.append(self.hit)
            elif not s.chain:
                s.clear_selection()
            s.nodes.clear()
            s.lines.clear()
            if s.chain and (node is not None or line or self.hit is not None):
                s.nodes.add(s.chain[-1])
            if not s.chain:
                self.finished_at = xy
        self.ui.refresh()
