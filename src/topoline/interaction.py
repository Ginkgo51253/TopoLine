# -*- coding: utf-8 -*-
from __future__ import division
from math import cos, sin, pi
from collections import defaultdict
from itertools import chain
from .network import drape, crossings, bounds, overlaps
from .geometry import sub, add, mul, unit, cross, mix, pairs, orient, edge, Problem
from .model import boundary

TEAL = (49, 214, 188)
BLUE = (105, 192, 255)
AMBER = (255, 166, 57)
WHITE = (255, 247, 205)
CORAL = (255, 112, 84)
PINK = (255, 56, 150)
YELLOW = (255, 226, 62)
CLOSE = (140, 255, 96)
FOCUS = (255, 255, 245)
LARGE = (PINK, YELLOW, CLOSE, FOCUS)
GRAY = (153, 162, 179)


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
        self.base, self.extra = [], []
        self.stamp = None
        self.nodes, self.points, self.bad, self.boxes = set(), {}, set(), {}

    def groups(self):
        s = self.s
        cache, groups, closed = {}, [], set()
        for r in s.regions.values():
            if not r.visible:
                continue
            closed.update(boundary(r.loop))
            k = (r.grid, r.grid.version)
            if k not in self.wires:
                cache[k] = [drape(s.surface, path) for path in trace(r.grid)]
            else:
                cache[k] = self.wires[k]
            color = BLUE if r.key in s.selected else (GRAY if r.locked else TEAL)
            groups.append((color, cache[k], []))
        nodes, lines = s.visible()
        guides = s.paths(lines)
        if nodes != self.nodes or guides != self.guides or self.points != s.points:
            self.stamp = None
            self.boxes = {e: bounds(path) for e, path in guides.items()}
            self.bad = crossings(guides, s.surface.size)
            self.nodes, self.guides, self.points = nodes, guides, s.points.copy()
        self.wires = cache
        active = s.nodes.union(s.chain[-1:])
        by_color = defaultdict(list)
        for e, path in guides.items():
            color = PINK if e in self.bad else WHITE if e in s.lines else CORAL if e in closed else AMBER
            by_color[color].append(path)
        for color in (AMBER, CORAL, WHITE, PINK):
            dots = [s.points[i] for i in nodes if (i in active) == (color == WHITE)] if color in (AMBER,WHITE) else []
            if by_color[color] or dots:
                groups.append((color, by_color[color], dots))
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

    def hover(self, view, xy, ctrl, shift, alt, radius):
        s = self.s
        if shift:
            p = view.hit(xy)
            return [(FOCUS, [ring(s.surface, p, radius)], [])] if p is not None else []
        node, line, p = target(s, self, view, xy)
        if alt:
            return [(PINK, [], [p])] if node is not None else []
        marker = [self.guides[line]] if line else []
        if ctrl or not s.chain:
            return [(FOCUS, marker, [p])] if node is not None or line else []
        start = s.chain[-1]
        if p is None or start == node:
            return []
        route = drape(s.surface, (s.points[start], p))
        end = line[0] if line else node
        closing = end is not None and self.reaches(start, end)
        color = CLOSE if closing else YELLOW
        if (node is not None and edge(start,node) in self.guides) or (line and start in line):
            return [(FOCUS, marker, [p])]
        key = (start, node if node is not None else -1)
        box = bounds(route)
        candidates = {e:path for e,path in self.guides.items() if e != line and
                      overlaps(box, self.boxes[e], s.surface.size*1.e-5)}
        candidates[key] = route
        if (any(edge(a,b) in self.bad for a,b in zip(s.chain,s.chain[1:])) or
                crossings(candidates, s.surface.size, {key})):
            color = PINK
        return [(color, [route]+marker, [p])]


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


def target(sketch, preview, view, xy):
    stamp = view.stamp() if hasattr(view,'stamp') else None
    if stamp is None or stamp != preview.stamp:
        preview.screen = Screen(sketch,preview,view)
        preview.stamp = stamp
    screen = preview.screen
    best, node = 81., None
    for i,pos in screen.nearby(xy,screen.nodes):
        d = distance2(xy,pos)
        if d < best and view.visible(sketch.points[i]):
            best, node = d, i
    if node is not None:
        return node, None, sketch.points[node]
    best, line, snapped = 36., None, None
    for e,p,q,a,b in chain(screen.nearby(xy,screen.segments), screen.long):
        d,t = nearest(xy,a,b)
        if d < best:
            hit = sketch.surface.closest(mix(p,q,t))
            if view.visible(hit):
                best, line, snapped = d,e,hit
    return None, line, snapped if line else view.hit(xy)


def pick(sketch, preview, view, xy):
    return target(sketch, preview, view, xy)[:2]


def region_at(sketch, view, xy, node, line):
    for r in reversed(list(sketch.regions.values())):
        if not r.visible:
            continue
        if node in r.loop or line in boundary(r.loop):
            return r.key
        if node is not None or line:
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


class Gesture(object):
    def __init__(self, ui):
        self.ui = ui
        self.mode = None

    def press(self, view, xy, ctrl, shift, alt, right):
        s = self.ui.sketch
        self.mode = None
        self.invalid = None
        if right:
            self.ui.finish()
            return
        if shift:
            self.mode = 'brush'
            self.move(view, xy)
            return
        node, line, self.hit = target(s, self.ui.preview, view, xy)
        if alt:
            if node is not None:
                s.erase([node], [])
                self.ui.refresh()
            return
        if ctrl and (node is not None or line):
            if node is not None:
                s.nodes.symmetric_difference_update([node])
            else:
                s.lines.symmetric_difference_update([line])
            self.ui.paint()
            return
        self.anchor, self.node, self.line, self.ctrl = xy, node, line, ctrl
        self.origin = view.hit(xy) if node is not None or line else None
        self.mode = 'pending'

    def move(self, view, xy):
        if self.mode == 'pending' and distance2(xy, self.anchor) >= 16:
            if self.node is not None or self.line:
                s = self.ui.sketch
                ids = {self.node} if self.node is not None else set(self.line)
                if self.node in s.nodes or self.line in s.lines:
                    ids.update(s.nodes)
                    ids.update(i for e in s.lines for i in e)
                self.initial = {i:s.points[i] for i in ids}
                self.mode = 'drag'
            else:
                self.mode = 'box'
        if self.mode in ('drag', 'brush'):
            p = view.hit(xy)
            if p is not None:
                s = self.ui.sketch
                if self.mode == 'drag':
                    offset = sub(p, self.origin or self.hit)
                    try:
                        s.move_many({i:s.surface.closest(add(q, offset)) for i,q in self.initial.items()})
                    except Problem as exc:
                        self.invalid = exc.args[0]
                        return
                    self.invalid = None
                    self.ui.paint()
                else:
                    s.relax(p, self.ui.radius.value(), self.ui.power.value(), view.visible)
                    self.ui.paint(p)
        elif self.mode == 'box':
            self.ui.box(view, self.anchor, xy)

    def release(self, view, xy):
        mode, self.mode = self.mode, None
        s = self.ui.sketch
        if mode == 'drag':
            if any(i in self.initial for e in self.ui.preview.bad for i in e):
                self.invalid = 'crossing'
            if self.invalid:
                self.ui.cancel_gesture()
                raise Problem(self.invalid)
            self.ui.refresh()
            return
        if mode == 'brush':
            self.ui.refresh()
            return
        if mode not in ('pending', 'box'):
            return
        if mode == 'box':
            if not self.ctrl:
                s.nodes.clear()
                s.lines.clear()
            self.ui.box(None)
            x0, x1 = sorted((xy[0], self.anchor[0]))
            y0, y1 = sorted((xy[1], self.anchor[1]))
            inside = set()
            nodes, lines = s.visible()
            for i in nodes:
                p = s.points[i]
                q = view.project(p)
                if q and x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and view.visible(p):
                    inside.add(i)
            s.nodes.update(inside)
            s.lines.update(e for e in lines if set(e) <= inside)
        elif not self.ctrl:
            node, line = self.node, self.line
            if self.ui.tabs.currentIndex() == 1 and not s.chain:
                key = region_at(s, view, xy, node, line)
                if key:
                    s.selected = {key}
            elif node is not None:
                self.ui.added(s.append(node=node))
            elif line:
                self.ui.added(s.connect_edge(line, self.hit))
            elif self.hit is not None:
                s.append(self.hit)
            s.nodes.clear()
            s.lines.clear()
        self.ui.refresh()
