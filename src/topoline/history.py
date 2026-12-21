# -*- coding: utf-8 -*-
"""Short-lived edit history. A surface and unchanged grids are shared by snapshots."""
from collections import deque
from copy import copy
from .geometry import Problem


def clone(sketch):
    if sketch is None:
        return None
    other = copy(sketch)
    other._paths = {}
    for name in ('points', 'edges', 'chain', 'fresh', 'nodes', 'lines', 'selected', 'faces'):
        setattr(other, name, copy(getattr(sketch, name)))
    other.regions = sketch.regions.copy()
    for key, region in sketch.regions.items():
        # Loops and grids are replaced on edit, never changed in place.
        other.regions[key] = copy(region)
    return other


def same(a, b):
    if a is None or b is None:
        return a is b
    for name in ('surface', 'settings', 'points', 'edges', 'chain', 'fresh',
                 'nodes', 'lines', 'selected', 'faces', 'selection_kind', 'welded', 'welded_edges', 'continuation', 'ring_guide'):
        if getattr(a, name) != getattr(b, name):
            return False
    if list(a.regions) != list(b.regions):
        return False
    return all(vars(r) == vars(b.regions[k]) for k, r in a.regions.items())


class Frame(object):
    def __init__(self, sketch, params):
        self.sketch = clone(sketch)
        self.params = params

    def restore(self):
        if self.sketch and not self.sketch.surface.valid():
            raise Problem('lost')
        return clone(self.sketch), self.params


class History(object):
    def __init__(self):
        self.past, self.future = deque(), deque()
        self.cost = 0

    def push(self, before, after, command=None):
        a, b = before.sketch, after.sketch
        if command is None and before.params == after.params and same(a, b):
            return False
        cost = 1
        if a is not None:
            old = set(r.grid for r in b.regions.values()) if b else set()
            cost += len(a.points)+len(a.edges)
            cost += sum(len(r.grid.vertices)*4 for r in a.regions.values() if r.grid and r.grid not in old)
            if not b or a.surface is not b.surface:
                cost += 300000
        self.future.clear()
        self.past.append((before, after, command, cost))
        self.cost += cost
        while len(self.past) > 1 and (len(self.past) > 100 or self.cost > 500000):
            self.cost -= self.past.popleft()[3]
        return True

    def step(self, redo):
        source, dest = (self.future, self.past) if redo else (self.past, self.future)
        if not source:
            return None
        before, after, command, cost = source[-1]
        state = (after if redo else before).restore()
        if command is not None:
            if redo:
                command.redo()
            else:
                command.undo()
        dest.append(source.pop())
        self.cost += cost if redo else -cost
        return state
