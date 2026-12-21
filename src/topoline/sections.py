# -*- coding: utf-8 -*-
"""Closed sections adapted from the local PatchFlow surface loop finder."""
from __future__ import division
import math
from collections import defaultdict
from itertools import chain

from .geometry import (Problem, add, sub, mul as scale, dot, cross, mix, unit, path_length,
                       edge, pairs, samples as resample, normal as normal_vector)


def dist2(a, b):
    v = sub(a, b)
    return dot(v, v)


def _point_tri_dist2(p, a, b, c):
    """Squared distance from point p to triangle (a, b, c) and the closest point."""
    ab, ac, ap = sub(b, a), sub(c, a), sub(p, a)
    d1, d2 = dot(ab, ap), dot(ac, ap)
    if d1 <= 0. and d2 <= 0.:
        return dist2(p, a), a
    bp = sub(p, b)
    d3, d4 = dot(ab, bp), dot(ac, bp)
    if d3 >= 0. and d4 <= d3:
        return dist2(p, b), b
    vc = d1*d4 - d3*d2
    if vc <= 0. and d1 >= 0. and d3 <= 0.:
        v = d1 / (d1 - d3)
        q = add(a, scale(ab, v))
        return dist2(p, q), q
    cp = sub(p, c)
    d5, d6 = dot(ab, cp), dot(ac, cp)
    if d6 >= 0. and d5 <= d6:
        return dist2(p, c), c
    vb = d5*d2 - d1*d6
    if vb <= 0. and d2 >= 0. and d6 <= 0.:
        w = d2 / (d2 - d6)
        q = add(a, scale(ac, w))
        return dist2(p, q), q
    va = d3*d6 - d5*d4
    if va <= 0. and (d4 - d3) >= 0. and (d5 - d6) >= 0.:
        w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        q = add(b, scale(sub(c, b), w))
        return dist2(p, q), q
    denom = 1. / (va + vb + vc)
    v, w = vb * denom, vc * denom
    q = add(a, add(scale(ab, v), scale(ac, w)))
    return dist2(p, q), q


def _jacobi_axes(cov):
    """Eigenvalues (ascending) and unit eigenvectors of a 3x3 symmetric matrix."""
    a = [list(row) for row in cov]
    vecs = [[1., 0., 0.], [0., 1., 0.], [0., 0., 1.]]
    for _ in range(18):
        p, q, best = 0, 1, abs(a[0][1])
        for i, j in ((0, 2), (1, 2)):
            if abs(a[i][j]) > best:
                p, q, best = i, j, abs(a[i][j])
        if best < 1.e-12:
            break
        app, aqq, apq = a[p][p], a[q][q], a[p][q]
        tau = (aqq - app) / (2. * apq)
        t = (1. / (tau + math.sqrt(1. + tau*tau))) if tau >= 0. else (-1. / (-tau + math.sqrt(1. + tau*tau)))
        c = 1. / math.sqrt(1. + t*t)
        s = t * c
        a[p][p] = app - t * apq
        a[q][q] = aqq + t * apq
        a[p][q] = a[q][p] = 0.
        for r in range(3):
            if r != p and r != q:
                arp, arq = a[r][p], a[r][q]
                a[r][p] = a[p][r] = c * arp - s * arq
                a[r][q] = a[q][r] = s * arp + c * arq
        for r in range(3):
            vp, vq = vecs[r][p], vecs[r][q]
            vecs[r][p] = c * vp - s * vq
            vecs[r][q] = s * vp + c * vq
    pairs_ev = sorted((a[i][i], (vecs[0][i], vecs[1][i], vecs[2][i])) for i in range(3))
    return [(val, unit(vec)) for val, vec in pairs_ev]


def _plane_cuts(pts, axis, offset, eps):
    """Two transverse hits, each indexed by its fractional edge position."""
    cuts = []
    for i, (a, b) in enumerate(pairs(pts)):
        da, db = a[axis]-offset, b[axis]-offset
        if abs(da) <= eps:
            prev = pts[i-1][axis]-offset
            if abs(prev) <= eps or abs(db) <= eps or prev*db >= 0.:
                return []  # Touch or coincident edge. No unique pair of anchors.
        if (da < 0.) != (db < 0.):
            t = da/(da-db)
            cuts.append(((i+t) % len(pts), mix(a,b,t), axis))
            if len(cuts) > 2:
                return []
    return sorted(cuts) if len(cuts) == 2 else []


def _arcs(pts, cuts):
    for (a,p,_), (b,q,_) in pairs(cuts):
        start, end = int(a)+1, int(math.ceil(b))
        inside = pts[start:end] if a < b else pts[start:]+pts[:end]
        yield [p]+inside+[q]


def _mirror_error(pts, cuts, axis, offset, tolerance):
    # Compare corresponding positions, independently of the triangulation
    # and requested point count. Reject both local spikes and systematic drift.
    left, right = _arcs(pts,cuts)
    a, b = path_length(left), path_length(right)
    if min(a,b) <= 0. or abs(a-b) > .02*(a+b):
        return None
    steps = 64
    errors = []
    for p,q in zip(resample(left,steps),resample(right[::-1],steps)):
        reflected = list(p)
        reflected[axis] = 2.*offset-p[axis]
        errors.append(dist2(reflected,q))
    rms = math.sqrt(sum(errors)/len(errors))
    if max(errors) <= tolerance*tolerance and rms <= .5*tolerance:
        return rms


class AlignedRing(list):
    """Canonical winding and first anchor identify columns on successive cuts."""
    def __init__(self, points, axis, planes):
        list.__init__(self,points)
        self.axis = axis
        self.planes = planes

    def anchors(self):
        return self[::len(self)//(2*len(self.planes))]


def _mirror_samples(pts, count, normal, center, eps, required=()):
    """Repartition the winning contour only. Keep the original cut and surface."""
    k = max(range(3),key=lambda i:abs(normal[i]))
    if count % 2 or abs(normal[k]) < math.cos(math.radians(2.)):
        return None
    # A hit on a triangle edge can occur twice, including across the seam.
    pts = [p for p,q in pairs(pts) if dist2(p,q) > (4.*eps)**2]
    if len(pts) < 3:
        return None
    axes = ((k+1)%3,(k+2)%3)
    bounds = [(min(p[i] for p in pts),max(p[i] for p in pts)) for i in axes]
    span = max(hi-lo for lo,hi in bounds)
    matches = []
    for i,(lo,hi) in zip(axes,bounds):
        if required and i not in required:
            continue
        mid = center[i]
        tol = min(.02*span,.05*(hi-lo))
        if not lo < mid < hi or abs((hi-mid)-(mid-lo)) > tol:
            continue
        cuts = _plane_cuts(pts,i,mid,eps)
        if cuts:
            error = _mirror_error(pts,cuts,i,mid,tol)
            if error is not None:
                matches.append((round(error/span,6),i,cuts))
    if not matches:
        return None
    # Prefer the best plane, with a stable world-axis tie break on round tubes.
    cuts = min(matches)[2]
    if len(matches) == 2 and count % 4 == 0:
        both = sorted(matches[0][2]+matches[1][2])
        if all(a[2] != b[2] and dist2(a[1],b[1]) > eps*eps for a,b in pairs(both)):
            cuts = both
    # Stabilize the first point and winding when the cursor changes triangles.
    along = axes[0] if len(cuts) == 4 or cuts[0][2] == axes[1] else axes[1]
    first = max(range(len(cuts)),key=lambda j:cuts[j][1][along])
    cuts = cuts[first:]+cuts[:first]
    result = []
    for arc in _arcs(pts,cuts):
        result.extend(resample(arc,count//len(cuts))[:-1])
    if normal_vector(result)[k] < 0.:
        result[1:] = result[:0:-1]
    planes = tuple(sorted(set(cut[2] for cut in cuts)))
    if required and planes != required:
        return None
    ring = AlignedRing(result,k,planes)
    return ring, ring.anchors()


class SurfaceLoopFinder(object):
    """Compute a natural closed cross-section loop at a mesh surface point."""

    def __init__(self, points, triangles, center=None):
        self.points = points
        self.triangles = triangles
        bounds = [(min(p[i] for p in points),max(p[i] for p in points))
                  for i in range(3)] if points else []
        self.span = max(hi-lo for lo,hi in bounds) if bounds else 0.
        self.center = center if center is not None else tuple((lo+hi)*.5 for lo,hi in bounds)
        if not self.span:
            raise Problem('invalid')
        self.eps = self.span * 1.e-7
        self.tri_normals = []
        self.tri_areas = []
        self.tri_centers = []
        self.edge_tris = defaultdict(list)
        # Index triangle bounds, not just vertices. A coarse triangle can lie
        # under the pointer even when all nearby vertices belong to another shell.
        self.cell_size = self.span / min(96., max(16., math.sqrt(len(triangles)/24.)))
        self.cells = defaultdict(list)
        self.large_faces = []
        for fi, (i0, i1, i2) in enumerate(triangles):
            a, b, c = points[i0], points[i1], points[i2]
            n = cross(sub(b, a), sub(c, a))
            area2 = math.sqrt(dot(n, n))
            self.tri_areas.append(area2 * .5)
            self.tri_normals.append(scale(n, 1./area2) if area2 > 1.e-12 else (0., 0., 1.))
            self.tri_centers.append(scale(add(a, add(b, c)), 1./3.))
            if area2 <= 1.e-12:
                continue  # Collapsed triangles cannot determine a section.
            for u, v in ((i0, i1), (i1, i2), (i2, i0)):
                self.edge_tris[edge(u, v)].append(fi)
            lo = self._key(tuple(min(v)-self.eps for v in zip(a, b, c)))
            hi = self._key(tuple(max(v)+self.eps for v in zip(a, b, c)))
            if (hi[0]-lo[0]+1)*(hi[1]-lo[1]+1)*(hi[2]-lo[2]+1) > 128:
                self.large_faces.append(fi)
                continue
            for x in range(lo[0], hi[0]+1):
                for y in range(lo[1], hi[1]+1):
                    for z in range(lo[2], hi[2]+1):
                        self.cells[x, y, z].append(fi)

    def _key(self, p):
        s = self.cell_size
        return (int(math.floor(p[0]/s)), int(math.floor(p[1]/s)), int(math.floor(p[2]/s)))

    def _seed_triangle(self, p):
        if not self.triangles:
            return None, p
        cx, cy, cz = self._key(p)
        cand_tris = self.cells.get((cx, cy, cz), []) + self.large_faces
        if not cand_tris:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        cand_tris.extend(self.cells.get((cx+dx, cy+dy, cz+dz), ()))
        best_d, best_fi, best_q = float('inf'), None, p
        pts = self.points
        for fi in sorted(set(cand_tris)):
            i0, i1, i2 = self.triangles[fi]
            d, q = _point_tri_dist2(p, pts[i0], pts[i1], pts[i2])
            if d < best_d:
                best_d, best_fi, best_q = d, fi, q
        return best_fi, best_q

    def _local_patch(self, seed_fi, p0, radius, limit=160):
        visited = set([seed_fi])
        queue = [seed_fi]
        head = 0
        r2 = radius * radius
        while head < len(queue) and len(visited) < limit:
            fi = queue[head]
            head += 1
            i0, i1, i2 = self.triangles[fi]
            for u, v in ((i0, i1), (i1, i2), (i2, i0)):
                for nb in self.edge_tris[edge(u, v)]:
                    if nb not in visited and (len(visited) < 8 or dist2(self.tri_centers[nb], p0) <= r2):
                        visited.add(nb)
                        queue.append(nb)
        return queue

    def _patch_axes(self, patch, p0, radius):
        cov = [[0., 0., 0.], [0., 0., 0.], [0., 0., 0.]]
        mean = (0., 0., 0.)
        total_area = 0.
        for fi in patch:
            # Fade out the outer faces to avoid abrupt flips at a patch boundary.
            area = self.tri_areas[fi] / (1.+dist2(self.tri_centers[fi], p0)/(radius*radius))**2
            if area <= 1.e-12:
                continue
            n = self.tri_normals[fi]
            mean = add(mean, scale(n, area))
            total_area += area
            for r in range(3):
                for c in range(3):
                    cov[r][c] += area * n[r] * n[c]
        if total_area > 1.e-12:
            # On a tapered tube all normals have a common axial component.
            # Centering removes it, while the raw moment also works on flat facets.
            mean = scale(mean, 1./total_area)
            raw = [[v/total_area for v in row] for row in cov]
            centered = [[raw[i][j]-mean[i]*mean[j] for j in range(3)] for i in range(3)]
            axes = _jacobi_axes(centered)
            if axes[1][0] > max(1.e-7, 20.*axes[0][0]):
                yield axes[0][1]
            axes = _jacobi_axes(raw)
            if axes[1][0] > 1.e-7:
                yield axes[0][1]
                if axes[1][0] < 1.5*axes[0][0]:
                    # Inner elbows may have similar curvature in both directions.
                    yield axes[1][1]

    def _local_axes(self, seed_fi, p0):
        radius = max(self.span * .08, math.sqrt(self.tri_areas[seed_fi]) * 3.)
        for size, limit in ((radius, 160), (radius*2., 384)):
            for axis in self._patch_axes(self._local_patch(seed_fi, p0, size, limit), p0, size):
                yield axis

    def _fallback_axes(self, seed_fi):
        seed_n = self.tri_normals[seed_fi]
        for fallback in ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.)):
            t = unit(cross(seed_n, fallback))
            if dot(t, t) > .5:
                yield t
            yield fallback

    def _trace_loop(self, seed_fi, p0, normal, boundary=None):
        pts, tris = self.points, self.triangles
        eps = self.eps
        cache = {}

        def sdist(vi):
            if vi not in cache:
                d = dot(sub(pts[vi], p0), normal)
                # An extrusion has an exact requested station. Vertices on
                # its plane belong to the forward side, without nudging them.
                cache[vi] = d if boundary is not None or abs(d) >= eps else eps
            return cache[vi]

        def crossing_edges(fi):
            i0, i1, i2 = tris[fi]
            d0, d1, d2 = sdist(i0), sdist(i1), sdist(i2)
            out = []
            for u, du, v, dv in ((i0, d0, i1, d1), (i1, d1, i2, d2), (i2, d2, i0, d0)):
                if (du >= 0.) != (dv >= 0.):
                    t = du / (du - dv)
                    out.append((edge(u, v), mix(pts[u], pts[v], t)))
            return out

        start_fi = seed_fi
        edges = crossing_edges(start_fi)
        if len(edges) != 2:
            # Find a crossing triangle in the immediate neighborhood.
            seen, queue = set([seed_fi]), [seed_fi]
            head, found = 0, None
            while head < len(queue) and head < 24:
                fi = queue[head]
                head += 1
                ce = crossing_edges(fi)
                if len(ce) == 2:
                    found, edges = fi, ce
                    break
                i0, i1, i2 = tris[fi]
                for u, v in ((i0, i1), (i1, i2), (i2, i0)):
                    for nb in self.edge_tris[edge(u, v)]:
                        if nb not in seen:
                            seen.add(nb)
                            queue.append(nb)
            if found is None:
                return None
            start_fi = found

        curr_fi = start_fi
        prev_edge, first_pt = edges[0]
        curr_edge, curr_pt = edges[1]
        loop_pts = [first_pt, curr_pt]
        # Integrate along the actual section, so a densely tessellated bevel
        # does not outweigh a long, smooth part of the same contour.
        perimeter = math.sqrt(dist2(first_pt, curr_pt))
        tilt = perimeter * dot(self.tri_normals[start_fi], normal)**2
        max_steps = min(max(len(tris) * 2, 64), 8000)
        for _ in range(max_steps):
            if boundary is not None:
                boundary.discard(curr_fi)
            nbs = [nb for nb in self.edge_tris[curr_edge] if nb != curr_fi]
            if len(nbs) != 1:
                return None  # Open edge or ambiguous non-manifold branch.
            next_fi = nbs[0]
            if next_fi == start_fi:
                if curr_edge != prev_edge:
                    return None
                break
            ce = crossing_edges(next_fi)
            if len(ce) != 2:
                return None
            (e0, q0), (e1, q1) = ce
            if e0 == curr_edge:
                next_edge, next_pt = e1, q1
            elif e1 == curr_edge:
                next_edge, next_pt = e0, q0
            else:
                return None
            curr_fi, curr_edge = next_fi, next_edge
            length = math.sqrt(dist2(next_pt, loop_pts[-1]))
            if length > eps:
                perimeter += length
                tilt += length * dot(self.tri_normals[next_fi], normal)**2
                loop_pts.append(next_pt)
        else:
            return None
        if dist2(loop_pts[0], loop_pts[-1]) <= eps * eps:
            loop_pts.pop()
        if len(loop_pts) < 3 or perimeter <= self.span * 1.e-5:
            return None
        if boundary is not None:
            # A second loop at the far end of the swept band indicates a fork.
            return None if boundary else (loop_pts,perimeter,tilt/perimeter)
        # Start arc-length sampling at the cursor, not a triangulation edge.
        # A neighboring triangle is valid only if the section passes the hit.
        if start_fi == seed_fi:
            return [p0] + loop_pts[1:] + loop_pts[:1], perimeter, tilt/perimeter
        d, k = min((dist2(p0, q), k) for k, q in enumerate(loop_pts))
        if d <= (4.*eps)**2:
            return [p0] + loop_pts[k+1:] + loop_pts[:k], perimeter, tilt/perimeter
        # On a coplanar mesh rim the hit can be in the middle of an edge
        # traced from the neighboring face, far from either end of that edge.
        for k,(a,b) in enumerate(pairs(loop_pts)):
            v = sub(b,a)
            along = dot(sub(p0,a),v)
            if 0. < along < dot(v,v) and dist2(p0,mix(a,b,along/dot(v,v))) <= (4.*eps)**2:
                return [p0] + loop_pts[k+1:] + loop_pts[:k+1], perimeter, tilt/perimeter

    def follow_ring(self, seed, axis, start, end, count, planes):
        """Follow only the connected strip between cuts, never a nearby shell."""
        sign = 1. if end > start else -1.
        low, high = sign*start,sign*end
        if seed is None or high-low <= self.eps:
            raise Problem('ring_end')
        pending, seen, boundary = [seed], {seed}, set()
        while pending:
            fi = pending.pop()
            a,b,c = self.triangles[fi]
            for u,v in ((a,b),(b,c),(c,a)):
                x,y = sign*self.points[u][axis],sign*self.points[v][axis]
                if x > y:
                    x,y = y,x
                if y < low-4.*self.eps or x >= high:
                    continue
                if y >= high:
                    boundary.add(fi)
                faces = self.edge_tris[edge(u,v)]
                if len(faces)!=2 and y > low+self.eps:
                    raise Problem('ring_end')
                for nb in faces:
                    if nb not in seen:
                        seen.add(nb)
                        pending.append(nb)
        if not boundary:
            raise Problem('ring_end')
        seed = min(boundary)
        n = tuple(sign if i==axis else 0. for i in range(3))
        contour = self._trace_loop(seed,scale(n,high),n,boundary)
        if not contour:
            raise Problem('ring_end')
        aligned = _mirror_samples(contour[0],count,n,self.center,self.eps,planes)
        if not aligned:
            raise Problem('ring_end')
        return aligned[0],seed

    def find_loop(self, p, count, previous=(), direction=0, axis=None, mirror=True, anchors=None):
        """0 ranks sections, 1 follows the last loop, 2..4 lock X/Y/Z, 5 locks a drag axis."""
        seed_fi, p0 = self._seed_triangle(p)
        if seed_fi is None:
            return None
        prior = unit(normal_vector(previous)) if previous else None
        if prior and dot(prior, prior) < .5:
            prior = None
        fixed = None
        if direction == 5:
            if not axis or not dot(axis, axis):
                return None
            fixed = unit(axis)
        elif direction >= 2:
            fixed = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))[direction-2]
        candidates = [fixed] if fixed else chain([prior] if prior else (),
                                                  self._local_axes(seed_fi, p0),
                                                  [None], self._fallback_axes(seed_fi))
        best, score, tried = None, float('inf'), []
        for normal in candidates:
            # Only try fallback axes when the local fit is poor.
            if normal is None:
                if score < .04:
                    break
                continue
            if any(abs(dot(n, normal)) > .999999 for n in tried):
                continue
            if prior and direction == 1 and abs(dot(prior,normal)) < .7071:
                continue
            tried.append(normal)
            result = self._trace_loop(seed_fi, p0, normal)
            if not result:
                continue
            pts, perimeter, tilt = result
            if tilt > .95:
                continue  # Grazing a tip can produce a tiny spurious contour.
            # Small values indicate a perpendicular cut. Prefer a parallel
            # continuation but allow the axis to turn around a bend.
            cost = tilt
            if prior and not fixed:
                cost += .12 * (1. - abs(dot(prior, normal)))
                side = [dot(sub(q, p0), normal) for q in previous]
                if min(side) < -4.*self.eps and max(side) > 4.*self.eps:
                    cost += 1.
            if cost >= score:
                continue
            samples = resample(pts + [pts[0]], count)[:-1]
            area2 = abs(sum(dot(cross(sub(a, p0), sub(b, p0)), normal)
                            for a, b in pairs(samples)))
            compactness = 2.*math.pi*area2/(perimeter*perimeter)
            if compactness < .001:
                continue
            cost += .08 * (1. - compactness)
            if cost < score:
                best, score = samples, cost
                contour, cut_normal = pts, normal
                if tilt < 1.e-9 and (not prior or abs(dot(prior, normal)) > .999999):
                    break
        if best and mirror and direction in (0,2,3,4):
            aligned = _mirror_samples(contour,count,cut_normal,self.center,self.eps)
            if aligned:
                best, marks = aligned
                if anchors is not None:
                    anchors.extend(marks)
        return best
