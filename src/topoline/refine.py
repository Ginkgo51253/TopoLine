# -*- coding: utf-8 -*-
"""Whole-region smoothing. Compute the safe endpoint once per selection."""
from __future__ import division
from .geometry import Problem, dot, edge, length, mix, rim_edges, sub
from .history import clone


def projected(surface, a, b, t=.5):
    """Reject jumps to the back of a thin shell, even for similarly oriented layers."""
    p = mix(a,b,t)
    q = surface.closest(p)
    eps = surface.size*1.e-7
    if (length(sub(q,p)) > .4*length(sub(a,b))+eps or
            dot(surface.normal(q),surface.normal(a)) < 0 or
            dot(surface.normal(q),surface.normal(b)) < 0):
        raise Problem('project')
    return q


def safe_step(surface,g,targets):
    for attempt in range(7):
        try:
            return g.displaced(targets)
        except Problem as exc:
            if exc.args[0] != 'fold':
                raise
            targets = {i:surface.closest(mix(g.vertices[i],q)) for i,q in targets.items()}
    raise Problem('fold')


class Relaxation(object):
    def __init__(self, s, keys, border=True, creases=True, seams=True):
        if not keys or not set(keys) <= set(s.regions):
            raise Problem('select')
        self.s = s
        self.results = {}
        for key in keys:
            r = s.regions[key]
            if not r.visible or r.locked:
                raise Problem('protected_area')
            if not r.grid:
                raise Problem('pending')
        for key in keys:
            r = s.regions[key]
            g = r.grid
            fixed = set(g.pinned) if creases else set()
            shared = set(e for other in s.regions.values() if other != r for e in other.guides)
            slide = {}
            for e,run in zip(rim_edges(r.loops),g.rims):
                if border or edge(*e) in shared:
                    fixed.update(run)
                else:
                    fixed.update((run[0],run[-1]))
                    for a,i,b in zip(run,run[1:],run[2:]):
                        slide[i] = a,b
            for run in g.seams.values():
                fixed.update(run if seams else (run[0],run[-1]))
            free = sorted(set(g.neighbors)-fixed)
            for _ in range(10):
                changes = {}
                for i in free:
                    p = g.vertices[i]
                    if i in slide:
                        a,b = (g.vertices[k] for k in slide[i])
                        # Travel along the longer incident segment, never cut a corner.
                        u,v = length(sub(a,p)), length(sub(b,p))
                        target = mix(p,a if u>v else b,abs(u-v)/max(u,v,1.e-20)*.5)
                    else:
                        target = g.neighbor_mean(i)
                    if length(sub(p,target)) > s.surface.size*1.e-9:
                        changes[i] = s.surface.closest(mix(p,target,.5))
                if not changes:
                    break
                g = safe_step(s.surface,g,changes)
            self.results[key] = g

    def preview(self, amount):
        if not 0 <= amount <= 100:
            raise Problem('relax_range')
        draft = clone(self.s)
        draft.selected = set(self.results)
        for key,end in self.results.items():
            r = draft.regions[key]
            g = r.grid
            if not amount or end is g:
                continue
            if amount == 100:
                r.grid = end
            else:
                updates = {i:draft.surface.closest(mix(p,q,amount/100))
                           for i,(p,q) in enumerate(zip(g.vertices,end.vertices)) if p != q}
                r.grid = g.displaced(updates)
        return draft
