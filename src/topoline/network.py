# -*- coding: utf-8 -*-
"""World-space guide intersection and local face walks, independent of the viewport."""
from __future__ import division
from math import atan2, ceil
from collections import defaultdict
from .geometry import (add, cross, dot, edge, length, mean, mix, mul,
                       pairs, sub, unit)


def drape(surface, path):
    result = [path[0]]
    for a, b in zip(path, path[1:]):
        steps = max(1, int(ceil(length(sub(a, b))*64/surface.size)))
        result.extend(surface.closest(mix(a, b, j/steps)) for j in range(1, steps))
        result.append(b)
    return result


def guide_paths(surface, points, lines, cache):
    result = {}
    for e in lines:
        a, b = (points[i] for i in e)
        old = cache.get(e)
        result[e] = old if old and old[0] == a and old[-1] == b else drape(surface, (a, b))
    return result


def bounds(path):
    return tuple((min(c), max(c)) for c in zip(*path))


def overlaps(left, right, tol):
    return all(a <= d+tol and c <= b+tol for (a, b), (c, d) in zip(left, right))


def intersect(a, b, c, d, tol):
    # Compare closest positions on finite segments in world space. A screen
    # intersection on the opposite wall of a thin model is not a junction.
    u, v, w = sub(b, a), sub(d, c), sub(a, c)
    uu, uv, vv = dot(u, u), dot(u, v), dot(v, v)
    if not uu or not vv:
        return False
    uw, vw = dot(u, w), dot(v, w)
    det = uu*vv-uv*uv
    if det <= uu*vv*1.e-10:
        if length(cross(w, u)) > tol*length(u):
            return False
        t, s = -uw/uu, (uv-uw)/uu
        return max(t, s) >= 0 and min(t, s) <= 1
    t, s = (uv*vw-vv*uw)/det, (uu*vw-uv*uw)/det
    if not (-1.e-5 <= t <= 1.00001 and -1.e-5 <= s <= 1.00001):
        return False
    delta = sub(add(w, mul(u, t)), mul(v, s))
    return dot(delta, delta) <= tol*tol


def crossings(paths, size, focus=None):
    if len(paths) < 2:
        return set()
    tol = size*1.e-5
    boxes = {e: bounds(path) for e, path in paths.items()}
    segments = {}
    bad = set()
    active = []
    for e in sorted(paths, key=lambda k: boxes[k][0][0]):
        active = [k for k in active if boxes[k][0][1]+tol >= boxes[e][0][0]]
        for k in active:
            if focus is not None and e not in focus and k not in focus:
                continue
            if not overlaps(boxes[e], boxes[k], tol):
                continue
            shared = set(e).intersection(k)
            if shared:
                # Two edges incident on the same vertex may turn but not double back.
                i = next(iter(shared))
                u, v = [unit(sub(paths[key][1],paths[key][0])) if i == key[0] else
                        unit(sub(paths[key][-2],paths[key][-1])) for key in (e, k)]
                if dot(u, v) > 1.-1.e-10:
                    bad.update((k,e))
                continue
            for key in (e, k):
                if key not in segments:
                    path = paths[key]
                    segments[key] = [(a,b,bounds((a,b))) for a,b in zip(path,path[1:])]
            if any(overlaps(ab, cd, tol) and intersect(a,b,c,d,tol)
                   for a,b,ab in segments[k] for c,d,cd in segments[e]):
                bad.update((k,e))
        active.append(e)
    return bad


def enclosed(points, lines, surface, last):
    """Only the two sides of the final edge can have just become bounded."""
    fan = defaultdict(set)
    for a, b in lines:
        fan[a].add(b)
        fan[b].add(a)
    leaves = [i for i in fan if len(fan[i]) < 2]
    while leaves:
        i = leaves.pop()
        for j in fan.pop(i, ()):
            fan[j].remove(i)
            if len(fan[j]) == 1:
                leaves.append(j)
    if last[0] not in fan or last[1] not in fan:
        return []
    normals, fans = {}, {}

    def axis(i):
        if i not in normals:
            normals[i] = unit(surface.normal(points[i]))
        return normals[i]

    def turn(a, b):
        if b not in fans:
            n = axis(b)
            x = unit(cross(n, (0,1,0) if abs(n[0]) > .8 else (1,0,0)))
            y = cross(n, x)
            def angle(i):
                direction = sub(points[i], points[b])
                return atan2(dot(direction,y), dot(direction,x))
            fans[b] = sorted(fan[b], key=angle)
        ring = fans[b]
        return ring[ring.index(a)-1]

    result = []
    for start, other in (last, last[::-1]):
        loop, seen = [start], {start}
        a, b = start, other
        while b not in seen:
            loop.append(b)
            seen.add(b)
            a, b = b, turn(a,b)
        if b != start or len(loop) < 3 or turn(a,b) != other:
            continue
        center = mean([points[i] for i in loop])
        signed = sum(dot(cross(sub(points[i],center), sub(points[j],center)),
                         add(axis(i),axis(j))) for i,j in pairs(loop))
        if signed > 0:
            result.append(loop)
    return result
