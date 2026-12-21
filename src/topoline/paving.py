# -*- coding: utf-8 -*-
"""Local paving. Temporary cuts exist only while constructing a candidate grid."""
from __future__ import division
from collections import namedtuple, Counter, defaultdict
from math import sqrt
from copy import copy
from .geometry import (Problem, aligned_sides, build, crease_hits, divisions, edge,
                       length, mix, pairs, patches, quad_quality, rim_edges,
                       stitch, sub, surface_length)
from .transition import guided, levels, weave

# amount is in surface units, as in Sketch.settings.
Rule = namedtuple('Rule','amount fixed angle mode rows')
AUTO, FIXED_RIM, STRICT = range(3)


def default(settings):
    if len(settings) >= 4:
        return Rule(settings[0],settings[1],settings[2],settings[3],0)
    return Rule(*(tuple(settings)+(AUTO,0)))


def paths(region):
    if region.grid:
        for (a,b),run in zip(rim_edges(region.loops),region.grid.rims):
            yield (a,b),[region.grid.vertices[i] for i in run]


def consistent(a,b,size):
    return len(a)==len(b) and all(length(sub(p,q)) <= size*1.e-5 for p,q in zip(a,b))


def verify(loop,grid,shared,size):
    if len(grid.rims)!=len(loop):
        raise Problem('seam')
    for e,run in zip(pairs(loop),grid.rims):
        if e in shared and not consistent(shared[e],[grid.vertices[i] for i in run],size):
            raise Problem('seam')


def nominal(sides,rule,surface):
    if rule.fixed:
        return [int(rule.amount)]*2
    lengths = [surface_length(side,surface) for side in sides]
    return [divisions((lengths[i]+lengths[i+2])*.5,rule.amount) for i in (0,1)]


def side_count(side,shared):
    runs = [shared.get(e) for e in zip(side,side[1:])]
    if all(runs):
        return sum(len(run)-1 for run in runs)


def sample(side,n,surface,shared,sizes):
    points,_,_ = aligned_sides(side,side,n,shared,sizes,surface)
    fixed = set(side)
    for path in shared.values():
        fixed.update(path)
    return [p if p in fixed else surface.closest(p) for p in points]


def strip(surface,a,b,c,d):
    grid,(start,end,left,right) = weave(surface,a,b,c,d)
    grid.rims = [start,right,end[::-1],left[::-1]]
    return grid


def join_virtual(surface,blocks,perimeter):
    # Weld by cut IDs only. Drop temporary seams so they never become guides.
    if sum(len(g.faces) for loop,g in blocks)>32768:
        raise Problem('dense')
    g = stitch([perimeter],[([loop],grid) for loop,grid in blocks],surface.size)
    if any(n!=1 for n in Counter(e for face in g.faces for e in pairs(face)).values()):
        raise Problem('fold')
    g.seams = {}
    g.adaptive = True
    return g


def middle(sides,shared,surface,goal,rows,sizes):
    # Both ends are fixed. Split the free rails into two strips meeting at goal.
    a,d,b,c = sides
    m,n = side_count(a,shared),side_count(b,shared)
    k = max(len(levels(m,goal[0])),len(levels(n,goal[0])))+1
    width = rows or max(k,(goal[1]+1)//2)
    if width<k:
        raise Problem('transition_rows',k)
    low,high = (m+goal[0])%2,(n+goal[0])%2
    start = sample(a,m,surface,shared,sizes)
    end = sample(b,n,surface,shared,sizes)[::-1]
    left = sample(c,2*width+high,surface,shared,sizes)[::-1]
    right = sample(d,2*width+low,surface,shared,sizes)
    if len(left)!=2*width+high+1 or len(right)!=2*width+low+1:
        raise Problem('transition_parity')
    center = sample([left[width],right[width+low]],goal[0],surface,{}, {})
    first = strip(surface,start,center,left[:width+1],right[:width+low+1])
    last = strip(surface,center,end,left[width:],right[width+low:])
    g = join_virtual(surface,[([0,1,2,5],first),([5,2,3,4],last)],list(range(6)))
    a,d1,d2,b,c2,c1 = g.rims
    g.rims = [a,d1[:-1]+d2,b,c2[:-1]+c1]
    return g


def center_grid(sides,shared,surface,goal,rows,sizes):
    # Four narrow strips around a regular core. Adjacent strips share a rail.
    counts = [side_count(s,shared) or goal[i%2] for i,s in enumerate(sides)]
    if sum(counts)%2:
        free = next((i for i,s in enumerate(sides) if not side_count(s,shared)),None)
        if free is None:
            raise Problem('transition_parity')
        counts[free] += 1
    outer = [sample(s,n,surface,shared,sizes) for s,n in zip(sides,counts)]
    counts = [len(path)-1 for path in outer]
    # Keep room for singularities and at least two cells across the core.
    if min(goal)<4:
        raise Problem('transition_outline')
    width = rows or max(2,int(min(goal)*.2+.5))
    while 2*width<min(goal):
        inner = [max(2,n-2*width) for n in goal]*2
        needed = max(len(levels(m,n))+1 for m,n in zip(counts,inner))
        if width>=needed:
            break
        if rows:
            raise Problem('transition_rows',needed)
        width = needed
    if 2*width>=min(goal):
        raise Problem('transition_outline')
    steps = [width]
    for i in range(4):
        steps.append(width+((steps[-1]-width+(counts[i]+inner[i])%2)%2))
    if steps[-1]!=width:
        raise Problem('transition_parity')
    corners = [s[0] for s in sides]
    rails = []
    for i,p in enumerate(corners):
        u,v = width/goal[i%2],width/goal[1-i%2]
        q = mix(mix(p,corners[(i+1)%4],u),mix(corners[i-1],corners[(i+2)%4],u),v)
        rails.append(sample([p,surface.closest(q)],steps[i],surface,{},{}))
    loop = [path[-1] for path in rails]
    blocks,known = [],{}
    for i,(p,q) in enumerate(pairs(loop)):
        j = (i+1)%4
        line = sample([p,q],inner[i],surface,{}, {})
        known[p,q],known[q,p] = line,line[::-1]
        g = strip(surface,outer[i],line,rails[i],rails[j])
        blocks.append(([i,j,j+4,i+4],g))
    core = build(loop,surface,(inner[0],True,0),known)
    verify(loop,core,known,surface.size)
    blocks.append(([4,5,6,7],core))
    return join_virtual(surface,blocks,[0,1,2,3])


def constrained(loop,surface,rule,shared):
    sides = patches(loop,rule.angle)
    if len(sides)!=1:
        return None
    sides = sides[0]
    goal = nominal(sides,rule,surface)
    counts = [side_count(s,shared) for s in sides]
    mismatch = [i for i,n in enumerate(counts) if n and n!=goal[i%2]]
    if not mismatch:
        return None
    if rule.mode==STRICT:
        raise Problem('strict_count')
    if rule.mode==FIXED_RIM:
        return None
    if any(crease_hits(surface,a,b) for a,b in pairs(loop)):
        raise Problem('transition_outline')
    if max(goal)>32768 or goal[0]*goal[1]>32768:
        raise Problem('dense')
    axis = mismatch[0]%2
    if not counts[axis] or not counts[axis+2]:
        if all(i%2==axis for i in mismatch):
            result = guided(loop,surface,rule[:3],shared,rule.rows)
            if result:
                return result[0]
            raise Problem('transition_outline')
    elif (counts[axis]!=counts[axis+2] and
          min(counts[axis],counts[axis+2])<=goal[axis]<=max(counts[axis],counts[axis+2])
          and all(i%2==axis for i in mismatch)):
        result = guided(loop,surface,rule[:3],shared,rule.rows)
        if result:
            return result[0]
    sizes = {}
    if sum(n is not None for n in counts)==2 and counts[axis] and counts[axis+2]:
        sides = sides[axis:]+sides[:axis]
        g = middle(sides,shared,surface,goal[axis:]+goal[:axis],rule.rows,sizes)
    else:
        g = center_grid(sides,shared,surface,goal,rule.rows,sizes)
    runs = {}
    for side,path in zip(sides,g.rims):
        start = 0
        for a,b in zip(side,side[1:]):
            end = start+sizes[edge(a,b)]
            runs[a,b] = path[start:end+1]
            start = end
    g.rims = [runs[e] for e in pairs(loop)]
    return g


def patch(loop,surface,rule,shared):
    grid = constrained(loop,surface,rule,shared) if shared else None
    if grid is None:
        grid = build(loop,surface,rule[:3],shared)
    verify(loop,grid,shared,surface.size)
    if rule.mode==STRICT:
        blocks = patches(loop,rule.angle)
        if len(blocks)!=1:
            raise Problem('strict_count')
        runs = dict(zip(pairs(loop),grid.rims))
        if [side_count(s,runs) for s in blocks[0]] != nominal(blocks[0],rule,surface)*2:
            raise Problem('strict_count')
    return grid


def keep_topology(region,surface):
    """Reproject a confirmed transition without losing poles or bridge rail splits."""
    old = region.grid
    grid = copy(old)
    border = set(i for run in list(old.rims)+list(old.seams.values()) for i in run)
    updates = {}
    for i,p in enumerate(old.vertices):
        if i not in border and i not in old.pinned:
            updates[i] = surface.closest(p)
    grid.validate(updates,brush=True)
    grid.vertices = [updates.get(i,p) for i,p in enumerate(old.vertices)]
    return grid


def request(loop,rule,e,data,surface):
    sides = patches([data[i] for i in loop],rule.angle)
    if len(sides)==1:
        goal = nominal(sides[0],rule,surface)
        for i,side in enumerate(sides[0]):
            if len(side)==2 and set(side)=={data[k] for k in e}:
                return goal[i%2]


def _ring_circumference_edges(region):
    """Collect circumferential ring edges on closed multi-part tube regions."""
    g = region.grid
    if (g is None or len(region.loops) != 2 or not region.parts or
            any(len(p) != 4 for p in region.parts) or
            any(len(run) != 2 for run in g.rims)):
        return set()
    outer = {edge(a, b) for a, b in rim_edges(region.loops)}
    # Propagate opposite edges across 4-sided parts so interior ring loops
    # (including 1-row bands) stay 1-segment without locking axial seams.
    circum = set(outer)
    todo = list(outer)
    by_edge = defaultdict(list)
    for part in region.parts:
        pe = [edge(part[i], part[(i+1)%4]) for i in range(4)]
        for i, e in enumerate(pe):
            by_edge[e].append(pe[(i+2)%4])
    while todo:
        e = todo.pop()
        for opp in by_edge.get(e, ()):
            if opp not in circum:
                if opp in g.seams and len(g.seams[opp]) != 2:
                    return set()
                circum.add(opp)
                todo.append(opp)
    return circum


def plan(sketch,layouts,replacing,data,rules,perimeters,coordinate=False,preserve=()):
    """Resolve immutable external rims first, then trial whole layouts on private grids."""
    if len(layouts)!=len(rules) or any(len(a)!=len(b) for a,b in zip(layouts,rules)):
        raise Problem('conflict')
    surface = sketch.surface
    owners,known,old = defaultdict(list),{},{}
    for idx,(parts,items) in enumerate(zip(layouts,rules)):
        for loop,rule in zip(parts,items):
            for a,b in pairs(loop):
                owners[edge(a,b)].append((idx,loop,rule))
    omitted = set(replacing)
    for region in sketch.regions.values():
        if region in omitted and region.grid:
            for (a,b),run in region.grid.seams.items():
                if ((a,b) in owners and data[a]==sketch.points[a] and data[b]==sketch.points[b]):
                    old[a,b] = [region.grid.vertices[i] for i in run]
        if not region.grid or region.guides.isdisjoint(owners):
            continue
        if region in omitted and not coordinate:
            for e in _ring_circumference_edges(region):
                if e in owners and e not in known:
                    a, b = e
                    known[e] = [data[a], data[b]]
        for (a,b),path in paths(region):
            e = edge(a,b)
            if e not in owners:
                continue
            path = path if a<b else path[::-1]
            if region not in omitted:
                if e in known or len(owners[e])>1:
                    raise Problem('adjacent')
                known[e] = path
            elif data[a]==sketch.points[a] and data[b]==sketch.points[b]:
                old.setdefault(e,path)
    choices = {}
    for e,group in owners.items():
        if len(group)>2:
            raise Problem('adjacent')
        if len(group)!=2:
            continue
        if not coordinate or group[0][0]==group[1][0]:
            if e in old and (group[0][2]!=group[1][2] or
                             any(i in preserve for i,_,_ in group)):
                known[e] = old[e]
            continue
        goals = [request(loop,rule,e,data,surface) for i,loop,rule in group]
        if None in goals:
            if e in old:
                known[e] = old[e]
            continue
        lo,hi = sorted(goals)
        mid = int(sqrt(lo*hi)+.5)
        if lo%2==hi%2 and mid%2!=lo%2:
            mid += 1
        choices[e] = (mid,lo,hi)

    def trial(index):
        boundary = known.copy()
        for e,counts in choices.items():
            a,b = e
            boundary[e] = sample([data[a],data[b]],counts[index],surface,{}, {})
        result = []
        for idx,(parts,items) in enumerate(zip(layouts,rules)):
            if idx in preserve:
                region = replacing[idx]
                for (a,b),path in paths(region):
                    e = edge(a,b)
                    path = path if a<b else path[::-1]
                    if e in boundary and not consistent(path,boundary[e],surface.size):
                        raise Problem('seam')
                    boundary[e] = path
                result.append((keep_topology(region,surface),None))
                continue
            blocks = []
            for loop,rule in zip(parts,items):
                shared = {}
                for a,b in pairs(loop):
                    path = boundary.get(edge(a,b))
                    if path:
                        if a>b:
                            path = path[::-1]
                        shared[data[a],data[b]],shared[data[b],data[a]] = path,path[::-1]
                g = patch([data[i] for i in loop],surface,rule,shared)
                for (a,b),rim in zip(pairs(loop),g.rims):
                    boundary[edge(a,b)] = [g.vertices[i] for i in (rim if a<b else rim[::-1])]
                blocks.append(([loop],g))
            if len(parts)>1:
                g = stitch(perimeters(parts),blocks,surface.size)
            result.append((g,None))
        return result

    if coordinate and not choices:
        raise Problem('coord_unavailable')
    if not choices:
        return trial(0)
    best = failure = None
    for index in range(3):
        try:
            result = trial(index)
        except Problem as exc:
            failure = exc
            continue
        worst = min(quad_quality([g.vertices[i] for i in face])
                    for g,_ in result for face in g.faces)
        deviation = max(max(v[index]/v[1],v[2]/v[index]) for v in choices.values())
        score = (worst>.18,-deviation,worst)
        if best is None or score>best[0]:
            best = score,result
    if best is None:
        raise failure
    return best[1]
