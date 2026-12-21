# -*- coding: utf-8 -*-
"""Quad strips with prescribed boundary samples. No host or sketch mutations."""
from __future__ import division
from bisect import bisect_right
from .geometry import (Grid, Problem, add, sub, length, mix, mean, normal, dot, edge,
                       quad_quality, pairs, patches, crease_hits,
                       surface_length, divisions, aligned_sides)


def levels(m,n):
    """Grow in stages, leaving a regular sample between adjacent diamonds."""
    lo,hi = sorted((m,n))
    if lo < 1 or hi > 32768:
        raise Problem('dense')
    counts = [lo]
    while hi-lo >= 2:
        lo += 2*min(max(1,lo//2),(hi-lo)//2)
        counts.append(lo)
    if lo != hi:
        counts.append(hi)
    return counts


def interpolate(line,t):
    u = max(0.,min(1.,t))*(len(line)-1)
    j = min(len(line)-2,int(u))
    return mix(line[j],line[j+1],u-j)


def parameterize(line):
    distances = [0.]
    for a,b in zip(line,line[1:]):
        distances.append(distances[-1]+length(sub(b,a)))
        if distances[-1] <= distances[-2]:
            raise Problem('outline')
    return [d/distances[-1] for d in distances]


def at(line,params,t):
    j = min(len(line)-2,max(0,bisect_right(params,t)-1))
    return mix(line[j],line[j+1],(t-params[j])/(params[j+1]-params[j]))


def lattice(m,n,rows):
    counts = levels(m,n)
    minimum = len(counts)+1
    if rows < minimum:
        raise Problem('transition_rows',minimum)
    # The first and last bands keep singularities off the two input rims.
    changes = {1+int(k*(rows-1)/len(counts)+.5):size
               for k,size in enumerate(counts[1:],1)}
    uv,faces,start,end = [],[],[],[]
    size = m
    for j in range(rows+1):
        old = size
        size = changes.get(j,size)
        if len(faces)+size > 32768:
            raise Problem('dense')
        row = list(range(len(uv),len(uv)+size+1))
        uv.extend((i/size,j/rows) for i in range(size+1))
        start.append(row[0])
        if j == 0:
            first = row
        else:
            groups = (size-old)//2
            centers = set(int((i+.5)*old/groups+.5) for i in range(groups))
            odd = (size-old)%2
            k = 0
            for i in range(old-odd):
                faces.append((prev[i],prev[i+1],row[k+1],row[k]))
                k += 1
                if i+1 in centers:
                    faces.append((prev[i+1],row[k+2],row[k+1],row[k]))
                    k += 2
            if odd:
                # Pay for one extra segment on the free end rail. Its extra
                # point has an interior edge, avoiding a collinear quad corner.
                extra = len(uv)
                uv.append((1.,(j-.5)/rows))
                end.append(extra)
                faces.extend(((prev[-2],prev[-1],extra,row[-3]),
                              (extra,row[-1],row[-2],row[-3])))
        end.append(row[-1])
        prev = row
    return Grid(uv,faces),[first,row,start,end]


def weave(surface,a,b,c,d):
    """A and B run in the same direction. C and D run from A to B."""
    swap = len(a)>len(b)
    if swap:
        a,b,c,d = b,a,c[::-1],d[::-1]
    flip = len(c)>len(d)
    if flip:
        a,b,c,d = a[::-1],b[::-1],d,c
    if len(d)-len(c)!=(len(b)-len(a))%2:
        raise Problem('transition_parity')
    grid,runs = lattice(len(a)-1,len(b)-1,len(c)-1)
    uv = grid.vertices
    boundary = {}
    ua,ub = parameterize(a),parameterize(b)
    for ids,line,params in zip(runs,(a,b,c,d),(ua,ub,None,None)):
        for j,(i,p) in enumerate(zip(ids,line)):
            boundary[i] = p
            if params is not None:
                uv[i] = params[j],uv[i][1]
            else:
                uv[i] = uv[i][0],j/(len(ids)-1)
    # Relax in the parameter domain, not on world-space chords through the model.
    interior = [(i,tuple(sorted(ns))) for i,ns in sorted(grid.neighbors.items()) if i not in boundary]
    for _ in range(24):
        for i,adj in interior:
            uv[i] = (sum(uv[k][0] for k in adj)/len(adj),
                     sum(uv[k][1] for k in adj)/len(adj))
    points = []
    for i,(u,v) in enumerate(uv):
        if i in boundary:
            points.append(boundary[i])
            continue
        p,q = at(a,ua,u),at(b,ub,u)
        across = mix(interpolate(c,v),interpolate(d,v),u)
        base = mix(mix(a[0],b[0],v),mix(a[-1],b[-1],v),u)
        raw = add(mix(p,q,v),sub(across,base))
        pos = surface.closest(raw)
        if length(sub(pos,raw)) > max(length(sub(p,q)),surface.size*1.e-6)*.45:
            raise Problem('project')
        points.append(pos)
    sign = None
    for face in grid.faces:
        pts = [points[i] for i in face]
        side = dot(normal(pts),surface.normal(mean(pts)))
        if not side or (sign is not None and sign*side<=0) or quad_quality(pts)<=1.e-6:
            raise Problem('fold')
        sign = side
    if sign < 0:
        grid.faces = [face[::-1] for face in grid.faces]
    grid.vertices = points
    grid.adaptive = True
    grid.validate()
    left,right,head,tail = runs
    if flip:
        left,right,head,tail = left[::-1],right[::-1],tail,head
    if swap:
        left,right,head,tail = right,left,head[::-1],tail[::-1]
    return grid,(left,right,head,tail)


def guided(loop,surface,settings,shared,requested_rows=0):
    """Resolve fixed runs before regular filling can replace one with the longer count."""
    if not shared:
        return
    amount,fixed,angle = settings
    blocks = patches(loop,angle)
    if len(blocks)!=1:
        return
    sides = blocks[0]
    def samples_on(side):
        segments = list(zip(side,side[1:]))
        if all(e in shared for e in segments):
            return sum(len(shared[e])-1 for e in segments)
    required = [samples_on(side) for side in sides]
    if not any(required):
        return
    def nominal(i):
        if fixed:
            return int(amount)
        width = sum(surface_length(sides[k],surface) for k in (i,i+2))*.5
        return divisions(width,amount)
    # Prefer a real conflict between two existing grids over a requested
    # count on a free side. A partially constrained side may still absorb it.
    candidates = []
    for i in (0,1):
        x,y = required[i],required[i+2]
        if not (x or y):
            continue
        m,n = x or nominal(i),y or nominal(i)
        if m!=n:
            candidates.append((not (x and y),i,m,n))
    if not candidates:
        return
    _,axis,m,n = min(candidates)
    if any(crease_hits(surface,a,b) for a,b in pairs(loop)):
        if required[axis] and required[axis+2]:
            raise Problem('transition_outline')
        return
    # Rotate the four key sides so A and B are the unequal opposite rims.
    a,d,b,c = sides[axis:]+sides[:axis]
    sizes = {}
    fixed_points = set(loop)
    for path in shared.values():
        fixed_points.update(path)
    def sample(side,count):
        line,_,_ = aligned_sides(side,side,count,shared,sizes,surface)
        return [p if p in fixed_points else surface.closest(p) for p in line]
    left,right = sample(a,m),sample(b,n)
    m,n = len(left)-1,len(right)-1
    if m==n:
        return
    minimum = len(levels(m,n))+1
    h,k = samples_on(c),samples_on(d)
    rows = requested_rows or h or k or max(minimum,nominal(1-axis))
    odd = (m+n)%2
    if requested_rows and (h or k) and min(t for t in (h,k) if t) != requested_rows:
        raise Problem('rail_fixed')
    head = sample(c,h or rows+(odd if k else 0))
    tail = sample(d,k or rows+(odd if not k else 0))
    if len(head)-1>32768 or len(tail)-1>32768:
        raise Problem('dense')
    try:
        grid,(l,r,first,last) = weave(surface,left,right[::-1],head[::-1],tail)
    except Problem as exc:
        if exc.args[0] in ('project','fold','dense','outline'):
            raise Problem('transition_failed')
        raise
    runs = {}
    for side,ids in ((a,l),(b,r[::-1]),(c,first[::-1]),(d,last)):
        j = 0
        for u,v in zip(side,side[1:]):
            steps = sizes[edge(u,v)]
            runs[u,v] = tuple(ids[j:j+steps+1])
            j += steps
    grid.rims = [runs[e] for e in pairs(loop)]
    return grid,m,n
