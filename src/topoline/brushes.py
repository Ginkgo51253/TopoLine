# -*- coding: utf-8 -*-
"""Brush strokes on the sketch only. The panel owns the undo snapshot."""
from __future__ import division
from collections import defaultdict
from math import ceil
from .geometry import (Problem, add, edge, falloff, length, mean, mix, mul,
                       rim_edges, sub)
from .network import crossings, guide

TOOLS = ('relax', 'density', 'grab', 'push', 'vertex')
ZERO = (0., 0., 0.)


def weights(points, center, radius, visible, fixed):
    for i,p in points:
        if i not in fixed:
            w = falloff(p, center, radius)
            if w and visible(p):
                yield i, w


def radial(surface, points, affected, center, factor):
    return {i:surface.closest(mix(points[i],center,factor*w)) for i,w in affected}


def warp(surface, region, before, after):
    """Interpolate guide displacement, not absolute positions, on the old mesh."""
    g = region.grid
    fixed = {i:ZERO for i in g.pinned}
    runs = list(zip(rim_edges(region.loops),g.rims))+list(g.seams.items())
    for (a,b),rim in runs:
        # Use the same arithmetic on both sides of a shared edge.
        if a > b:
            a,b,rim = b,a,rim[::-1]
        u,v = sub(after[a],before[a]),sub(after[b],before[b])
        for j,i in enumerate(rim):
            if j == 0 or j == len(rim)-1:
                node = a if not j else b
                fixed[i] = sub(after[node],g.vertices[i])
            elif i not in g.pinned:
                fixed[i] = mix(u,v,j/(len(rim)-1))
    # Propagate offsets in rings, then smooth only the displacement field.
    delta = fixed.copy()
    front = set(fixed)
    while front:
        front = {j for i in front for j in g.neighbors.get(i,()) if j not in delta}
        layer = {i:mean([delta[j] for j in g.neighbors[i] if j in delta]) for i in front}
        delta.update(layer)
    interior = set(delta)-set(fixed)
    for _ in range(6):
        delta.update({i:mean([delta[j] for j in g.neighbors[i]]) for i in interior})
    updates = {i:surface.closest(add(g.vertices[i],d)) for i,d in delta.items() if d != ZERO}
    warped = g.displaced(updates)
    if warped is not g:
        # The version also marks manual mesh edits for merge warnings.
        # Moving guides alone should not create a manual-edit warning.
        warped.version = g.version
    return warped


def commit_push(sketch, original):
    """Rebuild only unfilled or invalid patches after the last mouse sample."""
    moved = {i for i,p in original.items() if sketch.points[i] != p}
    if not moved:
        return []
    lines = sketch.visible()[1]
    affected = {e for e in lines if moved.intersection(e)}
    if affected and crossings(sketch.paths(lines),sketch.surface.size,affected):
        raise Problem('crossing')
    rebuild, lost = [], []
    for r in sketch.regions.values():
        if not moved.intersection(r.nodes):
            continue
        if r.grid:
            try:
                r.grid = warp(sketch.surface,r,original,sketch.points)
                continue
            except Problem as exc:
                if exc.args[0] != 'fold' or r.grid.adaptive:
                    raise
                if r.grid.version:
                    lost.append(r.key)
        rebuild.append((r,r.parts))
    if rebuild:
        sketch._update(rebuild)
    return lost


class BrushGrid(object):
    """Index movable vertices for this stroke. Re-bin after each accepted dab."""
    def __init__(self, region, pinned, radius):
        self.region, self.radius = region, radius
        self.cells = defaultdict(set)
        for i,p in enumerate(region.grid.vertices):
            if i not in pinned:
                self.cells[self.cell(p)].add(i)
        self.incident = None

    def cell(self, p):
        return tuple(int(x//self.radius) for x in p)

    def nearby(self, center):
        a,b,c = self.cell(center)
        for x in range(a-1,a+2):
            for y in range(b-1,b+2):
                for z in range(c-1,c+2):
                    for i in self.cells.get((x,y,z),()):
                        yield i, self.region.grid.vertices[i]

    def apply(self, surface, tool, center, amount, offset, visible):
        grid = self.region.grid
        deltas = {}
        for i,w in weights(self.nearby(center),center,self.radius,visible,()):
            p = grid.vertices[i]
            if tool == 'grab':
                delta = offset
            elif tool == 'relax':
                delta = sub(grid.neighbor_mean(i),p)
            else:
                delta = sub(center,p)
            if delta != ZERO:
                deltas[i] = mul(delta,w*amount)
        if not deltas:
            return
        faces = None
        if len(grid.faces) > 256:
            if self.incident is None:
                self.incident = defaultdict(list)
                for face in grid.faces:
                    for i in face:
                        self.incident[i].append(face)
            faces = {face for i in deltas for face in self.incident[i]}
        # A fold at the end of a long sweep must not erase the valid earlier dabs.
        for scale in (1.,.5,.25,.125,.0625):
            updates = {i:surface.closest(add(grid.vertices[i],mul(d,scale))) for i,d in deltas.items()}
            try:
                changed = grid.displaced(updates,faces)
            except Problem as exc:
                if exc.args[0] != 'fold':
                    raise
                continue
            for i in updates:
                old,new = self.cell(grid.vertices[i]),self.cell(changed.vertices[i])
                if old != new:
                    self.cells[old].remove(i)
                    self.cells[new].add(i)
            self.region.grid = changed
            break


class Stroke(object):
    def __init__(self, sketch, tool, origin, percent, strength, reverse, visible):
        self.s, self.tool, self.origin = sketch, tool, origin
        self.percent, self.strength = percent, strength
        self.radius = sketch.surface.size*percent/100
        self.factor = strength*(-1 if reverse and tool in ('density','push') else 1)
        self.spacing = self.radius*.25
        self.travel = 0.
        self.last = None
        if tool == 'push':
            self.original = sketch.points.copy()
            self.fixed = {i for r in sketch.regions.values() if r.locked or not r.visible
                          for i in r.nodes}
        else:
            self.targets = [BrushGrid(r,pinned,self.radius) for r,pinned in sketch.brush_grids()]

    def dab(self, center, visible, scale, offset=ZERO):
        s = self.s
        if self.tool == 'push':
            hits = weights(s.points.items(),center,self.radius,visible,self.fixed)
            s.points.update(radial(s.surface,s.points,hits,center,-self.factor*scale))
        else:
            for grid in self.targets:
                grid.apply(s.surface,self.tool,center,self.factor*scale,offset,visible)

    def move(self, center, visible):
        start, self.last = self.last, center
        if center is None:
            self.travel = 0.
            return
        if center == start or not self.strength:
            return
        if start is None:
            if self.tool != 'grab':
                self.dab(center,visible,1.)
            return
        distance = length(sub(center,start))
        if self.tool == 'grab':
            # Integrate local motion along the path. New vertices enter the
            # footprint, while vertices left behind keep their displacement.
            steps = max(1,int(ceil(distance/self.spacing)))
            previous = start
            for j in range(1,steps+1):
                p = center if j == steps else self.s.surface.closest(mix(start,center,j/steps))
                self.dab(mix(previous,p),visible,1.,sub(p,previous))
                previous = p
            return
        # Arc-length spacing is independent of mouse event frequency.
        at = self.spacing-self.travel
        while distance and at <= distance+self.spacing*1.e-9:
            p = center if at >= distance else self.s.surface.closest(mix(start,center,at/distance))
            self.dab(p,visible,.5)
            at += self.spacing
        self.travel = max(0.,distance+self.spacing-at)

    def hold(self, visible):
        if self.last is not None and self.strength and self.tool != 'grab':
            self.dab(self.last,visible,.5)
            self.travel = 0.

    def finish(self, visible=None):
        if visible and self.last is not None and self.travel > self.spacing*1.e-8:
            self.dab(self.last,visible,.5*self.travel/self.spacing)
        return commit_push(self.s,self.original) if self.tool == 'push' else []


class VertexStroke(object):
    """Carry unused arc length across events. Only the endpoints can snap."""
    tool = 'vertex'

    def __init__(self, sketch, start, spacing, fill):
        self.s, self.fill = sketch, fill
        self.step = spacing*getattr(sketch.surface,'unit_scale',1.)
        if self.step <= 0:
            raise Problem('spacing')
        self.tail = 0.
        node,line,self.last = start
        sketch.end_stroke()
        if line:
            node = sketch.split(line,self.last)
        sketch.append(self.last,node)
        self.start = sketch.chain[0]
        self.snap_nodes = set(sketch.points)
        self.snap_lines = sketch.edges.copy()

    def move(self, p):
        if p == self.last:
            return
        s = self.s
        path = guide(s.surface,self.last,p)
        for a,b in zip(path,path[1:]):
            size = length(sub(b,a))
            if not size:
                continue
            dist = self.step-self.tail
            while dist <= size+self.step*1.e-9:
                if len(s.chain) >= 4096:
                    raise Problem('brush_limit')
                s.append(s.surface.closest(mix(a,b,min(1.,dist/size))))
                dist += self.step
            self.tail = max(0.,size+self.step-dist)
        self.last = p

    def finish(self, end):
        node,line,p = end
        s = self.s
        if p is None:
            p = self.last
        self.move(p)
        # Move only the last automatic sample. Never move a snapped start.
        # At an exact multiple of the spacing the endpoint may reuse a guide ID.
        distance = length(sub(s.points[s.chain[-1]],p))
        if len(s.chain)>1 and (self.tail < (.3-1.e-9)*self.step or distance <= self.step*1.e-9):
            if node is None and not line:
                s.points[s.chain[-1]] = p
                s.end_stroke()
                return
            s.back()
        if line:
            node = s.split(line,p)
        result = None
        if node == self.start and len(s.chain)<3:
            pass
        elif node is not None:
            if self.fill:
                result = s.append(node=node)
            elif node != s.chain[-1]:
                s.edges.add(edge(s.chain[-1],node))
        elif length(sub(s.points[s.chain[-1]],p)) > self.step*1.e-9:
            s.append(p)
        s.end_stroke()
        return result
