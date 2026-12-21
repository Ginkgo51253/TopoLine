# -*- coding: utf-8 -*-
"""Boundary correspondence on detached drafts. Only explicit samples become guides."""
from __future__ import division
from collections import defaultdict, Counter
from copy import copy
from .advanced import adjacency, free_edges, front, links, validate
from .brushes import warp
from .geometry import (Grid, Problem, add, crease_hits, cross, dot, edge, length, mean, mix, mul,
                       normal, pairs, path_length, quad_quality, rim_edges, samples,
                       smooth_arc, stitch, sub)
from .history import clone
from .model import boundary, perimeters
from .network import guide
from .paving import FIXED_RIM, Rule
from .refine import projected
from . import transition


def editable(s,ids):
    if not ids or not ids <= s.visible()[0]:
        raise Problem('groups_needed')
    for r in s.regions.values():
        if ids & r.nodes:
            if r.locked or not r.visible:
                raise Problem('protected_area')
            if not r.grid:
                raise Problem('pending')


def groups(s, ids, weld=False):
    """Auto-split simple selections. Ambiguous sets require an explicit A."""
    if weld and len(ids) == 2:
        a,b = sorted(ids)
        return {a},{b}
    graph = adjacency(e for e in s.visible()[1] if set(e) <= ids)
    if not ids:
        raise Problem('groups_needed')
    todo = [min(ids)]
    a = set(todo)
    while todo:
        for i in graph[todo.pop()]-a:
            a.add(i)
            todo.append(i)
    if a == ids:
        raise Problem('groups_needed')
    return a,ids-a


def runs(r):
    result = dict(r.grid.seams)
    for (a,b),run in zip(rim_edges(r.loops),r.grid.rims):
        result[edge(a,b)] = run if a<b else run[::-1]
    return result


def replace_runs(r, parts, table):
    g = copy(r.grid)
    g.rims = []
    g.seams = dict(table)
    for a,b in rim_edges(perimeters(parts)):
        path = g.seams.pop(edge(a,b))
        g.rims.append(path if a<b else path[::-1])
    r.replace(parts,g)


def samples_on_rims(s):
    free = free_edges(s)
    for r in s.regions.values():
        if r.visible and not r.locked and r.grid:
            for e,run in zip(rim_edges(r.loops),r.grid.rims):
                if edge(*e) in free:
                    for i in run[1:-1]:
                        yield (r.key,i),r.grid.vertices[i]


def handle_sample(s,line,point):
    """Find a common internal sample on every grid using this guide."""
    owners = [r for r in s.regions.values() if line in r.guides]
    if not owners or not all(r.grid for r in owners):
        return None
    position = None
    for r in owners:
        path = runs(r).get(line,())
        if len(path)<3:
            return None
        j = min(range(len(path)),key=lambda k:length(sub(r.grid.vertices[path[k]],point)))
        sample = r.grid.vertices[path[j]]
        if j in (0,len(path)-1) or (position is not None and sample!=position):
            return None
        position = sample
    return position


def insert_handle(s,line,position):
    """Split a guide at a matching grid vertex without repaving the surface."""
    s.check(set(),{line})
    owners = [r for r in s.regions.values() if line in r.guides]
    if not all(r.visible for r in owners):
        raise Problem('protected_area')
    if handle_sample(s,line,position)!=position:
        return s.split(line,position)
    node = s.point_id+1
    updated = []
    a,b = line
    for r in owners:
        table = runs(r)
        path = table.pop(line)
        j = next(k for k,i in enumerate(path) if r.grid.vertices[i]==position)
        table[a,node] = path[:j+1]
        table[b,node] = path[j:][::-1]
        parts = [[v for i,k in pairs(part) for v in ((i,node) if edge(i,k)==line else (i,))]
                 for part in r.parts]
        replacement = copy(r)
        replace_runs(replacement,parts,table)
        updated.append(replacement)
    s.new_point(position)
    s.edges.remove(line)
    s.edges.update(((a,node),(b,node)))
    s.lines.discard(line)
    for r in updated:
        s.regions[r.key] = r
    return node


def promote(s, refs):
    """Split guide metadata at existing grid samples, preserving faces and brush edits."""
    ids = {i:i for i in refs if not isinstance(i,tuple)}
    cuts = defaultdict(list)
    for v in set(refs)-set(ids):
        if v[0] is None:
            _,a,b,t,p = v
            cuts[a,b].append((t,v,p))
    free = free_edges(s)
    for r in s.regions.values():
        wanted = {x[1] for x in refs if isinstance(x,tuple) and x[0]==r.key}
        if not wanted:
            continue
        if not r.visible or r.locked or not r.grid:
            raise Problem('protected_area')
        table = runs(r)
        changes = {}
        for e in sorted(set(table) & free):
            path = table[e]
            indices = [j for j,v in enumerate(path) if v in wanted and 0<j<len(path)-1]
            if not indices:
                continue
            del table[e]
            a,b = e
            nodes = [a]
            for j in indices:
                ref = (r.key,path[j])
                ids[ref] = s.new_point(r.grid.vertices[path[j]])
                nodes.append(ids[ref])
            nodes.append(b)
            changes[a,b],changes[b,a] = nodes,nodes[::-1]
            s.edges.remove(e)
            for i,k,l,h in zip(nodes,nodes[1:],[0]+indices,indices+[len(path)-1]):
                run = path[l:h+1]
                table[edge(i,k)] = run if i<k else run[::-1]
                s.edges.add(edge(i,k))
        parts = [[v for i,j in pairs(part) for v in changes.get((i,j),[i,j])[:-1]]
                 for part in r.parts]
        replace_runs(r,parts,table)
    for (a,b),seq in sorted(cuts.items()):
        nodes = [a]
        for t,ref,p in sorted(seq):
            ids[ref] = s.new_point(p)
            nodes.append(ids[ref])
        s.edges.remove(edge(a,b))
        s.edges.update(links(nodes+[b]))
    if not set(refs) <= set(ids):
        raise Problem('one_rim')
    s.lines.intersection_update(s.edges)
    return ids


def selection(s, first, second, weld):
    draft = clone(s)
    draft.end_stroke()
    ids = promote(draft,first|second)
    a,b = ({ids[i] for i in group} for group in (first,second))
    if not a:
        a,b = groups(draft,b,weld)
    if not b or a & b:
        raise Problem('groups_needed')
    editable(draft,a|b)
    return draft,a,b


def connected_merge(draft, keys):
    """Join exact seams only. Never invoke the remesh fallback."""
    group = [r for r in draft.regions.values() if r.key in keys]
    if len(group)<2:
        return ()
    parts = [part for r in group for part in r.parts]
    layout = perimeters(parts)
    grid = stitch(layout,[(r.loops,r.grid) for r in group],draft.surface.size)
    # Same-side faces have the same directed edge and would overlap at the seam.
    if any(n>1 for n in Counter(e for f in grid.faces for e in pairs(f)).values()):
        raise Problem('weld_invalid')
    keep = group[0]
    keep.replace(parts,grid,rules=tuple(rule for r in group for rule in r.rules))
    for r in group[1:]:
        del draft.regions[r.key]
    draft.selected = {keep.key}
    return tuple(r.key for r in group)


def median(values):
    data = sorted(values)
    n = len(data)
    return (data[(n-1)//2]+data[n//2])*.5 if n else 0.


class Rim(object):
    """Parallel arrays hold coordinates and identities in the actual boundary order."""
    def __init__(self,s,path):
        self.path = path
        self.loop = path[0]==path[-1]
        self.refs,self.xyz,self.owners,self.inside = [],[],set(),{}
        steps,ratios = [],[]
        needed = links(path)
        found = {}
        for r in s.regions.values():
            if not needed & r.guides:
                continue
            if not r.grid or r.locked or not r.visible:
                raise Problem('protected_area')
            self.owners.add(r.key)
            g = r.grid
            lookup = {}
            for e,run in runs(r).items():
                if e in needed:
                    found[e] = r,run
                    for i,j in zip(run,run[1:]):
                        lookup[edge(i,j)] = True
            for face in g.faces:
                for k,(i,j) in enumerate(pairs(face)):
                    if edge(i,j) not in lookup:
                        continue
                    p,q = g.vertices[i],g.vertices[j]
                    u,v = g.vertices[face[k-1]],g.vertices[face[(k+2)%4]]
                    h = (length(sub(p,u))+length(sub(q,v)))*.5
                    steps.append(h)
                    ratios.append(h/max(length(sub(p,q)),1.e-15))
                    self.inside[p,q] = self.inside[q,p] = mean([p,q,u,v])
        self.step,self.ratio = median(steps),median(ratios)
        for a,b in zip(path,path[1:]):
            self.refs.append(a)
            self.xyz.append(s.points[a])
            if edge(a,b) in found:
                r,run = found[edge(a,b)]
                for i in (run if a<b else run[::-1])[1:-1]:
                    self.refs.append((r.key,i))
                    self.xyz.append(r.grid.vertices[i])
        self.refs.append(path[-1])
        self.xyz.append(s.points[path[-1]])

    def subdivide(self,s,count):
        if self.owners or count<=len(self.refs)-1:
            return
        paths = [guide(s.surface,p,q) for p,q in zip(self.xyz,self.xyz[1:])]
        lengths = list(map(path_length,paths))
        import heapq
        queue = [(-v,i) for i,v in enumerate(lengths)]
        heapq.heapify(queue)
        numbers = [1]*len(paths)
        for _ in range(count-len(paths)):
            _,i = heapq.heappop(queue)
            numbers[i] += 1
            heapq.heappush(queue,(-lengths[i]/numbers[i],i))
        self.refs,self.xyz = [],[]
        for a,b,line,n in zip(self.path,self.path[1:],paths,numbers):
            for j,p in enumerate(samples(line,n)[:-1]):
                self.refs.append((None,a,b,j,s.surface.closest(p)) if j else a)
                self.xyz.append(s.surface.closest(p) if j else p)
        self.refs.append(self.path[-1])
        self.xyz.append(s.points[self.path[-1]])


def correspondence(a,b,reverse,offset):
    """Order-preserving match. Offset shifts a loop or the window on a longer open rim."""
    m,n = len(a.xyz)-1,len(b.xyz)-1
    if a.loop != b.loop or (a.loop and n != m):
        raise Problem('ring_mismatch')
    width = min(m,n)
    def indices(sign,start):
        if a.loop:
            return [(i,(start+sign*i)%n) for i in range(n+1)]
        return [(i+(start if m>n else 0),(i if sign>0 else width-i)+(start if n>m else 0))
                for i in range(width+1)]
    if a.loop:
        # Bound the runtime for dense rings while testing every cyclic offset.
        stride = max(1,n//64)
        def cost(sign,j):
            return sum(length(sub(a.xyz[i],b.xyz[(j+sign*i)%n])) for i in range(0,n,stride))
        _,sign,start = min((cost(k,j),k,j) for k in (1,-1) for j in range(n))
    else:
        start = abs(m-n)//2
        def score(sign):
            return sum(length(sub(a.xyz[i],b.xyz[j])) for i,j in indices(sign,start))
        sign = min((1,-1),key=score)
        if not 0 <= start+offset <= abs(m-n):
            raise Problem('offset_range',-start,abs(m-n)-start)
    return indices(-sign if reverse else sign,start+offset)


def align(s,a,b,reverse,offset,weld=False):
    size = max(len(a.xyz),len(b.xyz))-1
    if size>32768:
        raise Problem('dense')
    a.subdivide(s,size)
    b.subdivide(s,size)
    if weld and len(a.xyz)!=len(b.xyz):
        raise Problem('weld_segments',len(a.xyz)-1,len(b.xyz)-1)
    match = correspondence(a,b,reverse,offset)
    breaks = [k for k,(i,j) in enumerate(match) if k in (0,len(match)-1)
              or not isinstance(a.refs[i],tuple) or not isinstance(b.refs[j],tuple)]
    refs = set(v for k in breaks for v in (a.refs[match[k][0]],b.refs[match[k][1]]))
    nodes = promote(s,refs)
    anchors = {k:(nodes[a.refs[match[k][0]]],nodes[b.refs[match[k][1]]]) for k in breaks}
    return anchors,[(a.xyz[i],b.xyz[j]) for i,j in match]


def assignment(s,first,second,limit):
    """Shortest augmenting paths for minimum total one-to-one distance."""
    n = len(first)
    if n>256:
        raise Problem('point_limit')
    p,q = sorted(first),sorted(second)
    costs = [[length(sub(s.points[i],s.points[j])) for j in q] for i in p]
    u,v = [0.]*(n+1),[0.]*(n+1)
    matched,prev = [0]*(n+1),[0]*(n+1)
    for i in range(1,n+1):
        matched[0] = i
        best = [float('inf')]*(n+1)
        used = set()
        j = 0
        while matched[j]:
            used.add(j)
            k = matched[j]
            step = float('inf')
            for t in range(1,n+1):
                if t in used:
                    continue
                d = costs[k-1][t-1]
                if (not limit or d<=limit) and d-u[k]-v[t]<best[t]:
                    best[t],prev[t] = d-u[k]-v[t],j
                if best[t]<step:
                    step,next_j = best[t],t
            if step==float('inf'):
                raise Problem('weld_far')
            for t in range(n+1):
                if t in used:
                    u[matched[t]] += step
                    v[t] -= step
                else:
                    best[t] -= step
            j = next_j
        while j:
            matched[j] = matched[prev[j]]
            j = prev[j]
    return [(p[matched[j]-1],q[j-1]) for j in range(1,n+1)]


class Result(object):
    def __init__(self,draft):
        self.draft = draft
        self.merges = []
        self.pairs = []
        self.destinations = []
        self.rows = self.columns = self.unused = 0
        self.target = []
        self.transitions = []
        self.region_key = None
        self.bridge_grid = None
        self.bridge_loop = False
        self.first_pair = None


def weld_edges(s, left, right, position=0, limit=0., reverse=False, offset=0, merge=True):
    """Preserve explicit side identity, including an already joined corner."""
    if not left or not right or left & right:
        raise Problem('groups_needed')
    a,b = ({i for e in side for i in e} for side in (left,right))
    for side,ids in ((left,a),(right,b)):
        if links(front(s,ids)) != side:
            raise Problem('one_rim')
    common = a & b
    if common:
        if len(common)!=1 or len(left)!=1 or len(right)!=1 or reverse or offset:
            raise Problem('groups_needed')
        ra,rb = (Rim(s, [next(iter(common)),next(iter(side-common))]) for side in (a,b))
        if len(ra.xyz)!=len(rb.xyz):
            raise Problem('weld_segments',len(ra.xyz)-1,len(rb.xyz)-1)
        result = weld(s,a-common,b-common,position,limit,merge=merge)
        result.pairs = list(zip(ra.xyz[1:],rb.xyz[1:]))
        surf = s.surface
        result.destinations = [(projected(surf,p,q),p,q)[position] for p,q in result.pairs]
        return result
    return weld(s,a,b,position,limit,reverse,offset,merge=merge)


def weld(s, first, second, position=0, limit=0., reverse=False, offset=0, merge=True):
    draft,a,b = selection(s,first,second,True)
    result = Result(draft)
    if len(a)!=len(b):
        raise Problem('pair_count')
    connected = [any(set(e) <= ids for e in draft.edges) for ids in (a,b)]
    if all(connected):
        left,right = (Rim(draft,front(draft,ids)) for ids in (a,b))
        anchors,result.pairs = align(draft,left,right,reverse,offset,True)
        if left.loop:
            result.pairs.pop()
        matches = sorted(set(anchors.values()))
    else:
        if reverse or offset:
            raise Problem('one_rim')
        matches = assignment(draft,a,b,limit)
        result.pairs = [(draft.points[i],draft.points[j]) for i,j in matches]
    surf = draft.surface
    def destination(p,q):
        if limit and length(sub(p,q))>limit:
            raise Problem('weld_far')
        mid = projected(surf,p,q)
        return (mid,p,q)[position]

    old = draft.points.copy()
    mapping = {}
    for i,j in matches:
        mapping[j] = i
        draft.points[i] = draft.points[j] = destination(old[i],old[j])
    result.destinations = [destination(p,q) for p,q in result.pairs]
    affected = set(mapping)|set(mapping.values())
    def remap(i):
        return mapping.get(i,i)
    draft.edges = {edge(remap(i),remap(j)) for i,j in draft.edges if remap(i)!=remap(j)}
    tables,owners = {},defaultdict(list)
    for key,r in draft.regions.items():
        if not r.nodes & affected:
            continue
        parts = [[remap(i) for i in part] for part in r.parts]
        if any(len(set(part))!=len(part) for part in parts):
            raise Problem('weld_invalid')
        table = {}
        for (i,j),run in runs(r).items():
            x,y = remap(i),remap(j)
            e = edge(x,y)
            if e in table:
                raise Problem('weld_invalid')
            table[e] = run if x<y else run[::-1]
            if i in affected or j in affected:
                owners[e].append((key,(i,j)))
        tables[key] = parts,table
    adjustments = defaultdict(dict)
    joins = defaultdict(set)
    seams = set()
    for e,owners_here in owners.items():
        if len(owners_here)>2:
            raise Problem('weld_invalid')
        if len(owners_here)<2 or owners_here[0][1]==owners_here[1][1]:
            continue
        # Preserve A/B order for anchored welds even if B was created earlier.
        (ka,ea),(kb,eb) = sorted(owners_here,key=lambda item:bool(set(item[1])&set(mapping)))
        u,v = tables[ka][1][e],tables[kb][1][e]
        if len(u)!=len(v):
            raise Problem('seam')
        ga,gb = draft.regions[ka].grid,draft.regions[kb].grid
        for i,j in zip(u[1:-1],v[1:-1]):
            p = destination(ga.vertices[i],gb.vertices[j])
            adjustments[ka][i] = adjustments[kb][j] = p
        joins[ka].add(kb)
        joins[kb].add(ka)
        seams.add(e)
    for key,(parts,table) in tables.items():
        r = draft.regions[key]
        grid = warp(surf,r,old,draft.points)
        r.grid = grid.displaced(adjustments[key])
        replace_runs(r,parts,table)
    for j in mapping:
        del draft.points[j]
    draft.nodes = set(mapping.values())
    draft.lines = {e for e in draft.edges if set(e)<=draft.nodes}
    draft.selected = set()
    changed = {e for e in draft.edges if set(e)&draft.nodes}
    if any(length(sub(draft.points[i],draft.points[j]))<=surf.size*1.e-8 for i,j in changed):
        raise Problem('weld_invalid')
    validate(draft,changed)
    if merge:
        while joins:
            keys = {min(joins)}
            todo = list(keys)
            while todo:
                new = joins.pop(todo.pop())-keys
                keys.update(new)
                todo.extend(new)
            result.merges.append(connected_merge(draft,keys))
    corners = Counter(i for r in draft.regions.values() for i in r.nodes)
    draft.welded = frozenset(remap(i) for i in draft.welded|affected if corners[remap(i)]>1)
    kept_seams = set()
    for e in draft.welded_edges:
        re = edge(remap(e[0]),remap(e[1]))
        if re[0]!=re[1]:
            kept_seams.add(re)
    if merge:
        kept_seams.difference_update(seams)
    else:
        kept_seams.update(seams)
    edge_owners = Counter(e for r in draft.regions.values() for e in r.guides)
    draft.welded_edges = frozenset(e for e in kept_seams if edge_owners[e]>1)
    return result


def spacing(a,b,width):
    """Use measured row height, scaled for local column width when the strip tapers."""
    if not a.step:
        return b.ratio*width
    return (a.step + a.ratio*width)*.5


def row_fractions(a,b,match,rule,amount,rows,trail,arcs,minimum=1):
    def width(line):
        return median(length(sub(p,q)) for p,q in zip(line,line[1:]))
    wa,wb = (width(a.xyz),width(b.xyz)) if minimum>1 else map(width,zip(*match))
    ha,hb = spacing(a,b,wa),spacing(b,a,wb)
    if rule or not ha or not hb:
        ha = hb = amount
    span = median(path_length(arc) if arc else length(sub(p,q))
                  for arc,(p,q) in zip(arcs,match))
    if trail:
        span = max(span,path_length(trail))
    if rule!=2:
        rows = max(minimum,int(.5+span*2/(ha+hb)))
    if rows < minimum:
        raise Problem('transition_rows',minimum)
    if not 1<=rows<=128 or (len(match)-1)*rows>32768:
        raise Problem('dense')
    weights = [ha+(hb-ha)*i/max(1,rows-1) for i in range(rows)]
    fractions = [0.]
    total = sum(weights)
    for h in weights:
        fractions.append(fractions[-1]+h/total)
    fractions[-1] = 1.
    return fractions


def along(line,t):
    u = (len(line)-1)*t
    k = min(len(line)-2,int(u))
    return mix(line[k],line[k+1],u-k)


def travel_offsets(trail,fractions):
    if not trail:
        return [(0.,0.,0.)]*len(fractions)
    line = samples(trail,32)
    result = []
    for t in fractions:
        p = along(line,t)
        result.append(sub(p,mix(line[0],line[-1],t)))
    return result


def _strip_creases(surf, match, rows, width, trail):
    """Detect consistent hard creases across all columns of a straight bridge strip."""
    if trail or rows < 2:
        return None
    tol = surf.size * 2.e-6
    col_hits = []
    for p, q in match[:width]:
        raw = [h[0] for h in crease_hits(surf, p, q)
               if length(sub(h[0], p)) > tol and length(sub(h[0], q)) > tol]
        if not raw:
            return None
        col_hits.append(raw)
    count = len(col_hits[0])
    if count > rows - 1 or any(len(h) != count for h in col_hits):
        return None
    # Pick strictly increasing interior row indices closest to each crease fraction.
    avg_fracs = []
    for m in range(count):
        vals = []
        for (p, q), hits in zip(match[:width], col_hits):
            span = length(sub(q, p))
            vals.append(length(sub(hits[m], p)) / span if span > tol else 0.5)
        avg_fracs.append(sum(vals) / len(vals))
    row_indices = []
    for m, frac in enumerate(avg_fracs):
        lo = (row_indices[-1] + 1) if row_indices else 1
        hi = rows - (count - m)
        target = int(round(frac * rows))
        row_indices.append(max(lo, min(hi, target)))
    # Precompute piecewise smooth arcs between crease stations on each column.
    col_arcs = []
    stations = [0] + row_indices + [rows]
    for (p, q), hits in zip(match[:width], col_hits):
        nodes = [p] + hits + [q]
        segs = [smooth_arc(surf, nodes[s], nodes[s+1], 12) for s in range(len(nodes)-1)]
        col_arcs.append((stations, nodes, segs))
    return set(row_indices), col_arcs


def build_strip(draft,a,b,anchors,match,ts,trail,arcs):
    """Build the shared lattice once. Guide columns partition it without duplicate vertices."""
    surf = draft.surface
    rows = len(ts)-1
    cols = len(match)-1
    width = cols if a.loop else cols+1
    def idx(i,j):
        return i%width+j*width
    offsets = travel_offsets(trail,ts)
    crease_data = _strip_creases(surf, match, rows, width, trail)
    pinned = set()
    points,faces = [],[]
    for j,t in enumerate(ts):
        for i,(p,q) in enumerate(match[:width]):
            if j in (0,rows):
                v = p if not j else q
            elif crease_data is not None:
                stations, nodes, segs = crease_data[1][i]
                if j in stations:
                    v = nodes[stations.index(j)]
                    pinned.add(idx(i, j))
                else:
                    s_idx = next(k for k in range(len(stations)-1) if stations[k] < j < stations[k+1])
                    local_t = (j - stations[s_idx]) / (stations[s_idx+1] - stations[s_idx])
                    arc = segs[s_idx]
                    raw = along(arc, local_t) if arc else mix(nodes[s_idx], nodes[s_idx+1], local_t)
                    v = surf.closest(raw)
                    if length(sub(v, raw)) > max(length(sub(nodes[s_idx], nodes[s_idx+1])), surf.size*1.e-6)*.45:
                        raise Problem('project')
            else:
                raw = along(arcs[i],t) if arcs[i] else add(mix(p,q,t),offsets[j])
                v = surf.closest(raw)
                if length(sub(v,raw)) > max(length(sub(p,q)),surf.size*1.e-6)*.45:
                    raise Problem('project')
            points.append(v)
            if j and dot(surf.normal(v),surf.normal(points[idx(i,j-1)]))<0:
                raise Problem('fold')
    sign = None
    for j in range(rows):
        for i in range(cols):
            face = (idx(i,j),idx(i+1,j),idx(i+1,j+1),idx(i,j+1))
            pts = [points[k] for k in face]
            n = normal(pts)
            side = dot(n,surf.normal(mean(pts)))
            if (quad_quality(pts)<=1.e-6 or not side or
                    (sign is not None and sign*side<=0)):
                raise Problem('fold')
            sign = side
            faces.append(face if side>0 else face[::-1])
            for rim,k,u,v in ((a,0,0,1),(b,rows-1,2,3)):
                inside = rim.inside.get((pts[u],pts[v])) if j==k else None
                if inside is not None and dot(n,cross(sub(pts[v],pts[u]),sub(inside,pts[u])))>=0:
                    raise Problem('outward')
    grid = Grid(points,faces)
    grid.pinned.update(pinned)
    grid.validate()
    parts,table = [],{}
    def record(x,y,path):
        path = tuple(path)
        table[edge(x,y)] = path if x<y else path[::-1]
    breaks = sorted(anchors)
    columns = {}
    # Preserve the path as guides on the exposed sides of a curved drag.
    curved = any(length(d)>surf.size*1.e-5 for d in offsets)
    for i in breaks:
        x,y = anchors[i]
        cuts = [0,rows]
        if curved and not a.loop and i in (0,cols):
            cuts = list(range(rows+1))
        nodes = [x]+[draft.new_point(points[idx(i,j)]) for j in cuts[1:-1]]+[y]
        columns[i] = nodes
        for h,k,u,v in zip(cuts,cuts[1:],nodes,nodes[1:]):
            record(u,v,[idx(i,j) for j in range(h,k+1)])
    for l,h in zip(breaks,breaks[1:]):
        p,q = anchors[l]
        u,v = anchors[h]
        parts.append(columns[h]+columns[l][::-1])
        record(p,u,[idx(i,0) for i in range(l,h+1)])
        record(q,v,[idx(i,rows) for i in range(l,h+1)])
    if any(edge(*e) in draft.edges for i in breaks for e in zip(columns[i],columns[i][1:])):
        raise Problem('duplicate')
    before = draft.edges.copy()
    angle = draft.settings[2] if len(draft.settings) > 2 else 35.
    strip_rule = Rule(int(rows), True, angle, FIXED_RIM, 0)
    r = draft._add(parts[0],grid,rules=(strip_rule,))
    replace_runs(r,parts,table)
    draft.edges.update(r.guides)
    validate(draft,draft.edges-before)
    draft.nodes = {y for x,y in anchors.values()}
    draft.lines = links([anchors[i][1] for i in breaks])
    draft.selected = {r.key}
    return r


def transition_order(a,b,reverse,offset):
    m,n = len(a.xyz)-1,len(b.xyz)-1
    if a.loop != b.loop:
        raise Problem('ring_mismatch')
    if a.loop:
        if (m+n)%2:
            raise Problem('transition_ring')
        def cost(sign,start):
            return sum(length(sub(a.xyz[i],b.xyz[(start+sign*int(i*n/m+.5))%n]))
                       for i in range(0,m,max(1,m//32)))
        _,sign,start = min((cost(k,j),k,j) for j in range(n) for k in (1,-1))
        sign = -sign if reverse else sign
        return [(start+offset+sign*i)%n for i in range(n+1)]
    if offset:
        raise Problem('offset_range',0,0)
    def score(line):
        return sum(length(sub(a.xyz[i],line[i])) for i in (0,-1))
    order = list(range(n+1))
    if (score(b.xyz[::-1])<score(b.xyz)) != reverse:
        order.reverse()
    return order


def adaptive_strip(result,a,b,rule,amount,rows,reverse,offset,trail):
    draft = result.draft
    surf = draft.surface
    m,n = len(a.xyz)-1,len(b.xyz)-1
    if max(m,n)>32768:
        raise Problem('dense')
    order = transition_order(a,b,reverse,offset)
    target = [b.xyz[i] for i in order]
    refs = [b.refs[i] for i in order]
    # Cut an annulus along two regular rails. Each half must have even perimeter.
    cuts = [(0,0)]
    if a.loop:
        i = m//2
        j = min(range(1+(1-i%2),n,2),key=lambda k:abs(k/n-i/m))
        cuts.append((i,j))
    cuts.append((m,n))
    anchors = promote(draft,{ref for i,j in cuts for ref in (a.refs[i],refs[j])})
    width = min(m,n)
    match = [(along(a.xyz,i/width),along(target,i/width)) for i in range(width+1)]
    arcs = [None if trail else smooth_arc(surf,p,q,12) for p,q in match]
    minimum = max(len(transition.levels(u-i,v-j))+1 for (i,j),(u,v) in zip(cuts,cuts[1:]))
    ts = row_fractions(a,b,match,rule,amount,rows,trail,arcs,minimum)
    rows = len(ts)-1
    if max(m,n)*rows>32768:
        raise Problem('dense')
    def rail(i,j,extra):
        p,q = a.xyz[i],target[j]
        times = ts if not extra else [k/(rows+1) for k in range(rows+2)]
        arc = None if trail else smooth_arc(surf,p,q,12)
        offsets = travel_offsets(trail,times)
        points = [p]
        for t,delta in list(zip(times,offsets))[1:-1]:
            raw = along(arc,t) if arc else add(mix(p,q,t),delta)
            pos = surf.closest(raw)
            if length(sub(pos,raw))>max(length(sub(p,q)),surf.size*1.e-6)*.45:
                raise Problem('project')
            points.append(pos)
        points.append(q)
        nodes = {0:anchors[a.refs[i]],len(times)-1:anchors[refs[j]]}
        if not a.loop and any(length(d)>surf.size*1.e-5 for d in offsets):
            for k in range(1,len(times)-1):
                nodes[k] = draft.new_point(points[k])
        if links([nodes[k] for k in sorted(nodes)]) & draft.edges:
            raise Problem('duplicate')
        return points,nodes
    rails = [rail(i,j,idx>0 and (n-m)%2) for idx,(i,j) in enumerate(cuts[:-1])]
    rails.append(rails[0] if a.loop else rail(m,n,(n-m)%2))
    def handles(path):
        return {k:anchors.get(x,x) for k,x in enumerate(path)
                if x in anchors or not isinstance(x,tuple)}
    parts,patches = [],[]
    for index,((i,j),(u,v)) in enumerate(zip(cuts,cuts[1:])):
        c,head = rails[index]
        d,tail = rails[index+1]
        grid,(left,right,start,end) = transition.weave(surf,a.xyz[i:u+1],target[j:v+1],c,d)
        # Reject a strip laid over the existing faces even with merge switched off.
        for face in grid.faces:
            pts = [grid.vertices[k] for k in face]
            for p,q in pairs(pts):
                inside = a.inside.get((p,q)) or b.inside.get((p,q))
                if inside is not None and dot(normal(pts),cross(sub(q,p),sub(inside,p)))>=0:
                    raise Problem('outward')
        part = []
        for ids,nodes,back in ((left,handles(a.refs[i:u+1]),False),(end,tail,False),
                               (right,handles(refs[j:v+1]),True),(start,head,True)):
            keys = sorted(nodes,reverse=back)
            for l,h in zip(keys,keys[1:]):
                part.append(nodes[l])
                grid.rims.append(tuple(ids[h:l+1][::-1] if back else ids[l:h+1]))
        parts.append(part)
        patches.append(([part],grid))
    if a.loop:
        grid = stitch(perimeters(parts),patches,surf.size)
        if any(k>1 for k in Counter(e for f in grid.faces for e in pairs(f)).values()):
            raise Problem('fold')
    before = draft.edges.copy()
    angle = draft.settings[2] if len(draft.settings) > 2 else 35.
    strip_rule = Rule(int(rows), True, angle, FIXED_RIM, 0)
    region = draft._add(parts[0],grid,rules=(strip_rule,))
    if a.loop:
        region.replace(parts,grid,rules=(strip_rule,)*len(parts))
        draft.edges.update(region.guides)
    validate(draft,draft.edges-before)
    draft.selected = {region.key}
    result.rows,result.columns,result.target = rows,m,target
    result.region_key = region.key
    result.bridge_grid = region.grid
    result.bridge_loop = bool(a.loop)
    result.transitions.append((region.key,m,n))
    return region


def bridge(s,first,second,rule=0,amount=1.,rows=8,reverse=False,offset=0,merge=True,trail=None,
           adaptive=False):
    if amount<=0 or rule not in (0,1,2):
        raise Problem('dense')
    transition_needed = False
    if trail and not second:
        draft = clone(s)
        draft.end_stroke()
        ids = promote(draft,first)
        left = set(ids.values())
        editable(draft,left)
        path = front(draft,left)
        a = Rim(draft,path)
        displacement = sub(trail[-1],trail[0])
        far = [s.surface.closest(add(p,displacement)) for p in a.xyz]
        copies = {}
        for ref,p in zip(a.refs,far):
            if not isinstance(ref,tuple) and ref not in copies:
                copies[ref] = draft.new_point(p)
        b = Rim(draft,[copies[i] for i in path])
        anchors = {k:(ref,copies[ref]) for k,ref in enumerate(a.refs) if ref in copies}
        match = list(zip(a.xyz,far))
    else:
        draft,left,right = selection(s,first,second,False)
        a,b = (Rim(draft,front(draft,ids)) for ids in (left,right))
        transition_needed = adaptive and len(a.xyz)!=len(b.xyz)
        if not transition_needed:
            anchors,match = align(draft,a,b,reverse,offset)
    result = Result(draft)
    if transition_needed:
        r = adaptive_strip(result,a,b,rule,amount,rows,reverse,offset,trail)
    else:
        result.unused = abs(len(a.xyz)-len(b.xyz)) if second or not trail else 0
        arcs = [None if trail else smooth_arc(draft.surface,p,q,12) for p,q in match]
        ts = row_fractions(a,b,match,rule,amount,rows,trail,arcs)
        r = build_strip(draft,a,b,anchors,match,ts,trail,arcs)
        result.rows,result.columns = len(ts)-1,len(match)-1
        result.target = [q for p,q in match]
        result.region_key = r.key
        result.bridge_grid = r.grid
        result.bridge_loop = bool(a.loop)
        if match:
            result.first_pair = [match[0][0], match[0][1]]
    if merge:
        owners = {key for key in a.owners|b.owners if draft.regions[key].guides & r.guides}
        if owners:
            result.merges.append(connected_merge(draft,owners|{r.key}))
    return result
