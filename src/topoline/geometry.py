# -*- coding: utf-8 -*-
from __future__ import division
from math import acos, degrees, sqrt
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
    """Project along the dominant normal and validate a simple boundary."""
    n = normal(loop)
    k = max(range(3), key=lambda i: abs(n[i]))
    if not abs(n[k]) > 0:
        raise Problem('outline')
    xy = [(p[(k+1)%3], p[(k+2)%3]*(1 if n[k] > 0 else -1)) for p in loop]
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


def patches(loop, angle):
    xy = planar(loop)
    turns = []
    reflex = False
    for i, b in enumerate(loop):
        a, c = loop[i-1], loop[(i+1) % len(loop)]
        cosine = dot(unit(sub(b, a)), unit(sub(c, b)))
        turn = degrees(acos(max(-1., min(1., cosine))))
        if orient(xy[i-1], xy[i], xy[(i+1) % len(xy)]) < 0:
            reflex = True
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
    if len(corners) == 4 and not reflex:
        return [[(loop+loop)[i:(j if j > i else j+len(loop))+1]
                 for i, j in pairs(corners)]]
    blocks = []
    # Each convex polygon (each ear in a concave outline) has a shared
    # centre, with one quad block from each corner to the two edge midpoints.
    for ids in (ears(xy) if reflex else [range(len(loop))]):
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
        self.neighbors = defaultdict(set)
        self.edges = set()
        for face in faces:
            for a, b in pairs(face):
                self.neighbors[a].add(b)
                self.neighbors[b].add(a)
                self.edges.add(edge(a, b))
        self.version = 0

    def relax(self, surface, center, radius, strength, visible, pinned=()):
        if not strength:
            return self
        updated = {}
        for i, p in enumerate(self.vertices):
            d = sub(center, p)
            if i in pinned or dot(d, d) > radius*radius or not visible(p):
                continue
            target = mean([self.vertices[j] for j in self.neighbors[i]])
            updated[i] = surface.closest(mix(p, target, strength))
        if updated:
            self.validate(updated)
            changed = copy(self)
            changed.vertices = self.vertices[:]
            for i, p in updated.items():
                changed.vertices[i] = p
            changed.version += 1
            return changed
        return self

    def validate(self, updates=None):
        for face in self.faces:
            if updates is not None and not any(i in updates for i in face):
                continue
            pts = [self.vertices[i] for i in face]
            if updates is not None:
                before = normal(pts)
                pts = [updates.get(i, self.vertices[i]) for i in face]
                if dot(before, normal(pts)) <= 0:
                    raise Problem('fold')
            a, b, c, d = pts
            ac = sub(c, a)
            if not dot(cross(sub(b, a), ac), cross(ac, sub(d, a))) > 0:
                raise Problem('fold')


def aligned_sides(first, second, nominal, shared, counts):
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
            result.extend(samples([a,b], n)[1:])
        return result

    return side(sides[0]), side(sides[1]), total


def build(loop, surface, settings, shared=None):
    count, fixed, angle = settings
    shared = shared or {}
    blocks = patches(loop, angle)
    vertices, faces, indices = [], [], {}
    precision = surface.size*1.e-8
    counts, runs = {}, {}

    def record(path, ids):
        offset = 0
        for a,b in zip(path,path[1:]):
            n = counts[edge(a,b)] if len(blocks) == 1 else half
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

    if len(blocks) > 1:
        known = [len(path)-1 for path in shared.values() if len(path)%2]
        half = (known[0]//2 if known and min(known) == max(known) else max(1, (count+1)//2))

    for bottom, right, top, left in blocks:
        nx = ny = count
        if len(blocks) > 1:
            nx = ny = half
        elif not fixed:
            width = path_length(bottom)+path_length(top)
            height = path_length(left)+path_length(right)
            nx = max(1, int(round(width*count/max(width, height))))
            ny = max(1, int(round(height*count/max(width, height))))
        if len(blocks) == 1:
            b, t, nx = aligned_sides(bottom, top[::-1], nx, shared, counts)
            l, r, ny = aligned_sides(left[::-1], right, ny, shared, counts)
        else:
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
