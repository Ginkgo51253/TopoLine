# -*- coding: utf-8 -*-
from __future__ import division
from collections import defaultdict, OrderedDict

from .geometry import Problem, build, edge, pairs, Grid, sub, length, stitch, rim_edges
from .network import enclosed, guide_paths, crossings, contains, surround
from .history import clone
from .transition import guided
from . import paving
from .faces import FaceEditing


def boundary(loop):
    return set(edge(a, b) for a, b in pairs(loop))


def match_counts(layouts, index, points, settings):
    """Fallback for a ring whose opposite sides requested incompatible counts."""
    spacing,_,_ = settings[:3]
    edges = [set(e for loop in parts for e in boundary(loop)) for parts in layouts]
    connected, guides = {index}, edges[index].copy()
    while True:
        adjacent = {i for i,group in enumerate(edges) if i not in connected and guides & group}
        if not adjacent:
            break
        for i in adjacent:
            guides.update(edges[i])
        connected.update(adjacent)
    # Shared midpoint blocks need even subdivisions. Keep the median edge
    # near the requested length, without changing the setting or other islands.
    lengths = sorted(length(sub(points[a],points[b])) for a,b in guides)
    half = max(1,min(32,int(.5+lengths[len(lengths)//2]/(2*spacing))))
    # A pentagon treated as a quad can force two full guide runs onto
    # one opposite edge. Use midpoint blocks for the coordinated retry.
    return {i:(2*half,True,0) for i in connected}


def _part_components(items):
    """Group (part, rule) entries into edge-connected components."""
    groups = []
    for item in items:
        part, _ = item
        edges = boundary(part)
        merged = [item]
        merged_edges = set(edges)
        for existing, ex_edges in groups[:]:
            if merged_edges & ex_edges:
                merged.extend(existing)
                merged_edges.update(ex_edges)
                groups.remove((existing, ex_edges))
        groups.append((merged, merged_edges))
    return [([p for p, _ in grp], tuple(ru for _, ru in grp)) for grp, _ in groups]


def _extract_subgrid(region, kept_parts):
    """Extract intact part subgrids from a merged region without repaving."""
    g = region.grid
    if g is None or g.cut:
        return None
    runs = {}
    for (a, b), run in zip(rim_edges(region.loops), g.rims):
        runs[edge(a, b)] = tuple(run) if a < b else tuple(run[::-1])
    for e, run in g.seams.items():
        runs[e] = tuple(run)
    kept_sets = {frozenset(boundary(p)) for p in kept_parts}
    if not all(e in runs for s in kept_sets for e in s):
        return None
    barriers = set()
    edge_guides = defaultdict(set)
    for ge, run in runs.items():
        for u, v in zip(run, run[1:]):
            me = edge(u, v)
            barriers.add(me)
            edge_guides[me].add(ge)
    face_adj = defaultdict(list)
    edge_owners = defaultdict(list)
    for fi, face in enumerate(g.faces):
        for u, v in pairs(face):
            me = edge(u, v)
            edge_owners[me].append(fi)
    for me, owners in edge_owners.items():
        if me not in barriers and len(owners) == 2:
            a, b = owners
            face_adj[a].append(b)
            face_adj[b].append(a)
    seen = set()
    matched_faces = []
    matched_sets = set()
    for fi in range(len(g.faces)):
        if fi in seen:
            continue
        comp = []
        todo = [fi]
        seen.add(fi)
        comp_guides = set()
        while todo:
            cur = todo.pop()
            comp.append(cur)
            for u, v in pairs(g.faces[cur]):
                me = edge(u, v)
                if me in edge_guides:
                    comp_guides.update(edge_guides[me])
            for nb in face_adj.get(cur, ()):
                if nb not in seen:
                    seen.add(nb)
                    todo.append(nb)
        key = frozenset(comp_guides)
        if key in kept_sets:
            matched_sets.add(key)
            matched_faces.extend(comp)
    if matched_sets != kept_sets or not matched_faces:
        return None
    kept_guides = set().union(*kept_sets)
    used_verts = set()
    for fi in matched_faces:
        used_verts.update(g.faces[fi])
    for ge in kept_guides:
        used_verts.update(runs[ge])
    remap = {old: idx for idx, old in enumerate(sorted(used_verts))}
    vertices = [g.vertices[old] for old in sorted(used_verts)]
    faces = [tuple(remap[v] for v in g.faces[fi]) for fi in matched_faces]
    try:
        sub = Grid(vertices, faces)
        sub.validate()
        outer = list(rim_edges(perimeters(kept_parts)))
        outer_set = {edge(a, b) for a, b in outer}
        sub.rims = [tuple(remap[v] for v in (runs[edge(a, b)] if a < b else runs[edge(a, b)][::-1]))
                    for a, b in outer]
        sub.seams = {ge: tuple(remap[v] for v in runs[ge])
                     for ge in kept_guides - outer_set}
        sub.pinned = {remap[v] for v in g.pinned if v in remap}
        sub.version = g.version
        sub.adaptive = g.adaptive
        return sub
    except Problem:
        return None


def covered_outline(loop, parts, require_overlap=False):
    """Flood across non-boundary guides to look for an exact union of patches."""
    border = boundary(loop)
    owners = defaultdict(set)
    for i,part in enumerate(parts):
        for e in boundary(part):
            owners[e].add(i)
    if not border <= set(owners):
        return False
    # A missing cap can also match its neighbors' perimeter. Only discard
    # an old draft if keeping it would triple-use an edge.
    if require_overlap and not any(len(owners[e]) == 2 for e in border):
        return False
    for start in owners[min(border)]:
        reached, todo, rim = {start}, [start], set()
        while todo:
            edges = boundary(parts[todo.pop()])
            rim.symmetric_difference_update(edges)
            for e in edges-border:
                for i in owners[e]-reached:
                    reached.add(i)
                    todo.append(i)
        if len(reached) > 1 and rim == border:
            return True
    return False


def perimeters(parts):
    """A connected patch can have any number of open rims, including zero."""
    if len(parts) == 1:
        return [parts[0]]
    owners, neighbors = defaultdict(list), defaultdict(set)
    seen = set()
    for i,part in enumerate(parts):
        edges = frozenset(boundary(part))
        if edges in seen or len(edges) != len(part):
            raise Problem('adjacent')
        seen.add(edges)
        for e in edges:
            owners[e].append(i)
    graph = defaultdict(set)
    for (a,b), group in owners.items():
        if len(group) > 2:
            raise Problem('adjacent')
        if len(group) == 2:
            i,j = group
            neighbors[i].add(j)
            neighbors[j].add(i)
        else:
            graph[a].add(b)
            graph[b].add(a)
    todo, connected = [0], {0}
    while todo:
        for nxt in neighbors[todo.pop()]-connected:
            connected.add(nxt)
            todo.append(nxt)
    if len(connected) != len(parts) or any(len(v) != 2 for v in graph.values()):
        raise Problem('adjacent')
    remaining, loops = set(graph), []
    while remaining:
        loop = [min(remaining)]
        prev = None
        while True:
            remaining.remove(loop[-1])
            nxt = min(graph[loop[-1]]-{prev})
            if nxt == loop[0]:
                break
            prev = loop[-1]
            loop.append(nxt)
        loops.append(loop)
    return loops


class Region(object):
    def __init__(self, key, loop, grid, rules=None):
        self.key = self.name = key
        self.visible = True
        self.locked = False
        self.rules = (None,) if rules is None else tuple(rules)
        self.replace([loop], grid)

    def replace(self, parts, grid, issue=None, rules=None):
        if rules is None:
            rules = self.rules if len(parts)==len(self.rules) else self.rules[:1]*len(parts)
        if len(parts)!=len(rules):
            raise Problem('conflict')
        self.loops = perimeters(parts)
        self.rules = tuple(rules)
        self.loop = self.loops[0] if len(self.loops) == 1 else []
        self.parts = parts
        self.guides = set(e for part in parts for e in boundary(part))
        self.nodes = set(i for part in parts for i in part)
        self.grid, self.issue = grid, issue


class Sketch(FaceEditing):
    """Only committed guide edges live in edges. The open chain is transient."""
    def __init__(self, surface, settings=(8, True, 35, paving.FIXED_RIM)):
        self.surface, self.settings = surface, settings
        self.points, self.edges = {}, set()
        self.chain, self.fresh = [], set()
        self.regions = OrderedDict()
        self.selected, self.nodes, self.lines = set(), set(), set()
        self.continuation = None  # Tool owning an automatic rim, never a manual selection.
        self.ring_guide = None
        self.faces, self.selection_kind = set(), 'guide'
        self.serial = self.point_id = 0
        self.welded = frozenset()
        self.welded_edges = frozenset()
        self._paths = {}

    def new_point(self, p):
        self.point_id += 1
        self.points[self.point_id] = p
        return self.point_id

    def append(self, p=None, node=None, transitions=None):
        if node is None:
            node = self.new_point(p)
            self.fresh.add(node)
        elif self.chain:
            if node == self.chain[-1]:
                return
            if node == self.chain[0] and len(self.chain) >= 3:
                return self.finish(transitions)
            if edge(self.chain[-1], node) not in self.edges:
                return self._complete(self.chain+[node],transitions)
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
            (shown if r.visible else hidden).update(r.guides)
        exclude = hidden-shown
        lines -= exclude
        ids.difference_update(i for e in exclude for i in e)
        ids.update(i for e in lines for i in e)
        ids.update(self.chain)
        return ids, lines

    def selection(self, areas=False):
        if not areas:
            return self.nodes,self.lines
        nodes, lines = set(), set()
        for r in self.regions.values():
            if r.visible and r.key in self.selected:
                nodes.update(r.nodes)
                lines.update(r.guides)
        return nodes,lines

    def clear_continuation(self):
        self.ring_guide = None
        if self.continuation:
            self.nodes.clear()
            self.lines.clear()
            self.continuation = None

    def _add(self, loop, grid, issue=None, rules=None):
        self.serial += 1
        rule = (paving.default(self.settings),) if rules is None else tuple(rules)
        r = Region('A%d' % self.serial, loop, grid, rule)
        r.issue = issue
        self.regions[r.key] = r
        self.edges.update(boundary(loop))
        return r

    def meshes(self, layouts, replacing=(), points=None, settings=None, allow_empty=(), overrides=None,
               transitions=None):
        """Build affected grids together. Read shared edges from untouched grids first."""
        data = self.points if points is None else points
        settings = settings or self.settings
        overrides = overrides or {}
        flexible = not settings[1] and any(len(parts)>1 for parts in layouts)
        needed = set(e for parts in layouts for loop in parts for e in boundary(loop))
        known, result = {}, []

        def remember(loops, grid):
            if grid is None:
                return
            for (a,b), rim in zip(rim_edges(loops),grid.rims):
                if edge(a,b) in needed and (a,b) not in known:
                    path = [grid.vertices[i] for i in rim]
                    known[a,b], known[b,a] = path, path[::-1]

        omitted = set(replacing)
        for r in self.regions.values():
            if r not in omitted:
                remember(r.loops,r.grid)
        # Independent outside regions can have incompatible odd counts.
        # Keep compatible samples, but do not propagate a conflicting count
        # back through a coordinated layout on its final retry.
        for index,(count,_,_) in overrides.items():
            for loop in layouts[index]:
                for a,b in pairs(loop):
                    if (a,b) in known and len(known[a,b]) != count+1:
                        del known[a,b],known[b,a]
        for index, parts in enumerate(layouts):
            try:
                grids = []
                for loop in parts:
                    shared = {}
                    for a,b in pairs(loop):
                        if (a,b) in known:
                            shared[data[a],data[b]] = known[a,b]
                            shared[data[b],data[a]] = known[b,a]
                    outline = [data[i] for i in loop]
                    base = settings[:3]
                    proposed = guided(outline,self.surface,base,shared) if transitions is not None else None
                    if proposed:
                        grid,m,n = proposed
                        transitions.append((tuple(loop),m,n))
                    else:
                        grid = build(outline,self.surface,overrides.get(index,settings)[:3],shared)
                    if transitions is not None and any(
                            e in known and len(known[e])!=len(run) for e,run in zip(pairs(loop),grid.rims)):
                        raise Problem('transition_outline')
                    if flexible and index not in overrides:
                        for e,run in zip(pairs(loop),grid.rims):
                            if e in known and len(known[e]) != len(run):
                                raise Problem('seam')
                    remember([loop],grid)
                    grids.append(([loop],grid))
                if len(parts) > 1:
                    grid = stitch(perimeters(parts), grids, self.surface.size)
                result.append((grid, None))
            except Problem as exc:
                if flexible and index not in overrides and exc.args[0] == 'seam':
                    overrides.update(match_counts(layouts,index,data,settings))
                    return self.meshes(layouts,replacing,data,settings,allow_empty,overrides)
                if index not in allow_empty or exc.args[0] not in ('outline','dense','fold','project','seam'):
                    raise
                result.append((None, exc.args[0]))
        return result

    def _inset(self, loop, points, settings, skip=None, allowed=None, inner_rule=None,
               proposed=None):
        """Prepare the surrounding ring and its centre without exposing half an edit."""
        for parent in self.regions.values():
            if parent is skip or not parent.visible or not parent.grid:
                continue
            for outer in parent.parts:
                if not contains(points,outer,loop,self.surface):
                    continue
                if allowed is not None and parent not in allowed:
                    raise Problem('protect_parent',parent.key)
                if parent.locked:
                    raise Problem('locked')
                try:
                    collar = surround(points,outer,loop)
                    parts = [part for part in parent.parts if part is not outer]+collar
                    bridges = set(e for part in collar for e in boundary(part))-boundary(outer)-boundary(loop)
                    lines = {e for e in self.visible()[1] if e[0] in points and e[1] in points}
                    lines.update(bridges | boundary(loop))
                    paths = guide_paths(self.surface,points,lines,self._paths)
                    if crossings(paths,self.surface.size,bridges):
                        raise Problem('inset')
                    current = (proposed or {}).get(parent,parent.rules)
                    inherited = current[parent.parts.index(outer)]
                    rules = [rule for part,rule in zip(parent.parts,current) if part is not outer]
                    rules += [inherited]*len(collar)
                    if skip is None:
                        inner_rule = inherited
                    if (proposed or any(r and r.mode!=paving.AUTO for r in rules)
                            or (inner_rule and inner_rule.mode!=paving.AUTO)):
                        fallback = paving.default(settings or self.settings)
                        grids = paving.plan(self,[[loop],parts],[parent,skip],points,
                                            [[inner_rule or fallback],[r or fallback for r in rules]],perimeters)
                    else:
                        grids = self.meshes([[loop],parts], [parent,skip],points,settings)
                    return grids[0],(parent,parts,grids[1][0],rules,inner_rule)
                except Problem as exc:
                    if proposed:
                        raise
                    if exc.args[0] not in ('inset','fold','outline','dense','project','seam','adjacent'):
                        raise
                    return (None,'inset'),None

    def _apply_collar(self, update):
        parent,parts,grid,rules,_ = update
        parent.replace(parts,grid,rules=rules)
        self.edges.update(parent.guides)

    def _update(self, changes, points=None, settings=None, transitions=None,
                rules=None, coordinate=False, rebuilding=False, keep=False):
        rules = rules or {}
        # A draft can require several drags to untangle. Re-evaluate against
        # the proposed graph, including new edges after splitting a guide.
        waiting = []
        if any(not r.grid for r,parts in changes):
            graph = self.visible()[1]-set(e for r,parts in changes for e in r.guides)
            draft = set()
            for r,parts in changes:
                for part in parts:
                    graph.update(boundary(part))
                    if not r.grid:
                        draft.update(boundary(part))
            data = self.points if points is None else points
            graph = {e for e in graph if e[0] in data and e[1] in data}
            paths = guide_paths(self.surface,data,graph,self._paths)
            bad = crossings(paths,self.surface.size,draft)
            waiting = [(r,parts) for r,parts in changes if not r.grid and
                       any(bad.intersection(boundary(part)) for part in parts)]
            blocked = {r for r,parts in waiting}
            changes = [(r,parts) for r,parts in changes if r not in blocked]
        targets = [r for r,parts in changes]
        pending = {i for i,r in enumerate(targets) if r.grid is None}
        layouts = [parts for r,parts in changes]
        requested = [rules.get(r,r.rules) for r in targets]
        fallback = paving.default(settings or self.settings)
        omitted = set(targets)
        protected = set(e for r in self.regions.values() if r not in omitted and r.grid
                        for e in r.guides) if rebuilding else set()
        preserve = {i for i,r in enumerate(targets) if keep and r.grid and r.grid.adaptive}
        has_rules = bool(rules) or any(
            rule and rule != fallback
            for items in requested for rule in items)
        if (coordinate or preserve or has_rules or
                any(r.guides & protected for r in targets) or
                any(r.grid and r.grid.adaptive for r in targets)):
            resolved = [[rule or fallback for rule in items] for items in requested]
            grids = paving.plan(self,layouts,targets,self.points if points is None else points,
                                resolved,perimeters,coordinate,preserve)
        else:
            grids = self.meshes(layouts,targets,points,settings,pending,transitions=transitions)
        collars = {}
        for i in sorted(pending):
            r,parts = changes[i]
            if grids[i][0] and len(parts) == 1:
                inset = self._inset(parts[0],points if points is not None else self.points,settings,r,
                                    targets if rebuilding else None,requested[i][0],rules)
                if inset:
                    grids[i],update = inset
                    if update and update[0] in collars:
                        grids[i] = None,'inset'
                    elif update:
                        collars[update[0]] = update
        for (r,parts), (grid,issue) in zip(changes,grids):
            r.replace(parts,grid,issue,rules.get(r))
        for r,parts in waiting:
            r.replace(parts,None,'crossing',rules.get(r))
        for update in collars.values():
            self._apply_collar(update)
        return set(e for parent in collars for e in parent.guides)

    def finish(self, transitions=None):
        if len(self.chain) >= 3:
            return self._complete(self.chain+[self.chain[0]],transitions)
        if len(self.chain) == 2:
            stroke = self.all_edges()-self.edges
            if stroke and crossings(self.paths(self.visible()[1]), self.surface.size, stroke):
                raise Problem('crossing')
        self.end_stroke()

    def end_stroke(self):
        if not self.chain:
            return
        self.edges = self.all_edges()
        # Finishing a preview commits the loose guides, not a new region.
        # Keep the real selection so Delete and group drag still work.
        self.chain, self.fresh = [], set()

    def _end(self):
        self.chain, self.fresh = [], set()
        self.nodes.clear()
        self.lines.clear()

    def paths(self, lines):
        self._paths = guide_paths(self.surface, self.points, lines, self._paths)
        return self._paths

    def _complete(self, route, transitions=None):
        stroke = [edge(a,b) for a,b in zip(route, route[1:])]
        fresh = [e for e in stroke if e not in self.edges]
        outlines = {frozenset(boundary(part)): r for r in self.regions.values() for part in r.parts}
        explicit = route[0] == route[-1]
        if explicit and any(frozenset(stroke) == boundary(r.loop) for r in self.regions.values()):
            raise Problem('duplicate')
        if not fresh and explicit:
            if frozenset(stroke) in outlines:
                raise Problem('duplicate')
            loops = [route[:-1]]
        else:
            visible = self.visible()[1].union(stroke)
            bad = crossings(self.paths(visible), self.surface.size, set(fresh))
            if bad:
                if not explicit:
                    raise Problem('crossing')
                result = self._add(route[:-1],None,'crossing')
                self.selected = {result.key}
                self._end()
                return result
            loops = enclosed(self.points, visible, self.surface, fresh[-1]) if fresh else []
            loops = [loop for loop in loops if frozenset(boundary(loop)) not in outlines]
            if explicit and not loops:
                loops = [route[:-1]]
        # A new chord inside an existing face replaces it with the two children.
        # No other face, including a previously deleted outline, is regenerated.
        parent = None
        if len(loops) == 2:
            original = boundary(loops[0]) ^ boundary(loops[1])
            parent = outlines.get(frozenset(original))
            if parent and parent.locked:
                raise Problem('locked')
        if parent and len(parent.parts) > 1:
            parts = [part for part in parent.parts if boundary(part) != original]+loops
            rules = [rule for part,rule in zip(parent.parts,parent.rules) if boundary(part)!=original]
            inherited = next(rule for part,rule in zip(parent.parts,parent.rules) if boundary(part)==original)
            self._update([(parent, parts)],transitions=transitions,rules={parent:rules+[inherited]*len(loops)})
            self.edges.update(stroke)
            self.selected = {parent.key}
            self._end()
            return parent
        if len(loops) == 1:
            inset = self._inset(loops[0],self.points,self.settings)
            if inset:
                (grid,issue),update = inset
                if update:
                    self._apply_collar(update)
                self.edges.update(stroke)
                result = self._add(loops[0],grid,issue)
                if update:
                    result.rules = (update[4],)
                self.selected = {result.key}
                self._end()
                return result
        if parent and any(parent.rules):
            grids = paving.plan(self,[[loop] for loop in loops],[parent],self.points,
                                [parent.rules]*len(loops),perimeters)
        else:
            current = paving.default(self.settings)
            pending_transitions = None if current.mode == paving.FIXED_RIM else transitions
            grids = self.meshes([[loop] for loop in loops], [parent], allow_empty=range(len(loops)),
                                transitions=pending_transitions)
        if not parent and not explicit and len(loops) == 2:
            # On a cylinder the signed area of the outside walk can turn
            # positive. Do not record it as an extra unfilled region.
            for i,(grid,issue) in enumerate(grids):
                if issue in ('fold','outline') and grids[1-i][0]:
                    parts = [part for r in self.regions.values() if r.grid for part in r.parts]
                    if covered_outline(loops[i],parts+[loops[1-i]]):
                        loops.pop(i)
                        grids.pop(i)
                    break
        if parent and parent.grid and any(grid is None for grid,issue in grids):
            # A failed chord must not erase the existing patch or leave just
            # one of its children on top of it. Keep the stroke editable.
            raise Problem('partition')
        self.edges.update(stroke)
        result = None
        if parent:
            parent.replace([loops.pop(0)], *grids.pop(0))
        for loop, (grid,issue) in zip(loops, grids):
            result = self._add(loop, grid, issue)
            if parent:
                result.rules = parent.rules
        if result:
            self.selected = {result.key}
        self._end()
        return result

    def connect_edge(self, line, p, transitions=None):
        # Split, connect and remesh on an isolated draft. A failed last
        # segment must not leave a split edge or a partial history step.
        draft = clone(self)
        draft._paths = self._paths
        node = draft.split(line, p)
        if self.chain and self.chain[-1] in line:
            result = None
        else:
            result = draft.append(node=node,transitions=transitions)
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
            if r.locked and (nodes.intersection(r.nodes) or lines.intersection(r.guides)):
                raise Problem('locked')

    def move(self, node, p):
        self.move_many({node:p})

    def move_many(self, updates):
        ids = set(updates)
        self.check(ids, set())
        points = self.points.copy()
        points.update(updates)
        targets = [r for r in self.regions.values() if ids.intersection(r.nodes)]
        # Rebuilding a strip from just its outline loses its actual counts and poles.
        # Warp the adjoining grids together so both sides use identical displacements.
        warped = []
        if any(r.grid and (r.grid.adaptive or r.grid.cut) for r in targets):
            from .brushes import warp
            warped = [(r,warp(self.surface,r,self.points,points)) for r in targets if r.grid]
            targets = [r for r in targets if not r.grid]
        if targets:
            self._update([(r,r.parts) for r in targets], points)
        for r,grid in warped:
            r.grid = grid
        self.points = points

    def can_weld(self, source, target):
        if source == target or source not in self.points or target not in self.points:
            return False
        for r in self.regions.values():
            if not r.nodes.intersection((source,target)):
                continue
            if r.locked or not r.visible:
                return False
            for part in r.parts:
                if source in part and target in part:
                    if len(part) <= 3 or edge(source,target) not in boundary(part):
                        return False
        return True

    def weld(self, source, target):
        """Reconnect one guide vertex on a draft, keeping the target's ID and position."""
        self.check({source,target},set())
        if not self.can_weld(source,target):
            raise Problem('weld_invalid')
        draft = clone(self)
        if source in draft.chain or target in draft.chain:
            draft.end_stroke()

        def remap(i):
            return target if i == source else i

        def segments(edges):
            return {edge(remap(a),remap(b)) for a,b in edges if remap(a) != remap(b)}

        changes, owners, outlines = [], defaultdict(int), set()
        for r in draft.regions.values():
            parts = r.parts
            if source in r.nodes:
                parts = [[remap(i) for i in part if i != source or target not in part]
                         for part in r.parts]
                changes.append((r,parts))
            for part in parts:
                outline = frozenset(boundary(part))
                if target in part:
                    if outline in outlines or len(outline) != len(part):
                        raise Problem('weld_invalid')
                    outlines.add(outline)
                    for e in outline:
                        if target in e:
                            owners[e] += 1
                            if owners[e] > 2:
                                raise Problem('weld_invalid')
        edges = segments(draft.edges)
        added = edges-draft.edges
        draft.edges = edges
        draft.nodes = {remap(i) for i in draft.nodes}
        draft.lines = segments(draft.lines)
        if added and crossings(draft.paths(draft.visible()[1]),draft.surface.size,added):
            raise Problem('crossing')
        if changes:
            draft.edges.update(draft._update(changes))
        del draft.points[source]
        if source in draft.welded:
            draft.welded = (draft.welded-{source})|{target}
        if draft.welded_edges:
            draft.welded_edges = frozenset(e for e in segments(draft.welded_edges) if e in draft.edges)
        # A welded loose end can complete an open loop or split an existing
        # patch. Reuse the normal last-edge logic only for new loose edges.
        loose = added-set(e for r in draft.regions.values() for e in r.guides)
        draft.edges.difference_update(loose)
        active = draft.chain,draft.fresh,draft.nodes,draft.lines
        draft.chain,draft.fresh,draft.nodes,draft.lines = [],set(),set(),set()
        for segment in sorted(loose):
            draft._complete(list(segment))
        draft.chain,draft.fresh,draft.nodes,draft.lines = active
        self.__dict__.update(draft.__dict__)

    def weld_many(self, pairs_list):
        """Atomically weld one or more disjoint (source, target) vertex pairs."""
        pairs_list = list(pairs_list)
        if not pairs_list:
            return
        if len(pairs_list) == 1:
            self.weld(pairs_list[0][0], pairs_list[0][1])
            return
        sources = [a for a, _ in pairs_list]
        targets = [b for _, b in pairs_list]
        if (len(set(sources)) != len(sources) or len(set(targets)) != len(targets) or
                set(sources).intersection(targets)):
            raise Problem('weld_invalid')
        self.check(set(sources) | set(targets), set())
        for source, target in pairs_list:
            if not self.can_weld(source, target):
                raise Problem('weld_invalid')
        mapping = dict(pairs_list)
        draft = clone(self)
        if any(i in draft.chain for i in set(sources) | set(targets)):
            draft.end_stroke()

        def remap(i):
            return mapping.get(i, i)

        def segments(edges):
            return {edge(remap(a), remap(b)) for a, b in edges if remap(a) != remap(b)}

        changes, owners, outlines = [], defaultdict(int), set()
        target_set = set(targets)
        for r in draft.regions.values():
            parts = r.parts
            if r.nodes.intersection(mapping):
                parts = []
                for part in r.parts:
                    mapped = []
                    for i in part:
                        j = remap(i)
                        if not mapped or mapped[-1] != j:
                            mapped.append(j)
                    while len(mapped) > 1 and mapped[0] == mapped[-1]:
                        mapped.pop()
                    if len(mapped) < 3 or len(set(mapped)) != len(mapped):
                        raise Problem('weld_invalid')
                    parts.append(mapped)
                changes.append((r, parts))
            for part in parts:
                outline = frozenset(boundary(part))
                if target_set.intersection(part):
                    if outline in outlines or len(outline) != len(part):
                        raise Problem('weld_invalid')
                    outlines.add(outline)
                    for e in outline:
                        if target_set.intersection(e):
                            owners[e] += 1
                            if owners[e] > 2:
                                raise Problem('weld_invalid')
        edges = segments(draft.edges)
        added = edges - draft.edges
        draft.edges = edges
        draft.nodes = {remap(i) for i in draft.nodes}
        draft.lines = segments(draft.lines)
        if added and crossings(draft.paths(draft.visible()[1]), draft.surface.size, added):
            raise Problem('crossing')
        if changes:
            draft.edges.update(draft._update(changes))
        for source in sources:
            del draft.points[source]
        moved_welded = draft.welded.intersection(mapping)
        if moved_welded:
            draft.welded = (draft.welded - moved_welded) | {mapping[i] for i in moved_welded}
        if draft.welded_edges:
            draft.welded_edges = frozenset(e for e in segments(draft.welded_edges) if e in draft.edges)
        loose = added - set(e for r in draft.regions.values() for e in r.guides)
        draft.edges.difference_update(loose)
        active = draft.chain, draft.fresh, draft.nodes, draft.lines
        draft.chain, draft.fresh, draft.nodes, draft.lines = [], set(), set(), set()
        for segment in sorted(loose):
            draft._complete(list(segment))
        draft.chain, draft.fresh, draft.nodes, draft.lines = active
        self.__dict__.update(draft.__dict__)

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
        self._update([(r,[insert(part,True) for part in r.parts])
                      for r in self.regions.values() if line in r.guides], data)
        self.new_point(p)
        if line in self.edges:
            self.edges.remove(line)
            self.edges.update(edge(i, node) for i in line)
        else:
            self.fresh.add(node)
        self.chain = insert(self.chain, False)
        self.lines.discard(line)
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
        changes, drop = [], []
        partial = []
        for r in self.regions.values():
            if not (nodes.intersection(r.nodes) or lines.intersection(r.guides)):
                continue
            parts = [[i for i in part if i not in nodes] for part in r.parts]
            if len(r.parts) > 1:
                kept = [(part, rule) for part, orig, rule in zip(parts, r.parts, r.rules)
                        if not removed.intersection(orig) and len(part) >= 3 and boundary(part) <= edges]
                if not kept:
                    drop.append(r)
                elif len(kept) < len(r.parts):
                    partial.append((r, [p for p, _ in kept], tuple(ru for _, ru in kept)))
                else:
                    changes.append((r, parts))
            elif removed.intersection(r.nodes) or any(len(part)<3 or not boundary(part)<=edges for part in parts):
                drop.append(r)
            else:
                changes.append((r, parts))
        # Preserve intact parts of merged regions, splitting disconnected components.
        kept_grids = []
        split_new = []
        for r, kept_parts, kept_rules in partial:
            comps = _part_components(list(zip(kept_parts, kept_rules)))
            for idx, (c_parts, c_rules) in enumerate(comps):
                can_extract = not nodes.intersection(i for p in c_parts for i in p)
                subgrid = _extract_subgrid(r, c_parts) if can_extract else None
                if idx == 0:
                    if subgrid is not None:
                        kept_grids.append((r, c_parts, subgrid, c_rules))
                    else:
                        r.replace(c_parts, None, rules=c_rules)
                        changes.append((r, c_parts))
                else:
                    split_new.append((r, c_parts, subgrid, c_rules))
        # Deleting only internal shared edges between adjacent regions (or parts
        # of a merged region) preserves each component's outer loop as an editable
        # region instead of dropping unrelated or disconnected pairs.
        merged_keeps = []
        if not nodes and drop:
            comp_groups = []
            for r in drop:
                r_edges = set(r.guides)
                group_r = [r]
                group_edges = set(r_edges)
                for ex_r, ex_edges in comp_groups[:]:
                    if group_edges & ex_edges:
                        group_r.extend(ex_r)
                        group_edges.update(ex_edges)
                        comp_groups.remove((ex_r, ex_edges))
                comp_groups.append((group_r, group_edges))
            drop_remove = set()
            for group_r, group_edges in comp_groups:
                comp_lines = lines.intersection(group_edges)
                if not comp_lines:
                    continue
                all_parts = [part for r in group_r for part in r.parts]
                if len(all_parts) < 2:
                    continue
                owners = defaultdict(list)
                directed = {}
                for idx, part in enumerate(all_parts):
                    for a, b in pairs(part):
                        e = edge(a, b)
                        owners[e].append(idx)
                        if e not in directed:
                            directed[e] = (a, b)
                internal = {e for e in comp_lines if len(owners.get(e, ())) == 2}
                if internal != comp_lines:
                    continue
                rim_edges_set = {e for e, g in owners.items() if len(g) == 1}
                graph = defaultdict(set)
                for a, b in rim_edges_set:
                    graph[a].add(b)
                    graph[b].add(a)
                if len(rim_edges_set) >= 3 and rim_edges_set <= edges and all(len(v) == 2 for v in graph.values()):
                    start_e = min(rim_edges_set)
                    a, b = directed[start_e]
                    loop = [a, b]
                    while True:
                        nxt = next(v for v in graph[loop[-1]] if v != loop[-2])
                        if nxt == loop[0]:
                            break
                        if nxt in loop:
                            loop = None
                            break
                        loop.append(nxt)
                    if loop and len(loop) == len(rim_edges_set):
                        keep = min(group_r, key=lambda r: int(r.key[1:]))
                        drop_remove.add(keep)
                        merged_keeps.append((keep, loop))
            if drop_remove:
                drop = [r for r in drop if r not in drop_remove]
        edges.update(self._update(changes, points))
        self.points, self.edges = points, edges
        self.welded = self.welded.intersection(points)
        self._end()
        for r in drop:
            del self.regions[r.key]
            self.selected.discard(r.key)
        for r, kept_parts, subgrid, kept_rules in kept_grids:
            r.replace(kept_parts, subgrid, rules=kept_rules)
        for src_r, c_parts, subgrid, c_rules in split_new:
            created = self._add(c_parts[0], subgrid)
            created.name = src_r.name
            created.visible = src_r.visible
            created.locked = src_r.locked
            created.replace(c_parts, subgrid, None if subgrid is not None else 'outline', rules=c_rules)
            if subgrid is None:
                self._update([(created, c_parts)], points)
        if merged_keeps:
            keep_set = {k for k, _ in merged_keeps}
            for keep, loop in merged_keeps:
                rule = keep.rules[0] or paving.default(self.settings)
                shared = {}
                for other in self.regions.values():
                    if other in keep_set or not other.grid:
                        continue
                    for (a, b), path in paving.paths(other):
                        if edge(a, b) in boundary(loop):
                            shared[points[a], points[b]] = path
                            shared[points[b], points[a]] = path[::-1]
                try:
                    grid = paving.patch([points[i] for i in loop], self.surface, rule, shared)
                    issue = None
                except Problem as exc:
                    if exc.args[0] not in ('outline', 'dense', 'fold', 'project', 'seam',
                                           'transition_outline', 'transition_rows',
                                           'transition_parity', 'strict_count'):
                        raise
                    grid, issue = None, exc.args[0]
                keep.replace([loop], grid, issue, rules=(rule,))
            self.selected = {keep.key for keep, _ in merged_keeps}
        if self.welded_edges:
            counts = defaultdict(int)
            for r in self.regions.values():
                for e in r.guides:
                    counts[e] += 1
            self.welded_edges = frozenset(e for e in self.welded_edges if e in self.edges and counts[e] > 1)

    def set_rules(self, rule=None, coordinate=False, targets=None):
        """A selected-only transaction. Coordination retains each part's own rule."""
        targets = self.chosen() if targets is None else list(targets)
        if not targets:
            raise Problem('select')
        if any(r.locked for r in targets):
            raise Problem('locked')
        if coordinate and len(targets)<2:
            raise Problem('adjacent')
        changes = [(r,r.parts) for r in targets]
        updates = {} if coordinate else {r:(rule,)*len(r.parts) for r in targets}
        self._update(changes,rules=updates,coordinate=coordinate,rebuilding=True)

    def rebuild(self, settings=None):
        if settings is not None:
            self.settings = settings
            return
        targets = self.chosen()
        self._update([(r,r.parts) for r in targets],rebuilding=True,keep=True)

    def brush_grids(self):
        counts = defaultdict(int)
        for r in self.regions.values():
            for a,b in rim_edges(r.loops):
                counts[edge(a,b)] += 1
        for r in self.regions.values():
            if r.visible and not r.locked and r.grid:
                pinned = {i for e,rim in zip(rim_edges(r.loops),r.grid.rims)
                          if counts[edge(*e)] > 1 for i in rim}
                # Free outer samples may leave the guide, but its endpoints
                # are shared with the guide graph even on a single patch.
                pinned.update(i for rim in r.grid.rims for i in (rim[0], rim[-1]))
                pinned.update(i for run in r.grid.seams.values() for i in run)
                pinned.update(r.grid.pinned)
                if r.grid.cut:
                    pinned.update(set(range(len(r.grid.vertices)))-set(r.grid.neighbors))
                yield r, pinned

    def relax(self, center, percent, strength, visible):
        radius = self.surface.size*percent/100
        changes = [(r,r.grid.relax(self.surface,center,radius,strength,visible,pinned))
                   for r,pinned in self.brush_grids()]
        for r, grid in changes:
            r.grid = grid

    def set_visible(self, regions, visible):
        for r in regions:
            r.visible = visible
        ids,lines = self.visible()
        self.nodes.intersection_update(ids)
        self.lines.intersection_update(lines)
        self.faces = {(k,i) for k,i in self.faces if self.regions[k].visible}
        if not self.faces and self.selection_kind=='face':
            self.selection_kind = 'guide'

    def remove(self):
        self.drop_regions({r.key for r in self.chosen()})

    def mirror(self, axis):
        center = self.surface.center[axis]

        def reflect(p):
            v = list(p)
            v[axis] = 2*center-v[axis]
            return self.surface.closest(tuple(v))

        copies = []
        coordinates = {}
        for r in self.chosen(locked=True):
            if not r.grid:
                raise Problem('pending')
            for i in r.nodes:
                coordinates[i] = reflect(self.points[i])
            grid = Grid([reflect(v) for v in r.grid.vertices], [f[::-1] for f in r.grid.faces])
            grid.pinned = r.grid.pinned.copy()
            grid.adaptive = r.grid.adaptive
            grid.cut = r.grid.cut
            grid.version = r.grid.version
            grid.validate()
            copies.append((r, grid))
        mapping = {}
        for i, p in coordinates.items():
            mapping[i] = i if length(sub(p, self.points[i])) < self.surface.size*1e-7 else self.new_point(p)
        result = []
        for r,grid in copies:
            parts = [[mapping[i] for i in part[::-1]] for part in r.parts]
            loops = perimeters(parts)
            runs = {}
            for (a,b),rim in zip(rim_edges(r.loops),r.grid.rims):
                runs[mapping[a],mapping[b]] = rim
                runs[mapping[b],mapping[a]] = rim[::-1]
            grid.rims = [runs[a,b] for a,b in rim_edges(loops)]
            for (a,b),rim in r.grid.seams.items():
                u,v = mapping[a],mapping[b]
                grid.seams[edge(u,v)] = rim if u < v else rim[::-1]
            new = self._add(parts[0],grid)
            new.replace(parts,grid,rules=r.rules)
            self.edges.update(new.guides)
            result.append(new)
        self.selected = {r.key for r in result}
        return result

    def merge(self, remesh=False):
        group = self.chosen()
        if len(group) < 2:
            raise Problem('adjacent')
        filled = [r for r in group if r.grid]
        parts = [part for r in filled for part in r.parts]
        pending = [r.key for r in group if not r.grid and not (
            r.issue in ('fold','outline') and len(r.parts)==1 and
            covered_outline(r.loop,parts,require_overlap=True))]
        if pending:
            raise Problem('pending_ids',', '.join(pending))
        loops = perimeters(parts)
        rules = tuple(rule for r in filled for rule in r.rules)
        try:
            grid = stitch(loops, [(r.loops,r.grid) for r in filled], self.surface.size)
        except Problem as exc:
            if exc.args[0] != 'seam':
                raise
            if not remesh and (any(r.grid.version for r in filled) or
                               any(rule and rule.fixed for rule in rules)):
                raise
            # Coordinate all samples on a detached layout before replacing anything.
            count,fixed,_ = self.settings[:3]
            overrides = {0:(count+count%2,True,0)} if fixed else None
            if (any(rule and (rule.fixed or rule.mode!=paving.AUTO or rule.rows) for rule in rules)
                    or any(r.grid.adaptive for r in filled)):
                resolved = [rule or paving.default(self.settings) for rule in rules]
                try:
                    grid = paving.plan(self,[parts],group,self.points,[resolved],perimeters)[0][0]
                except Problem as exc:
                    if exc.args[0] != 'seam':
                        raise
                    grid = self.meshes([parts],group,overrides=overrides)[0][0]
            else:
                grid = self.meshes([parts],group,overrides=overrides)[0][0]
        keep = filled[0]
        keep.replace(parts, grid,rules=rules)
        for r in group:
            if r is not keep:
                del self.regions[r.key]
        self.selected = {keep.key}
        return keep

    def output(self):
        vertices, faces = [], []
        anchors = {}
        welded_edges = self.welded_edges
        for r in self.regions.values():
            if r.visible and r.grid:
                g = r.grid
                has_welded_edge = bool(welded_edges and welded_edges.intersection(r.guides))
                if not g.cut and not self.welded.intersection(r.nodes) and not has_welded_edge:
                    start = len(vertices)
                    vertices.extend(g.vertices)
                    faces.extend(tuple(i+start for i in f) for f in g.faces)
                    continue
                # Share explicitly welded corners and aligned seam samples across independent regions.
                by_index = {}
                for (a,b),run in list(zip(rim_edges(r.loops),g.rims))+list(g.seams.items()):
                    for node,i in ((a,run[0]),(b,run[-1])):
                        if node in self.welded:
                            by_index[i] = node
                    if has_welded_edge:
                        e = edge(a,b)
                        if e in welded_edges:
                            ordered = run if a < b else run[::-1]
                            for idx,i in enumerate(ordered[1:-1],1):
                                by_index[i] = ('e', e, idx)
                ids = {}
                for i,p in enumerate(g.vertices):
                    if g.cut and not g.neighbors.get(i):
                        continue
                    node = by_index.get(i)
                    if node in anchors:
                        if length(sub(p,vertices[anchors[node]])) > self.surface.size*1.e-5:
                            raise Problem('seam')
                        ids[i] = anchors[node]
                    else:
                        ids[i] = len(vertices)
                        if node is not None:
                            anchors[node] = ids[i]
                        vertices.append(p)
                faces.extend(tuple(ids[i] for i in f) for f in g.faces)
        if not faces:
            raise Problem('empty')
        return vertices, faces
