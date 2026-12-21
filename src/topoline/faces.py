# -*- coding: utf-8 -*-
"""Face selection and mesh edits. Guide samples survive cuts as layout constraints."""
from __future__ import division
from collections import defaultdict
from .geometry import Grid, Problem, add, edge, rim_edges
from .network import crossings, guide_paths


def runs(r):
    return list(zip(rim_edges(r.loops),r.grid.rims)) + list(r.grid.seams.items())


def trim(grid, removed):
    faces = [f for j,f in enumerate(grid.faces) if j not in removed]
    live = {i for f in faces for i in f}
    # Missing boundary samples still describe the original guide parameterization.
    # Store them after the mesh vertices. They are never picked, brushed or exported.
    anchors = {i for run in grid.rims+list(grid.seams.values()) for i in run}
    keep = sorted(live)+sorted(anchors-live)
    index = {i:j for j,i in enumerate(keep)}

    def ids(seq):
        return tuple(index[i] for i in seq)

    result = Grid([grid.vertices[i] for i in keep], [ids(f) for f in faces])
    result.rims = [ids(path) for path in grid.rims]
    result.seams = {e:ids(path) for e,path in grid.seams.items()}
    result.pinned = {index[i] for i in grid.pinned if i in live}
    result.cut, result.adaptive = True, grid.adaptive
    result.version = grid.version+1
    return result


class FaceEditing(object):
    def clear_selection(self):
        self.clear_continuation()
        self.nodes.clear()
        self.lines.clear()
        self.selected.clear()
        self.faces.clear()
        self.selection_kind = 'guide'

    def select_regions(self, keys):
        self.end_stroke()
        self.clear_selection()
        self.selected = set(keys)
        if self.selected:
            self.selection_kind = 'region'

    def region_faces(self, keys):
        return {(k,i) for k in keys for r in (self.regions[k],) if r.visible and r.grid
                for i in range(len(r.grid.faces))}

    def active_faces(self):
        return self.region_faces(self.selected) if self.selection_kind=='region' else self.faces

    def select_faces(self, chosen, ctrl=False, whole=False, previous=None):
        old = self.active_faces() if previous is None else previous
        if ctrl:
            chosen = old-chosen if chosen <= old else old|chosen
        self.end_stroke()
        self.clear_selection()
        if not chosen:
            return
        keys = {k for k,i in chosen}
        if whole and chosen == self.region_faces(keys):
            self.selected = keys
            self.selection_kind = 'region'
        else:
            self.faces = set(chosen)
            self.selection_kind = 'face'

    def face_groups(self):
        grouped = defaultdict(set)
        for key,i in self.active_faces():
            r = self.regions[key]
            if not r.visible or r.locked:
                raise Problem('protected_area')
            grouped[key].add(i)
        return grouped

    def drop_regions(self, keys):
        # Limit cleanup to this deletion. Unrelated loose drawings are untouched.
        removed = [self.regions[k] for k in keys]
        if any(r.locked for r in removed):
            raise Problem('locked')
        others = [r for r in self.regions.values() if r.key not in keys]
        nodes = {i for r in removed for i in r.nodes}-{i for r in others for i in r.nodes}
        lines = {e for r in removed for e in r.guides}-{e for r in others for e in r.guides}
        if nodes.intersection(self.chain):
            self.end_stroke()
        self.edges = {e for e in self.edges-lines if not nodes.intersection(e)}
        self.welded = self.welded.difference(nodes)
        self.welded_edges = frozenset(e for e in self.welded_edges if e not in lines and not nodes.intersection(e))
        for i in nodes:
            del self.points[i]
        for k in keys:
            del self.regions[k]
        self.clear_selection()

    def full_faces(self):
        return {k for k,ids in self.face_groups().items() if len(ids)==len(self.regions[k].grid.faces)}

    def delete_faces(self):
        grouped = self.face_groups()
        full = self.full_faces()
        changes = {k:trim(self.regions[k].grid,ids) for k,ids in grouped.items() if k not in full}
        self.drop_regions(full)
        for k,g in changes.items():
            self.regions[k].grid = g

    def move_faces(self, delta):
        # Pair samples by guide and position along it, never by spatial proximity.
        vertices = defaultdict(set)
        handles, samples = set(), set()
        for k,ids in self.face_groups().items():
            r = self.regions[k]
            moved = vertices[k]
            moved.update(i for j in ids for i in r.grid.faces[j])
            for (a,b),run in runs(r):
                if run[0] in moved:
                    handles.add(a)
                if run[-1] in moved:
                    handles.add(b)
                for j,i in enumerate(run if a<b else run[::-1]):
                    if i in moved:
                        samples.add((edge(a,b),j/(len(run)-1)))
        for r in self.regions.values():
            if not r.visible and handles.intersection(r.nodes):
                raise Problem('protected_area')
            if not r.grid:
                continue
            for (a,b),run in runs(r):
                for j,i in enumerate(run if a<b else run[::-1]):
                    if ((edge(a,b),j/(len(run)-1)) in samples or
                            (i==run[0] and a in handles) or (i==run[-1] and b in handles)):
                        vertices[r.key].add(i)
        self.check(handles,set())
        points = self.points.copy()
        for i in handles:
            points[i] = self.surface.closest(add(points[i],delta))
        changes = {}
        for key,ids in vertices.items():
            r = self.regions[key]
            if not r.visible or r.locked:
                raise Problem('protected_area')
            g = r.grid
            changes[key] = g.displaced({i:self.surface.closest(add(g.vertices[i],delta)) for i in ids})
        if handles:
            lines = self.visible()[1]
            changed = {e for e in lines if handles.intersection(e)}
            if crossings(guide_paths(self.surface,points,lines,{}),self.surface.size,changed):
                raise Problem('crossing')
        self.points = points
        for k,g in changes.items():
            self.regions[k].grid = g
