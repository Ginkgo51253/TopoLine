# -*- coding: utf-8 -*-
"""Blender-local multi-crease corner solver (3-way hard-edge apex).

Leaves src/topoline/ (shared with Max and Maya) 100% untouched. When a patch
encloses a hard corner where 3+ distinct crease axes meet (e.g. a cube corner),
the default paired-crossing matcher in geometry._build() can mistakenly pair
perpendicular creases and cut straight across the solid interior.

This module detects 3-way crease junctions analytically via least-squares line
intersection, places a pinned apex vertex directly on the true hard corner,
splits the patch into flat sub-patches along the real crease spokes, and
stitches them back with identical rims/pinned/seams structure.
"""
from math import fabs
from . import geometry as geo


def _solve_3x3(A, b):
    """Gaussian elimination with partial pivoting for a 3x3 linear system."""
    m = [[float(A[i][j]) for j in range(3)] + [float(b[i])] for i in range(3)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: fabs(m[r][col]))
        if fabs(m[piv][col]) < 1.0e-10:
            return None
        if piv != col:
            m[col], m[piv] = m[piv], m[col]
        div = m[col][col]
        for k in range(col, 4):
            m[col][k] /= div
        for r in range(3):
            if r == col:
                continue
            factor = m[r][col]
            if factor == 0.0:
                continue
            for k in range(col, 4):
                m[r][k] -= factor * m[col][k]
    return (m[0][3], m[1][3], m[2][3])


def _line_intersection_apex(items):
    """Least-squares point closest to 3D lines [(point, unit_axis), ...]."""
    A = [[0.0, 0.0, 0.0] for _ in range(3)]
    b = [0.0, 0.0, 0.0]
    for p, axis in items:
        ax = geo.unit(axis)
        # P = I - a a^T
        for i in range(3):
            for j in range(3):
                pij = (1.0 if i == j else 0.0) - ax[i] * ax[j]
                A[i][j] += pij
                b[i] += pij * p[j]
    return _solve_3x3(A, b)


def _point_to_line_dist(pt, origin, axis):
    d = geo.sub(pt, origin)
    proj = geo.dot(d, axis)
    perp = geo.sub(d, geo.mul(axis, proj))
    return geo.length(perp)


def _distinct_axes(items):
    """Check that crease axes span 3 independent directions (not parallel ridges)."""
    if len(items) != 3:
        return False
    a0, a1, a2 = (geo.unit(x[1]) for x in items)
    # Volume of parallelepiped formed by the 3 unit crease axes.
    vol = fabs(geo.dot(a0, geo.cross(a1, a2)))
    return vol > 0.25


def _expand_boundary(loop, surface, shared):
    """Mirror geometry._build's boundary expansion and crease mark detection."""
    expanded, marks, starts = [], {}, []
    tol = surface.size * 2.0e-6
    for a, b in geo.pairs(loop):
        starts.append(len(expanded))
        expanded.append(a)
        path = shared.get((a, b))
        hits = geo.crease_hits(surface, a, b)
        if path and len(path) > 2:
            span_tol = max(tol, min(geo.length(geo.sub(b, a)) * 0.05, surface.size * 5.0e-4))
            snapped, last_idx = [], 0
            for p, axis, across in hits:
                if last_idx < len(path) - 2:
                    idx = min(range(last_idx + 1, len(path) - 1),
                              key=lambda h: geo.length(geo.sub(path[h], p)))
                    if geo.length(geo.sub(path[idx], p)) <= span_tol:
                        snapped.append((path[idx], axis, across))
                        last_idx = idx
            hits = snapped or geo._shared_crease_hits(surface, path, tol)
        for p, axis, across in hits:
            if geo.length(geo.sub(p, a)) <= tol:
                p = a
            elif geo.length(geo.sub(p, b)) <= tol:
                p = b
            elif p != expanded[-1]:
                expanded.append(p)
            marks[p] = (axis, across)
    return expanded, marks, starts


def _compute_spoke_steps(spoke_points, sub_loops, shared, settings):
    """Choose segment count per crease spoke, matching opposite shared rims EXACTLY.

    If a pre-existing shared rim sits opposite a spoke in a quad sub-loop, the spoke
    MUST adopt that exact segment count (len(run) - 1) so geo.fill() preserves the
    neighbor's rim vertex-for-vertex and s.merge() welds watertightly.
    """
    amount, fixed, _angle = settings
    # Default count per spoke from spacing rule.
    apex = sub_loops[0][0]
    counts = {}
    for p in spoke_points:
        dist = geo.length(geo.sub(p, apex))
        counts[p] = max(2, int(amount) if fixed else geo.divisions(dist, amount))

    # Override strictly when an opposite rim is already prescribed by `shared`.
    locked = {}
    for part in sub_loops:
        if len(part) != 4:
            continue
        idx = part.index(apex)
        # Canonical order: [apex, p_a, corner, p_b]
        p_a = part[(idx + 1) % 4]
        corner = part[(idx + 2) % 4]
        p_b = part[(idx + 3) % 4]
        # Edge (p_a, corner) is opposite spoke (apex, p_b)
        run_a = shared.get((p_a, corner))
        if run_a and len(run_a) >= 2:
            need = len(run_a) - 1
            if p_b in locked and locked[p_b] != need:
                return None  # Conflicting shared rims; let paving handle transitions.
            locked[p_b] = need
            counts[p_b] = need
        # Edge (corner, p_b) is opposite spoke (apex, p_a)
        run_b = shared.get((corner, p_b))
        if run_b and len(run_b) >= 2:
            need = len(run_b) - 1
            if p_a in locked and locked[p_a] != need:
                return None
            locked[p_a] = need
            counts[p_a] = need
    return counts


def _try_three_way_corner(loop, surface, settings, shared):
    """Build a watertight 3-quad (or k-subpatch) hard-corner topology when possible."""
    shared = dict(shared or {})
    expanded, marks, starts = _expand_boundary(loop, surface, shared)
    if len(marks) != 3:
        return None
    ordered = [p for p in expanded if p in marks]
    if len(ordered) != 3:
        return None
    # Make sure none of the 3 hits collapsed onto the exact same vertex.
    tol = surface.size * 2.0e-6
    lines = [(p, geo.unit(marks[p][0])) for p in ordered]
    if not _distinct_axes(lines):
        return None

    apex_guess = _line_intersection_apex(lines)
    if apex_guess is None:
        return None
    # Verify apex actually lies on the mesh surface and near all 3 crease lines.
    max_span = max(geo.length(geo.sub(a, b)) for a, b in geo.pairs(expanded))
    if any(geo.length(geo.sub(apex_guess, p)) > max_span * 1.5 for p, _ in lines):
        return None
    if any(_point_to_line_dist(apex_guess, p, ax) > max(tol * 20.0, surface.size * 0.01) for p, ax in lines):
        return None
    apex = surface.closest(apex_guess)
    if geo.length(geo.sub(apex, apex_guess)) > max(tol * 20.0, surface.size * 0.01):
        return None
    if any(geo.length(geo.sub(apex, p)) <= tol * 4.0 for p, _ in lines):
        return None
    # Ensure apex is distinct from existing expanded boundary vertices.
    if any(geo.length(geo.sub(apex, p)) <= tol * 4.0 for p in expanded):
        return None

    # Split a pre-existing common rim at the very same crease samples (matching _build).
    starts_ext = starts + [len(expanded)]
    for (a, b), i, j in zip(geo.pairs(loop), starts_ext, starts_ext[1:]):
        if j - i < 2 or (a, b) not in shared:
            continue
        path = shared[(a, b)]
        first = 0
        for k in range(i, j):
            p, q = expanded[k], expanded[(k + 1) % len(expanded)]
            last = min(range(len(path)), key=lambda h: geo.length(geo.sub(path[h], q)))
            if last <= first or geo.length(geo.sub(path[last], q)) > tol * 5.0:
                return None
            shared[(p, q)] = path[first:last + 1]
            shared[(q, p)] = shared[(p, q)][::-1]
            first = last

    # Partition the boundary loop into 3 arcs between consecutive crease hits.
    hit_indices = [expanded.index(p) for p in ordered]
    n_exp = len(expanded)
    sub_loops = []
    for k in range(3):
        i0 = hit_indices[k]
        i1 = hit_indices[(k + 1) % 3]
        arc = [expanded[i0]]
        cur = (i0 + 1) % n_exp
        while cur != i1:
            arc.append(expanded[cur])
            cur = (cur + 1) % n_exp
        arc.append(expanded[i1])
        # Need at least one corner vertex between consecutive crease hits.
        if len(arc) < 3:
            return None
        sub_loops.append([apex] + arc)

    # Sample each spoke straight along its crease line with exact matching counts.
    spoke_counts = _compute_spoke_steps([p for p, _ in lines], sub_loops, shared, settings)
    if spoke_counts is None:
        return None
    spokes = {}
    for p, ax in lines:
        steps = spoke_counts[p]
        path = [apex]
        for s_i in range(1, steps):
            t = float(s_i) / float(steps)
            guess = geo.mix(apex, p, t)
            # Snap strictly onto the crease intersection line, falling back to closest().
            snapped = surface.closest(guess)
            if geo.length(geo.sub(snapped, guess)) > tol * 20.0:
                snapped = guess
            path.append(snapped)
        path.append(p)
        spokes[(apex, p)] = path
        spokes[(p, apex)] = path[::-1]
    shared.update(spokes)

    # Build each flat sub-patch independently.
    grids = []
    total = 0
    for part in sub_loops:
        local = {(a, b): shared[(a, b)] for a, b in geo.pairs(part) if (a, b) in shared}
        local.update({(b, a): run[::-1] for (a, b), run in list(local.items())})
        g = geo.fill(part, surface, settings, local)
        total += len(g.faces)
        if total > 32768:
            raise geo.Problem('dense')
        grids.append(([part], g))

    grid = geo.stitch([expanded], grids, surface.size)
    # Pin apex + all spoke crease seams so brushes/relax preserve the razor-sharp corner.
    grid.pinned.update(i for run in grid.seams.values() for i in run)
    apex_idx = next((i for i, v in enumerate(grid.vertices) if geo.length(geo.sub(v, apex)) <= tol * 4.0), None)
    if apex_idx is not None:
        grid.pinned.add(apex_idx)
    grid.seams = {}
    grid.rims = [
        tuple(v for run in grid.rims[i:j] for v in run[:-1]) + (grid.rims[j - 1][-1],)
        for i, j in zip(starts_ext, starts_ext[1:])
    ]
    return grid


_ORIG_BUILD = None
_ORIG_ROW_FRACTIONS = None
_ORIG_BRIDGE = None
_ACTIVE_SURFACE = None


def _detect_bridge_crease_count(surf, match, is_loop):
    """Return consistent hard-crease count across all columns of a straight bridge, or 0."""
    if not match or surf is None:
        return 0
    cols = len(match) - 1
    width = cols if is_loop else cols + 1
    if width <= 0:
        return 0
    tol = surf.size * 2.0e-6
    expected = None
    for p, q in match[:width]:
        raw = [h[0] for h in geo.crease_hits(surf, p, q)
               if geo.length(geo.sub(h[0], p)) > tol and geo.length(geo.sub(h[0], q)) > tol]
        if not raw:
            return 0
        count = len(raw)
        if expected is None:
            expected = count
        elif count != expected:
            return 0
    return expected if (expected and expected <= 8) else 0


def _patched_row_fractions(a, b, match, rule, amount, rows, trail, arcs, minimum=1):
    """Ensure straight ring/bridge strips allocate at least one row per hard crease."""
    surf = _ACTIVE_SURFACE
    if not trail and surf is not None:
        try:
            creases = _detect_bridge_crease_count(surf, match, bool(getattr(a, 'loop', False)))
            if creases > 0:
                needed = creases + 1
                if needed > minimum:
                    minimum = needed
                if rule == 2 and rows < needed:
                    rows = needed
        except Exception:
            pass
    return _ORIG_ROW_FRACTIONS(a, b, match, rule, amount, rows, trail, arcs, minimum)


def _patched_bridge(s, *args, **kwargs):
    global _ACTIVE_SURFACE
    prev = _ACTIVE_SURFACE
    _ACTIVE_SURFACE = getattr(s, 'surface', None)
    try:
        return _ORIG_BRIDGE(s, *args, **kwargs)
    finally:
        _ACTIVE_SURFACE = prev


def _patched_build(loop, surface, settings, shared=None):
    amount, fixed, angle = settings
    if amount > 0 and (not fixed or (amount == int(amount) and amount <= 128)):
        try:
            corner_grid = _try_three_way_corner(loop, surface, settings, shared)
        except geo.Problem:
            corner_grid = None
        except Exception:
            corner_grid = None
        if corner_grid is not None:
            return corner_grid
    return _ORIG_BUILD(loop, surface, settings, shared)


def install():
    """Install Blender-local crease enhancements onto this package only."""
    global _ORIG_BUILD, _ORIG_ROW_FRACTIONS, _ORIG_BRIDGE
    import sys
    pkg_name = __package__
    if _ORIG_BUILD is None:
        _ORIG_BUILD = geo.build
        geo.build = _patched_build
        for suffix in ('model', 'paving', 'joins', 'faces', 'transition', 'advanced'):
            mod = sys.modules.get(pkg_name + '.' + suffix)
            if mod is not None and getattr(mod, 'build', None) is _ORIG_BUILD:
                mod.build = _patched_build
    joins_mod = sys.modules.get(pkg_name + '.joins')
    if joins_mod is not None and _ORIG_ROW_FRACTIONS is None and hasattr(joins_mod, 'row_fractions'):
        _ORIG_ROW_FRACTIONS = joins_mod.row_fractions
        joins_mod.row_fractions = _patched_row_fractions
    if joins_mod is not None and _ORIG_BRIDGE is None and hasattr(joins_mod, 'bridge'):
        _ORIG_BRIDGE = joins_mod.bridge
        joins_mod.bridge = _patched_bridge
