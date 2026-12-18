# -*- coding: utf-8 -*-
from __future__ import division
from collections import defaultdict, OrderedDict

from .geometry import Problem, build, edge, pairs, Grid, sub, length
from .network import enclosed, guide_paths, crossings
from .history import clone


def boundary(loop):
    return set(edge(a, b) for a, b in pairs(loop))


class Region(object):
    def __init__(self, key, loop, grid):
        self.key = self.name = key
        self.visible = True
        self.locked = False
        self.loop = loop
        self.grid = grid


class Sketch(object):
    """Only committed guide edges live in edges. The open chain is transient."""
    def __init__(self, surface, settings=(8, False, 35)):
        self.surface, self.settings = surface, settings
        self.points, self.edges = {}, set()
        self.chain, self.fresh = [], set()
        self.regions = OrderedDict()
        self.selected, self.nodes, self.lines = set(), set(), set()
        self.serial = self.point_id = 0
        self._paths = {}

    def new_point(self, p):
        self.point_id += 1
        self.points[self.point_id] = p
        return self.point_id

    def append(self, p=None, node=None):
        if node is None:
            node = self.new_point(p)
            self.fresh.add(node)
        elif self.chain:
            if node == self.chain[-1]:
                return
            if node == self.chain[0] and len(self.chain) >= 3:
                return self.finish()
            if edge(self.chain[-1], node) not in self.edges:
                return self._complete(self.chain+[node])
            if node in self.chain:
                return
        self.chain.append(node)

    def back(self):
        if self.chain:
            node = self.chain.pop()
            if node in self.fresh:
                self.fresh.remove(node)
                del self.points[node]
                self.nodes.discard(node)
            self.lines.intersection_update(self.all_edges())

    def cancel(self):
        while self.chain:
            self.back()

    def all_edges(self):
        return self.edges.union(edge(a,b) for a,b in zip(self.chain, self.chain[1:]))

    def visible(self):
        ids, lines = set(self.points), self.all_edges()
        hidden, shown = set(), set()
        for r in self.regions.values():
            (shown if r.visible else hidden).update(boundary(r.loop))
        exclude = hidden-shown
        lines -= exclude
        ids.difference_update(i for e in exclude for i in e)
        ids.update(i for e in lines for i in e)
        ids.update(self.chain)
        return ids, lines

    def _add(self, loop, grid):
        self.serial += 1
        r = Region('A%d' % self.serial, loop, grid)
        self.regions[r.key] = r
        self.edges.update(boundary(loop))
        return r

    def meshes(self, loops, replacing=(), points=None, settings=None):
        """Build affected grids together. Read shared edges from untouched grids first."""
        data = self.points if points is None else points
        needed = set(e for loop in loops for e in boundary(loop))
        known, result = {}, []

        def remember(loop, grid):
            for (a,b), rim in zip(pairs(loop),grid.rims):
                if edge(a,b) in needed and (a,b) not in known:
                    path = [grid.vertices[i] for i in rim]
                    known[a,b], known[b,a] = path, path[::-1]

        omitted = set(replacing)
        for r in self.regions.values():
            if r not in omitted:
                remember(r.loop,r.grid)
        for loop in loops:
            shared = {}
            for a,b in pairs(loop):
                if (a,b) in known:
                    shared[data[a],data[b]] = known[a,b]
                    shared[data[b],data[a]] = known[b,a]
            grid = build([data[i] for i in loop], self.surface, settings or self.settings, shared)
            remember(loop,grid)
            result.append(grid)
        return result

    def finish(self):
        if len(self.chain) >= 3:
            return self._complete(self.chain+[self.chain[0]])
        if len(self.chain) == 2:
            stroke = {edge(*self.chain)}-self.edges
            if stroke and crossings(self.paths(self.visible()[1]), self.surface.size, stroke):
                raise Problem('crossing')
        self.edges = self.all_edges()
        self._end()

    def _end(self):
        self.chain, self.fresh = [], set()
        self.nodes.clear()
        self.lines.clear()

    def paths(self, lines):
        self._paths = guide_paths(self.surface, self.points, lines, self._paths)
        return self._paths

    def _complete(self, route):
        stroke = [edge(a,b) for a,b in zip(route, route[1:])]
        fresh = [e for e in stroke if e not in self.edges]
        outlines = {frozenset(boundary(r.loop)): r for r in self.regions.values()}
        explicit = route[0] == route[-1]
        if not fresh and explicit:
            if frozenset(stroke) in outlines:
                raise Problem('duplicate')
            loops = [route[:-1]]
        else:
            visible = self.visible()[1].union(stroke)
            if crossings(self.paths(visible), self.surface.size, set(fresh)):
                raise Problem('crossing')
            loops = enclosed(self.points, visible, self.surface, fresh[-1]) if fresh else []
            loops = [loop for loop in loops if frozenset(boundary(loop)) not in outlines]
            if explicit and not loops:
                raise Problem('outline')
        # A new chord inside an existing face replaces it with the two children.
        # No other face, including a previously deleted outline, is regenerated.
        parent = None
        if len(loops) == 2:
            parent = outlines.get(frozenset(boundary(loops[0]) ^ boundary(loops[1])))
            if parent and parent.locked:
                raise Problem('locked')
        grids = self.meshes(loops, [parent])
        self.edges.update(stroke)
        result = None
        if parent:
            parent.loop, parent.grid = loops.pop(0), grids.pop(0)
        for loop, grid in zip(loops, grids):
            result = self._add(loop, grid)
        if result:
            self.selected = {result.key}
        self._end()
        return result

    def connect_edge(self, line, p):
        # Split, connect and remesh on an isolated draft. A failed last
        # segment must not leave a split edge or a partial history step.
        draft = clone(self)
        draft._paths = self._paths
        node = draft.split(line, p)
        if self.chain and self.chain[-1] in line:
            result = None
        else:
            result = draft.append(node=node)
        self.__dict__.update(draft.__dict__)
        return result

    def chosen(self, locked=False):
        group = [r for r in self.regions.values() if r.key in self.selected]
        if not group:
            raise Problem('select')
        if not locked and any(r.locked for r in group):
            raise Problem('locked')
        return group

    def check(self, nodes, lines):
        for r in self.regions.values():
            if r.locked and (nodes.intersection(r.loop) or lines.intersection(boundary(r.loop))):
                raise Problem('locked')

    def move(self, node, p):
        self.move_many({node:p})

    def move_many(self, updates):
        ids = set(updates)
        self.check(ids, set())
        points = self.points.copy()
        points.update(updates)
        targets = [r for r in self.regions.values() if ids.intersection(r.loop)]
        grids = self.meshes([r.loop for r in targets], targets, points)
        self.points = points
        for r, grid in zip(targets,grids):
            r.grid = grid

    def split(self, line, p):
        self.check(set(), {line})
        node = self.point_id+1

        def insert(loop, wrap):
            result = []
            for j, i in enumerate(loop):
                if (j or wrap) and edge(loop[j-1], i) == line:
                    result.append(node)
                result.append(i)
            return result

        data = self.points.copy()
        data[node] = p
        targets = [r for r in self.regions.values() if line in boundary(r.loop)]
        loops = [insert(r.loop,True) for r in targets]
        grids = self.meshes(loops,targets,data)
        self.new_point(p)
        if line in self.edges:
            self.edges.remove(line)
            self.edges.update(edge(i, node) for i in line)
        else:
            self.fresh.add(node)
        self.chain = insert(self.chain, False)
        self.lines.discard(line)
        for r, loop, grid in zip(targets,loops,grids):
            r.loop, r.grid = loop, grid
        return node

    def erase(self, nodes, lines):
        nodes, lines = set(nodes), set(lines)
        if not nodes and not lines:
            return
        self.check(nodes, lines)
        edges = self.all_edges()-lines
        points = self.points.copy()
        removed = set()
        for i in nodes:
            neighbors = [b if a == i else a for a,b in edges if i in (a,b)]
            edges = {e for e in edges if i not in e}
            if len(neighbors) == 2:
                edges.add(edge(*neighbors))
            else:
                removed.add(i)
            points.pop(i, None)
        changes = []
        for r in self.regions.values():
            if not (nodes.intersection(r.loop) or lines.intersection(boundary(r.loop))):
                continue
            loop = [i for i in r.loop if i not in nodes]
            if len(loop) < 3 or removed.intersection(r.loop) or not boundary(loop) <= edges:
                changes.append((r, None))
            else:
                changes.append((r, loop))
        grids = iter(self.meshes([loop for r,loop in changes if loop], [r for r,loop in changes], points))
        self.points, self.edges = points, edges
        self.chain, self.fresh = [], set()
        self.nodes.clear()
        self.lines.clear()
        for r, loop in changes:
            if loop is None:
                del self.regions[r.key]
                self.selected.discard(r.key)
            else:
                r.loop, r.grid = loop, next(grids)

    def rebuild(self, settings=None):
        targets = self.chosen() if settings is None else [
            r for r in self.regions.values() if not r.locked]
        grids = self.meshes([r.loop for r in targets],targets,settings=settings)
        if settings is not None:
            self.settings = settings
        for r, grid in zip(targets,grids):
            r.grid = grid

    def relax(self, center, percent, strength, visible):
        radius = self.surface.size*percent/100
        counts = defaultdict(int)
        for r in self.regions.values():
            for e in boundary(r.loop):
                counts[e] += 1
        changes = []
        for r in self.regions.values():
            if r.visible and not r.locked:
                pinned = {i for e,rim in zip(pairs(r.loop),r.grid.rims)
                          if counts[edge(*e)] > 1 for i in rim}
                changes.append((r,r.grid.relax(self.surface,center,radius,strength,visible,pinned)))
        for r, grid in changes:
            r.grid = grid

    def remove(self):
        for r in self.chosen():
            del self.regions[r.key]
        self.selected.clear()

    def mirror(self, axis):
        center = self.surface.center[axis]

        def reflect(p):
            v = list(p)
            v[axis] = 2*center-v[axis]
            return self.surface.closest(tuple(v))

        copies = []
        coordinates = {}
        for r in self.chosen(locked=True):
            for i in r.loop:
                coordinates[i] = reflect(self.points[i])
            grid = Grid([reflect(v) for v in r.grid.vertices], [f[::-1] for f in r.grid.faces])
            rims = r.grid.rims
            grid.rims = [rim[::-1] for rim in rims[-2::-1]+rims[-1:]]
            grid.validate()
            copies.append((r.loop[::-1], grid))
        mapping = {}
        for i, p in coordinates.items():
            mapping[i] = i if length(sub(p, self.points[i])) < self.surface.size*1e-7 else self.new_point(p)
        result = [self._add([mapping[i] for i in loop], grid) for loop, grid in copies]
        self.selected = {r.key for r in result}
        return result

    def merge(self):
        group = self.chosen()
        if len(group) < 2:
            raise Problem('adjacent')
        # Cancel shared edges. Exactly one simple outer loop must remain.
        counts = defaultdict(int)
        for r in group:
            for e in boundary(r.loop):
                counts[e] += 1
        graph = defaultdict(set)
        inside = set()
        for e, n in counts.items():
            if n > 2:
                raise Problem('adjacent')
            if n == 2:
                inside.add(e)
            else:
                a, b = e
                graph[a].add(b)
                graph[b].add(a)
        if not inside or not graph or any(len(v) != 2 for v in graph.values()):
            raise Problem('adjacent')
        loop = [min(graph)]
        prev = None
        while True:
            nxt = min(graph[loop[-1]]-{prev})
            if nxt == loop[0]:
                break
            prev = loop[-1]
            loop.append(nxt)
        if len(loop) != len(graph):
            raise Problem('adjacent')
        grid = self.meshes([loop],group)[0]
        keep = group[0]
        for other in self.regions.values():
            if other not in group:
                inside -= boundary(other.loop)
        self.edges -= inside
        self.lines -= inside
        keep.loop, keep.grid = loop, grid
        for r in group[1:]:
            del self.regions[r.key]
        self.selected = {keep.key}
        return keep

    def output(self):
        vertices, faces = [], []
        for r in self.regions.values():
            if r.visible:
                start = len(vertices)
                vertices.extend(r.grid.vertices)
                faces.extend(tuple(i+start for i in f) for f in r.grid.faces)
        if not faces:
            raise Problem('empty')
        return vertices, faces
