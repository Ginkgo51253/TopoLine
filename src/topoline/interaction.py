# -*- coding: utf-8 -*-
from __future__ import division
from math import ceil
from .geometry import sub, length, mix, pairs, orient
from .model import boundary

TEAL = (49, 214, 188)
BLUE = (105, 192, 255)
AMBER = (255, 166, 57)
WHITE = (255, 247, 205)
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


def drape(surface, path):
    result = [path[0]]
    for a, b in zip(path, path[1:]):
        steps = max(1, int(ceil(length(sub(a,b))*64/surface.size)))
        result.extend(surface.closest(mix(a, b, j/steps)) for j in range(1, steps))
        result.append(b)
    return result


class Preview(object):
    def __init__(self, sketch):
        self.s = sketch
        self.wires = {}
        self.guides = {}

    def groups(self):
        s = self.s
        cache, guides, groups = {}, {}, []
        for r in s.regions.values():
            if not r.visible:
                continue
            k = (r.grid, r.grid.version)
            if k not in self.wires:
                cache[k] = [drape(s.surface, path) for path in trace(r.grid)]
            else:
                cache[k] = self.wires[k]
            color = BLUE if r.key in s.selected else (GRAY if r.locked else TEAL)
            groups.append((color, cache[k], []))
        nodes, lines = s.visible()
        for e in lines:
            a, b = (s.points[i] for i in e)
            old = self.guides.get(e)
            guides[e] = old if old and old[0] == a and old[-1] == b else drape(s.surface, (a, b))
        self.guides, self.wires = guides, cache
        active = s.nodes.union(s.chain[-1:])
        for chosen, color in ((False, AMBER), (True, WHITE)):
            paths = [path for e, path in guides.items() if (e in s.lines) == chosen]
            dots = [s.points[i] for i in nodes if (i in active) == chosen]
            if paths or dots:
                groups.append((color, paths, dots))
        return groups


def distance2(a, b):
    return (a[0]-b[0])**2+(a[1]-b[1])**2


def nearest(xy, a, b):
    u, v = b[0]-a[0], b[1]-a[1]
    t = ((xy[0]-a[0])*u+(xy[1]-a[1])*v)/(u*u+v*v or 1)
    t = max(0., min(1., t))
    return distance2(xy, (a[0]+u*t, a[1]+v*t)), t


def pick(sketch, preview, view, xy):
    best, node = 81., None
    for i in sketch.visible()[0]:
        p = sketch.points[i]
        pos = view.project(p)
        if pos and distance2(xy, pos) < best and view.visible(p):
            best, node = distance2(xy, pos), i
    if node is not None:
        return node, None
    best, line = 36., None
    for e, path in preview.guides.items():
        a = view.project(path[0])
        for i, p in enumerate(path[1:]):
            b = view.project(p)
            if a and b:
                d, t = nearest(xy, a, b)
                if d < best and view.visible(sketch.surface.closest(mix(path[i], p, t))):
                    best, line = d, e
            a = b
    return None, line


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
        if right:
            self.ui.finish()
            return
        if shift:
            self.mode = 'brush'
            self.move(view, xy)
            return
        node, line = pick(s, self.ui.preview, view, xy)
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
        self.mode = 'pending'

    def move(self, view, xy):
        if self.mode == 'pending' and distance2(xy, self.anchor) >= 16:
            if self.node is not None:
                self.mode = 'drag'
            elif not self.line:
                self.mode = 'box'
        if self.mode in ('drag', 'brush'):
            p = view.hit(xy)
            if p is not None:
                s = self.ui.sketch
                if self.mode == 'drag':
                    s.move(self.node, p)
                else:
                    s.relax(p, self.ui.radius.value(), self.ui.power.value(), view.visible)
                self.ui.paint()
        elif self.mode == 'box':
            self.ui.box(view, self.anchor, xy)

    def release(self, view, xy):
        mode, self.mode = self.mode, None
        s = self.ui.sketch
        if mode == 'drag':
            self.ui.refresh()
            return
        if mode not in ('pending', 'box'):
            return
        if not self.ctrl:
            s.nodes.clear()
            s.lines.clear()
        if mode == 'box':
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
            key = region_at(s, view, xy, node, line) if not s.chain else None
            p = view.hit(xy)
            if key:
                s.selected = {key}
            if key and (self.ui.tabs.currentIndex() == 1 or (not node and not line)):
                pass
            elif node is not None:
                self.ui.added(s.append(node=node))
            elif line and p is not None:
                s.split(line, p)
            elif p is not None:
                s.append(p)
        self.ui.refresh()
