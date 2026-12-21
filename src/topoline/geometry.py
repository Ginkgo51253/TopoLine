# -*- coding: utf-8 -*-
from __future__ import division
from math import acos, cos, degrees, radians, sin, sqrt
from collections import defaultdict
from copy import copy


class Problem(ValueError):
    """Stable error key. Only the panel chooses a language."""


def add(a, b):
    return a[0]+b[0], a[1]+b[1], a[2]+b[2]


def sub(a, b):
    return a[0]-b[0], a[1]-b[1], a[2]-b[2]


def mul(a, k):
    return a[0]*k, a[1]*k, a[2]*k


def dot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def length(a):
    return sqrt(dot(a, a))


def unit(a):
    n = length(a)
    return mul(a, 1/n) if n else (0., 0., 0.)


def mix(a, b, t=.5):
    return add(a, mul(sub(b, a), t))


def falloff(p, center, radius):
    delta = sub(p, center)
    d2 = dot(delta, delta)
    if d2 >= radius*radius:
        return 0.
    t = sqrt(d2)/radius
    return (1-t)*(1-t)*(1+2*t)


def mean(points):
    return tuple(sum(c)/len(points) for c in zip(*points))


def pairs(items):
    return zip(items, items[1:]+items[:1])


def edge(a, b):
    return (a, b) if a < b else (b, a)


def normal(loop):
    # Relative coordinates avoid cancellation far from the world origin.
    origin = loop[0]
    return mean([cross(sub(a, origin), sub(b, origin)) for a, b in pairs(loop)])


def orient(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])


def planar(loop):
    """Project onto the loop's fitted plane and validate a simple boundary."""
    n = unit(normal(loop))
    if not dot(n, n) > 0:
        raise Problem('outline')
    axis = (1., 0., 0.) if abs(n[0]) < .8 else (0., 1., 0.)
    u = unit(cross(axis, n))
    v = cross(n, u)
    origin = loop[0]
    xy = [(dot(sub(p, origin), u), dot(sub(p, origin), v)) for p in loop]
    sides = list(pairs(xy))
    for i, (a, b) in enumerate(sides):
        if a == b:
            raise Problem('outline')
        for j in range(i+2, len(sides)):
            if not i and j == len(sides)-1:
                continue
            c, d = sides[j]
            if any(max(a[h], b[h]) < min(c[h], d[h]) or
                   max(c[h], d[h]) < min(a[h], b[h]) for h in (0, 1)):
                continue
            if (orient(a,b,c)*orient(a,b,d) <= 0 and
                    orient(c,d,a)*orient(c,d,b) <= 0):
                raise Problem('outline')
    return xy


def ears(xy):
    ids = list(range(len(xy)))
    while len(ids) > 3:
        for i, b in enumerate(ids):
            a, c = ids[i-1], ids[(i+1) % len(ids)]
            tri = a, b, c
            if orient(xy[a], xy[b], xy[c]) <= 0:
                continue
            if any(all(orient(xy[u], xy[v], xy[j]) >= 0 for u, v in pairs(tri))
                   for j in ids if j not in tri):
                continue
            yield tri
            ids.pop(i)
            break
        else:
            raise Problem('outline')
    yield tuple(ids)


def path_length(path):
    return sum(length(sub(b, a)) for a, b in zip(path, path[1:]))


def samples(path, count):
    """Arc length samples, with exact shared endpoints."""
    total = path_length(path)
    if not total:
        raise Problem('outline')
    result = [path[0]]
    index, offset = 1, 0.
    for i in range(1, count):
        d = total*i/count
        while True:
            step = length(sub(path[index], path[index-1]))
            if step and offset+step >= d:
                break
            index += 1
            offset += step
        result.append(mix(path[index-1], path[index], (d-offset)/step))
    return result+[path[-1]]


def patches(loop, angle, allow_shallow_reflex=True):
    xy = planar(loop)
    turns = []
    reflex = []
    for i, b in enumerate(loop):
        a, c = loop[i-1], loop[(i+1) % len(loop)]
        cosine = dot(unit(sub(b, a)), unit(sub(c, b)))
        turn = degrees(acos(max(-1., min(1., cosine))))
        reflex.append(orient(xy[i-1], xy[i], xy[(i+1) % len(xy)]) < 0)
        turns.append(turn)
    corners = [i for i, t in enumerate(turns) if t > angle]
    if len(corners) < 4 and len(loop) >= 4:
        # Round loops still need four anchors. Fill the widest gaps first.
        if not corners:
            corners.append(turns.index(max(turns)))
        while len(corners) < 4:
            def gap(j):
                return min(min(abs(j-k), len(loop)-abs(j-k)) for k in corners)
            corners.append(max(range(len(loop)), key=lambda j: (gap(j), turns[j])))
        corners.sort()
    strict_reflex = any(reflex)
    sharp_reflex = any(reflex[i] and turns[i] > angle for i in range(len(loop)))
    if len(corners) == 4 and (not strict_reflex or (allow_shallow_reflex and not sharp_reflex)):
        return [[(loop+loop)[i:(j if j > i else j+len(loop))+1]
                 for i, j in pairs(corners)]]
    blocks = []
    # Each convex polygon (each ear in a concave outline) has a shared
    # centre, with one quad block from each corner to the two edge midpoints.
    for ids in (ears(xy) if strict_reflex else [range(len(loop))]):
        ring = [loop[i] for i in ids]
        center = mean(ring)
        mids = [mix(a, b) for a, b in pairs(ring)]
        for i, point in enumerate(ring):
            blocks.append([[point, mids[i]], [mids[i], center],
                           [center, mids[i-1]], [mids[i-1], point]])
    return blocks


class Grid(object):
    def __init__(self, vertices, faces):
        self.vertices, self.faces = vertices, faces
        self.rims = []
        self.seams = {}
        self.pinned = set()
        self.adaptive = False
        self.cut = False
        self.neighbors = defaultdict(set)
        self.edges = set()
        for face in faces:
            for a, b in pairs(face):
                self.neighbors[a].add(b)
                self.neighbors[b].add(a)
                self.edges.add(edge(a, b))
        self.version = 0

    def neighbor_mean(self, i):
        return mean([self.vertices[j] for j in self.neighbors[i]])

    def relax(self, surface, center, radius, strength, visible, pinned=()):
        if not strength:
            return self
        updated = {}
        for i, p in enumerate(self.vertices):
            weight = falloff(p, center, radius)
            if not weight or i in pinned or i in self.pinned or not visible(p):
                continue
            target = self.neighbor_mean(i)
            if target != p:
                updated[i] = surface.closest(mix(p, target, strength*weight))
        return self.displaced(updated)

    def displaced(self, updated, faces=None):
        updated = {i:p for i,p in updated.items() if self.vertices[i] != p}
        if updated:
            self.validate(updated, brush=True, faces=faces)
            changed = copy(self)
            changed.vertices = self.vertices[:]
            for i, p in updated.items():
                changed.vertices[i] = p
            changed.version += 1
            return changed
        return self

    def validate(self, updates=None, brush=False, faces=None):
        for face in self.faces if faces is None else faces:
            if updates is not None and not any(i in updates for i in face):
                continue
            pts = [self.vertices[i] for i in face]
            if updates is not None:
                before = normal(pts)
                pts = [updates.get(i, self.vertices[i]) for i in face]
                if dot(before, normal(pts)) <= 0:
                    raise Problem('fold')
                if brush and quad_quality(pts) <= 1.e-6:
                    raise Problem('fold')
            a, b, c, d = pts
            ac = sub(c, a)
            if not dot(cross(sub(b, a), ac), cross(ac, sub(d, a))) > 0:
                raise Problem('fold')


def rim_edges(outlines):
    for outline in outlines:
        for segment in pairs(outline):
            yield segment


def stitch(outlines, patches, size):
    """Weld only corresponding guide samples. Never weld by spatial proximity."""
    vertices, faces, pinned = [], [], set()
    anchors, paths, seams = {}, {}, {}
    for loops, grid in patches:
        remap = {}
        runs = dict(grid.seams)
        for (a, b), rim in zip(rim_edges(loops), grid.rims):
            runs[edge(a,b)] = rim if a < b else rim[::-1]
        for (a,b), run in runs.items():
            for key, i in ((a,run[0]), (b,run[-1])):
                if key in anchors:
                    remap[i] = anchors[key]
            if (a,b) in paths:
                old = paths[a,b]
                if len(run) != len(old) or (a,b) in seams:
                    raise Problem('seam')
                remap.update(zip(run, old))
                seams[a,b] = old
        for i,p in enumerate(grid.vertices):
            if i in remap:
                if length(sub(vertices[remap[i]],p)) > size*1.e-5:
                    raise Problem('seam')
            else:
                remap[i] = len(vertices)
                vertices.append(p)
        for (a,b), run in runs.items():
            ids = tuple(remap[i] for i in run)
            anchors[a], anchors[b] = ids[0], ids[-1]
            paths[a,b] = ids
            if (a,b) in grid.seams:
                seams[a,b] = ids
        faces.extend(tuple(remap[i] for i in face) for face in grid.faces)
        pinned.update(remap[i] for i in grid.pinned)
    result = Grid(vertices, faces)
    result.adaptive = any(grid.adaptive for loops,grid in patches)
    result.cut = any(grid.cut for loops,grid in patches)
    result.version = max(grid.version for loops,grid in patches)
    result.rims = [paths[a,b] if a < b else paths[b,a][::-1] for a,b in rim_edges(outlines)]
    result.seams, result.pinned = seams, pinned
    result.validate()
    return result


def aligned_sides(first, second, nominal, shared, counts, surface):
    """Pin inserted guide points and reuse existing subdivisions on shared runs."""
    sides = [list(zip(side, side[1:])) for side in (first, second)]
    fixed, minimum = [], []
    for segments in sides:
        required = sum(len(shared[e])-1 if e in shared else 1 for e in segments)
        minimum.append(required)
        if all(e in shared for e in segments):
            fixed.append(required)
    total = max(minimum+[max(fixed) if fixed else nominal])

    def side(segments):
        steps = [len(shared[e])-1 if e in shared else 1 for e in segments]
        free = [i for i,e in enumerate(segments) if e not in shared] or list(range(len(segments)))
        sizes = {i:length(sub(*segments[i])) for i in free}
        # Distribute spare subdivisions to the longest remaining interval.
        if len(free) == 1:
            steps[free[0]] += total-sum(steps)
        for _ in range(total-sum(steps)):
            i = max(free, key=lambda j:sizes[j]/steps[j])
            steps[i] += 1
        result = [segments[0][0]]
        for (a,b), n in zip(segments, steps):
            counts[edge(a,b)] = n
            run = shared.get((a,b))
            if not run or len(run) != n+1:
                run = smooth_arc(surface,a,b,n) or samples([a,b], n)
            result.extend(run[1:])
        return result

    return side(sides[0]), side(sides[1]), total


def divisions(distance, spacing):
    return max(1,int(min(32768.,distance/spacing)+.5))


def surface_length(path, surface):
    """Measure the projected side in world units, including intermediate guides."""
    total = 0.
    for a,b in zip(path,path[1:]):
        points = smooth_arc(surface,a,b,8) or [a]+[surface.closest(mix(a,b,j/8)) for j in range(1,8)]+[b]
        total += path_length(points)
    return total


def block_counts(loop, blocks, surface, amount, fixed, shared):
    # Opposite sides of a quad and both uses of an internal side need the
    # same count. Propagate this constraint before creating any samples.
    linked, prescribed, result = defaultdict(set), {}, {}
    for block in blocks:
        for i in (0,1):
            a,b = edge(*block[i]),edge(*block[i+2])
            linked[a].add(b)
            linked[b].add(a)
    for a,b in pairs(loop):
        run = shared.get((a,b))
        if run and len(run)%2:
            mid = mix(a,b)
            prescribed[edge(a,mid)] = prescribed[edge(mid,b)] = len(run)//2
    for side in linked:
        if side in result:
            continue
        group, todo = {side}, [side]
        while todo:
            for neighbor in linked[todo.pop()]-group:
                todo.append(neighbor)
                group.add(neighbor)
        known = {prescribed[e] for e in group if e in prescribed}
        if len(known) == 1:
            steps = next(iter(known))
        elif fixed:
            steps = max(1,(amount+1)//2)
        else:
            steps = divisions(sum(surface_length(e,surface) for e in group)/len(group),amount)
        for e in group:
            result[e] = steps
    return result


def quad_quality(pts):
    """Worst signed corner mean ratio. A square scores 1, a flat corner 0."""
    n = unit(normal(pts))
    worst = 1.
    for i,p in enumerate(pts):
        u,v = sub(pts[(i+1)%4],p),sub(pts[i-1],p)
        scale = dot(u,u)+dot(v,v)
        if not scale:
            return 0.
        worst = min(worst,2*dot(n,cross(u,v))/scale)
    return worst


def pentagon_splits(loop):
    """Rank the five diagonals on coarse blocks before any host projections."""
    xy = planar(loop)
    if any(orient(xy[i-1],p,xy[(i+1)%5]) <= 0 for i,p in enumerate(xy)):
        return []
    options = []
    for i in range(5):
        ring = loop[i:]+loop[:i]
        tri,quad = ring[:3],ring[2:]+ring[:1]
        center = mean(tri)
        mids = [mix(a,b) for a,b in pairs(tri)]
        scores = [quad_quality(quad)]+[quad_quality([p,mids[j],center,mids[j-1]])
                                      for j,p in enumerate(tri)]
        options.append((min(scores),sum(scores),tri,quad))
    return sorted(options,reverse=True)


def pentagon(loop, surface, settings, shared):
    """Compare the usual fill with a quad plus three smaller quad blocks.
    The artificial diagonal is welded internally and never becomes a guide."""
    def rank(g):
        scores = [quad_quality([g.vertices[i] for i in f]) for f in g.faces]
        worst = min(scores)
        if worst <= 1.e-6:
            raise Problem('fold')
        conflicts = sum(1 for e,run in zip(pairs(loop),g.rims)
                        if e in shared and len(shared[e]) != len(run))
        # Above the quality floor prefer matching the neighboring runs.
        # The worst corner outweighs the mean to avoid one collapsed row.
        return worst >= .5, -conflicts, worst+.25*sum(scores)/len(scores)

    best = None
    try:
        initial = fill(loop,surface,settings,shared)
        score = rank(initial)
        best = initial
        if score[1] == 0 and score[2] >= .78:
            return best
    except Problem as exc:
        if exc.args[0] not in ('fold','seam'):
            raise
        failure = exc.args[0]
    for quality,_,tri,quad in pentagon_splits(loop)[:2]:
        if quality <= 0:
            continue
        try:
            g = fill(tri,surface,settings,shared)
            a,b = tri[0],tri[-1]
            local = dict(shared)
            path = [g.vertices[i] for i in g.rims[-1]]
            local[b,a],local[a,b] = path,path[::-1]
            h = fill(quad,surface,settings,local)
            if len(g.faces)+len(h.faces) > 32768:
                continue
            candidate = stitch([loop],[([tri],g),([quad],h)],surface.size)
            candidate.seams.clear()
            value = rank(candidate)
            if best is None or value > score:
                best,score = candidate,value
        except Problem as exc:
            if exc.args[0] not in ('outline','fold','seam','dense'):
                raise
    if shared and not settings[1] and (best is None or not score[0]):
        # Opposite shared runs may prescribe incompatible counts. In size
        # mode compare an independent layout before coarsening the entire
        # patch. Reuse every compatible neighbor sample on that layout.
        try:
            candidate = pentagon(loop,surface,settings,{})
            for e,run in zip(pairs(loop),candidate.rims):
                if e in shared and len(shared[e]) == len(run):
                    for i,p in zip(run,shared[e]):
                        candidate.vertices[i] = p
            candidate.validate()
            value = rank(candidate)
            if best is None or value > score:
                return candidate
        except Problem as exc:
            if exc.args[0] not in ('outline','fold','seam','dense'):
                raise
    if best is None:
        raise Problem(failure)
    return best


def l_shape_split(loop, angle):
    """Split an L-shaped polygon (6+ verts with straight midpoints) via its reflex corner."""
    n = len(loop)
    if n < 6:
        return None
    xy = planar(loop)
    turns, reflex = [], []
    for i in range(n):
        a, b, c = loop[i-1], loop[i], loop[(i+1) % n]
        cosine = dot(unit(sub(b, a)), unit(sub(c, b)))
        turns.append(degrees(acos(max(-1., min(1., cosine)))))
        reflex.append(orient(xy[i-1], xy[i], xy[(i+1) % n]) < 0)
    corners = [i for i, t in enumerate(turns) if t > angle]
    sharp_reflex = [i for i in corners if reflex[i]]
    if len(corners) != 6 or len(sharp_reflex) != 1:
        return None
    r = sharp_reflex[0]
    pos = corners.index(r)
    opp = corners[(pos+3) % 6]
    # Rotate so the reflex corner is index 0, splitting at the opposite corner.
    ring = loop[r:]+loop[:r]
    ring_xy = xy[r:]+xy[:r]
    k = (opp - r) % n
    if k < 2 or n - k < 2:
        return None
    first, second = ring[:k+1], ring[k:]+ring[:1]
    first_xy, second_xy = ring_xy[:k+1], ring_xy[k:]+ring_xy[:1]
    # Both halves must turn strictly outward at the cut endpoints (0 and k).
    if (orient(first_xy[-1], first_xy[0], first_xy[1]) <= 0 or
            orient(first_xy[-2], first_xy[-1], first_xy[0]) <= 0 or
            orient(second_xy[-1], second_xy[0], second_xy[1]) <= 0 or
            orient(second_xy[-2], second_xy[-1], second_xy[0]) <= 0):
        return None
    return first, second


def concave_l_shape(loop, surface, settings, shared):
    """Try splitting a single-reflex L-shaped loop into two welded Coons quads."""
    split = l_shape_split(loop, settings[2])
    if split is None:
        return None
    first, second = split
    # Build the more constrained half first so its diagonal matches shared counts.
    if sum(1 for e in pairs(second) if e in shared) > sum(1 for e in pairs(first) if e in shared):
        first, second = second, first
    diag_a, diag_b = first[0], first[-1]
    try:
        g = fill(first, surface, settings, shared)
        path = None
        for e, run in zip(pairs(first), g.rims):
            if e == (diag_a, diag_b):
                path = [g.vertices[i] for i in run]
                break
            if e == (diag_b, diag_a):
                path = [g.vertices[i] for i in run][::-1]
                break
        if not path:
            return None
        local = dict(shared)
        local[diag_a, diag_b], local[diag_b, diag_a] = path, path[::-1]
        h = fill(second, surface, settings, local)
        if len(g.faces)+len(h.faces) > 32768:
            return None
        candidate = stitch([loop], [([first], g), ([second], h)], surface.size)
        candidate.seams.clear()
        scores = [quad_quality([candidate.vertices[i] for i in f]) for f in candidate.faces]
        if min(scores) <= 1.e-6:
            return None
        return candidate
    except Problem as exc:
        if exc.args[0] not in ('outline', 'fold', 'seam', 'dense'):
            raise
        return None


def fill(loop, surface, settings, shared):
    amount, fixed, angle = settings
    blocks = patches(loop, angle)
    try:
        return _fill_blocks(loop, surface, amount, fixed, shared, blocks)
    except Problem as exc:
        if len(blocks) == 1 and exc.args[0] in ('fold', 'outline'):
            fallback = patches(loop, angle, allow_shallow_reflex=False)
            if len(fallback) > 1:
                return _fill_blocks(loop, surface, amount, fixed, shared, fallback)
        raise


def _fill_blocks(loop, surface, amount, fixed, shared, blocks):
    vertices, faces, indices = [], [], {}
    precision = surface.size*1.e-8
    counts = block_counts(loop,blocks,surface,amount,fixed,shared) if len(blocks)>1 else {}
    runs = {}

    def record(path, ids):
        offset = 0
        for a,b in zip(path,path[1:]):
            n = counts[edge(a,b)]
            run = tuple(ids[offset:offset+n+1])
            runs[a,b], runs[b,a] = run, run[::-1]
            offset += n

    def quantize(p):
        return tuple(int(round(v/precision)) for v in p)

    def vertex(p):
        key = quantize(p)
        if key not in indices:
            indices[key] = len(vertices)
            vertices.append(surface.closest(p))
        return indices[key]

    for bottom, right, top, left in blocks:
        if len(blocks) == 1:
            nx = ny = amount
            if not fixed:
                width = (surface_length(bottom,surface)+surface_length(top,surface))*.5
                height = (surface_length(left,surface)+surface_length(right,surface))*.5
                spacing = max(amount,sqrt(width*height/32000.))
                nx,ny = divisions(width,spacing),divisions(height,spacing)
            b, t, nx = aligned_sides(bottom, top[::-1], nx, shared, counts,surface)
            l, r, ny = aligned_sides(left[::-1], right, ny, shared, counts,surface)
        else:
            nx,ny = counts[edge(*bottom)],counts[edge(*right)]
            if len(faces)+nx*ny > 32768:
                raise Problem('dense')
            b, t = samples(bottom, nx), samples(top[::-1], nx)
            l, r = samples(left[::-1], ny), samples(right, ny)
        if len(faces)+nx*ny > 32768:
            raise Problem('dense')
        previous, col_left, col_right = [], [], []
        for j in range(ny+1):
            row = []
            v = j/ny
            for i in range(nx+1):
                u = i/nx
                # Coons interpolation subtracts the bilinear corner contribution.
                along = mix(b[i], t[i], v)
                across = mix(l[j], r[j], u)
                base = mix(mix(b[0], b[-1], u), mix(t[0], t[-1], u), v)
                if j in (0,ny):
                    p = b[i] if not j else t[i]
                elif i in (0,nx):
                    p = l[j] if not i else r[j]
                else:
                    p = add(along, sub(across, base))
                row.append(vertex(p))
                if i and j:
                    faces.append((previous[i-1], previous[i], row[i], row[i-1]))
            col_left.append(row[0])
            col_right.append(row[-1])
            if j == 0:
                record(bottom,row)
            if j == ny:
                record(top,row[::-1])
            previous = row
        record(left,col_left[::-1])
        record(right,col_right)
    first = [vertices[i] for i in faces[0]]
    if dot(normal(first), surface.normal(mean(first))) < 0:
        faces = [f[::-1] for f in faces]
    grid = Grid(vertices, faces)
    for a,b in pairs(loop):
        if len(blocks) == 1:
            rim = runs[a,b]
        else:
            mid = mix(a,b)
            rim = runs[a,mid][:-1]+runs[mid,b]
        grid.rims.append(rim)
        shared_path = shared.get((a,b))
        if shared_path and len(shared_path) == len(rim):
            for i,p in zip(rim, shared_path):
                vertices[i] = p
    grid.validate()
    return grid


# Face normals, not smoothed vertex normals. Refine the jump before accepting
# it so a smooth bend over several faces is not treated as a sharp feature.
SHARP = cos(radians(35.))


def crease_hit(surface, a, b, left, right, n, m):
    for _ in range(10):
        mid = mix(left, right)
        h = unit(surface.normal(mid))
        if dot(n,h) < dot(h,m):
            right,m = mid,h
        else:
            left,n = mid,h
    cosine = dot(n,m)
    if not -.985 < cosine < SHARP:
        return
    # Intersect the two local face planes. The nearest point to the chord
    # alone can jump from one side of the fold to the other, missing its edge.
    p,q = surface.closest(left), surface.closest(right)
    axis = unit(cross(n,m))
    direction = sub(m,mul(n,cosine))
    origin = add(p, mul(direction, dot(m,sub(q,p))/(1-cosine*cosine)))
    da,db = (length(cross(sub(v,origin),axis)) for v in (a,b))
    if not da+db:
        return
    along = mix(a,b,da/(da+db))
    tol = surface.size*2.e-6
    # At a faceted rim the chord can project beyond the current face.
    # Retry the two local contacts, one of which may be the rim vertex.
    for sample in (along,p,q):
        hit = add(origin,mul(axis,dot(sub(sample,origin),axis)))
        if (length(sub(hit,along)) <= length(sub(a,b)) and
                length(sub(surface.closest(hit),hit)) <= tol):
            return hit,axis,unit(sub(n,m))


def crease_hits(surface, a, b):
    if a == b or smooth_arc(surface,a,b,8):
        return []
    result = []
    prev = a
    n = unit(surface.normal(a))
    steps = max(8,min(64,int(64*length(sub(a,b))/surface.size)))
    for i in range(1,steps+1):
        p = mix(a,b,i/steps)
        m = unit(surface.normal(p))
        if dot(n,m) < SHARP:
            hit = crease_hit(surface,a,b,prev,p,n,m)
            if hit and (not result or length(sub(result[-1][0],hit[0])) > surface.size*2.e-6):
                result.append(hit)
        prev,n = p,m
    return result


def arc_guess(a, b, start, end, t):
    """Estimate a point at an arc fraction from the two end tangents."""
    line = unit(sub(b,a))
    u = start if dot(start,line) >= 0 else mul(start,-1.)
    v = end if dot(end,line) >= 0 else mul(end,-1.)
    bend = sub(u,v)
    half = acos(min(1., dot(add(u,v),line)*.5))
    if half < .05 or length(bend) < .1:
        return mix(a,b,t)
    angle = (2*t-1)*half
    outward = unit(sub(bend,mul(line,dot(bend,line))))
    scale = length(sub(b,a))/(2*sin(half))
    return add(mix(a,b),mul(add(mul(line,sin(angle)),
                                mul(outward,cos(angle)-cos(half))),scale))


def smooth_arc(surface, a, b, steps):
    """A long wall chord can project onto a nearby cap. Accept a curved
    alternative only if both the surface and its normals follow the arc."""
    if steps < 2:
        return
    n,m = unit(surface.normal(a)),unit(surface.normal(b))
    if not -.85 < dot(n,m) < SHARP:
        return
    chord = sub(b,a)
    line = unit(chord)
    if dot(n,line)*dot(m,line) >= 0:
        return
    u = unit(sub(line,mul(n,dot(n,line))))
    v = unit(sub(line,mul(m,dot(m,line))))
    if min(dot(u,line),dot(v,line)) < .3:
        return
    path = [a]
    for j in range(1,steps):
        t = j/steps
        guess = arc_guess(a,b,u,v,t)
        p = surface.closest(guess)
        if (length(sub(p,guess)) > .04*length(chord) or
                dot(unit(surface.normal(p)),unit(mix(n,m,t))) < .9):
            return
        path.append(p)
    return path+[b]


def crease_path(surface, a, b, first, last, steps):
    """Probe both sides of the predicted arc. A tangent alone is not a match."""
    axis,across = first
    other,end = last
    if dot(across,end) < 0:
        end = mul(end,-1.)
    span = length(sub(b,a))
    path = [a]
    for i in range(1,steps):
        t = i/steps
        p = arc_guess(a,b,axis,other,t)
        direction = unit(mix(across,end,t))
        for width in (.025,.08,.16):
            offset = mul(direction,span*width)
            l,r = sub(p,offset),add(p,offset)
            n,m = unit(surface.normal(l)),unit(surface.normal(r))
            if dot(n,m) < SHARP:
                hit = crease_hit(surface,l,r,l,r,n,m)
                if (hit and length(sub(hit[0],p)) <= 1.5*length(offset)
                        and abs(dot(hit[2],direction)) > .65
                        and abs(dot(hit[1],unit(sub(hit[0],path[-1])))) > .65):
                    path.append(hit[0])
                    break
        else:
            return
    return path+[b]


def build(loop, surface, settings, shared=None):
    """World spacing is a target. Try nearby counts before giving up a patch."""
    amount,fixed,angle = settings
    if not amount > 0 or (fixed and (amount != int(amount) or amount > 128)):
        raise Problem('spacing')
    if fixed:
        return _build(loop,surface,(int(amount),True,angle),shared)
    area = length(normal(loop))*len(loop)*.5
    spacing = max(amount,sqrt(area/32000.),max(length(sub(a,b)) for a,b in pairs(loop))/32768.)
    # Do not retry invalid outlines or host errors. A coarser grid can avoid
    # projected folds, while an extra row can resolve a tight corner.
    for factor in (1.,1.12,.88,1.35,.7,1.75,2.5,4.):
        try:
            return _build(loop,surface,(spacing*factor,False,angle),shared)
        except Problem as exc:
            failure = exc.args[0]
            if failure not in ('fold','dense','seam'):
                raise
    raise Problem(failure)


def _shared_crease_hits(surface, path, tol):
    """Recover sharp crease vertices directly from an existing shared rim path."""
    result = []
    n = unit(surface.normal(mix(path[0], path[1])))
    for k in range(1, len(path)-1):
        m = unit(surface.normal(mix(path[k], path[k+1])))
        if -.985 < dot(n, m) < SHARP:
            p = path[k]
            if not result or length(sub(result[-1][0], p)) > tol:
                result.append((p, unit(cross(n, m)), unit(sub(n, m))))
        n = m
    return result


def _build(loop, surface, settings, shared):
    """Split a boundary at paired sharp crossings, then weld the quad strips."""
    shared = dict(shared or {})
    amount,fixed,angle = settings
    expanded, marks, starts = [], {}, []
    tol = surface.size*2.e-6
    for a,b in pairs(loop):
        starts.append(len(expanded))
        expanded.append(a)
        path = shared.get((a,b))
        hits = crease_hits(surface,a,b)
        if path and len(path) > 2:
            span_tol = max(tol, min(length(sub(b,a))*.05, surface.size*5.e-4))
            snapped, last_idx = [], 0
            for p,axis,across in hits:
                if last_idx < len(path)-2:
                    idx = min(range(last_idx+1, len(path)-1),
                              key=lambda h:length(sub(path[h],p)))
                    if length(sub(path[idx],p)) <= span_tol:
                        snapped.append((path[idx],axis,across))
                        last_idx = idx
            hits = snapped or _shared_crease_hits(surface,path,tol)
        for p,axis,across in hits:
            if length(sub(p,a)) <= tol:
                p = a
            elif length(sub(p,b)) <= tol:
                p = b
            elif p != expanded[-1]:
                expanded.append(p)
            marks[p] = axis,across
    if len(marks) < 2:
        if len(loop)==5 and not marks:
            return pentagon(loop,surface,settings,shared)
        if len(loop)>=6 and not marks:
            result = concave_l_shape(loop,surface,settings,shared)
            if result is not None:
                return result
        return fill(loop,surface,settings,shared)

    # Match a crossing only to a compatible exit in the same piece. This
    # permits several parallel ridges and never inserts crossing diagonals.
    parts, cuts = [expanded], {}
    used = set()
    for a in expanded:
        if a not in marks or a in used:
            continue
        axis = marks[a][0]
        candidates = []
        for part in parts:
            if a not in part:
                continue
            i = part.index(a)
            for j,b in enumerate(part):
                if b not in marks or b in used or min(abs(i-j),len(part)-abs(i-j)) < 2:
                    continue
                line = unit(sub(b,a))
                alignment = min(abs(dot(axis,line)),abs(dot(marks[b][0],line)))
                if alignment > .3:
                    candidates.append((-alignment,length(sub(b,a)),part,i,j))
        for _,dist,part,i,j in sorted(candidates):
            b = part[j]
            x,y = sorted((i,j))
            first,second = part[x:y+1],part[y:]+part[:x+1]
            steps = max(2,amount if fixed else divisions(dist,amount))
            # With several cuts the next split can turn a non-quad into two
            # quads. Use the same even count throughout so both rims agree.
            if len(marks) > 2 or len(first) != 4 or len(second) != 4:
                steps += steps%2
            else:
                # Both strips share this row. A neighboring patch can
                # already prescribe a longer run on the opposite rim.
                for strip in (first,second):
                    opposite = shared.get((strip[1],strip[2]))
                    if opposite:
                        steps = max(steps,len(opposite)-1)
            path = crease_path(surface,a,b,marks[a],marks[b],steps)
            if path:
                parts.remove(part)
                parts.extend((first,second))
                cuts[a,b],cuts[b,a] = path,path[::-1]
                used.update((a,b))
                break
    if not cuts:
        return fill(loop,surface,settings,shared)
    shared.update(cuts)
    starts.append(len(expanded))
    # Split a pre-existing common rim at the very same crease samples.
    for (a,b),i,j in zip(pairs(loop),starts,starts[1:]):
        if j-i < 2 or (a,b) not in shared:
            continue
        path = shared[a,b]
        first = 0
        for k in range(i,j):
            p,q = expanded[k],expanded[(k+1)%len(expanded)]
            last = min(range(len(path)), key=lambda h:length(sub(path[h],q)))
            if last <= first or length(sub(path[last],q)) > tol:
                raise Problem('seam')
            shared[p,q] = path[first:last+1]
            shared[q,p] = shared[p,q][::-1]
            first = last
    grids = []
    total = 0
    for part in parts:
        local = {(a,b):shared[a,b] for a,b in pairs(part) if (a,b) in shared}
        local.update({(b,a):run[::-1] for (a,b),run in list(local.items())})
        g = fill(part,surface,settings,local)
        total += len(g.faces)
        if total > 32768:
            raise Problem('dense')
        grids.append(([part],g))
    grid = stitch([expanded],grids,surface.size)
    grid.pinned.update(i for run in grid.seams.values() for i in run)
    grid.seams = {}
    grid.rims = [tuple(v for run in grid.rims[i:j] for v in run[:-1])+(grid.rims[j-1][-1],)
                 for i,j in zip(starts,starts[1:])]
    return grid
