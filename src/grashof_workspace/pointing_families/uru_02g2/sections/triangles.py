"""Cut the coordinates realized by an exported mesh, independent of its producer."""
from collections import Counter, defaultdict
from fractions import Fraction as Q
from functools import lru_cache
from math import sqrt

import numpy as np

from .wire import cross, dot, subtract, vector


def _candidates(vertices, faces, plane):
    normal = np.asarray(plane.normal,float)
    offset = float(plane.offset)
    values = vertices@normal-offset
    magnitude = np.abs(vertices)@np.abs(normal)+abs(offset)
    error = 32*np.finfo(float).eps*magnitude+np.finfo(float).tiny
    signs = np.where(values>error,1,np.where(values< -error,-1,0))
    grades = signs[faces]
    return np.flatnonzero((grades.max(axis=1)>=0)&(grades.min(axis=1)<=0))


def _oriented(pair, direction):
    a,b = pair
    return pair if dot(subtract(b,a),direction)>=0 else (b,a)


def triangle_cut(mesh, plane):
    """Intersect exact serialized floats. Cancel oriented coplanar interiors."""
    vertices = mesh.vertices.astype(np.float64,copy=False)
    faces = mesh.faces
    @lru_cache(maxsize=None)
    def concrete(index):
        p = tuple(Q(float(v)) for v in vertices[index])
        return p, plane.distance_numerator(p)

    @lru_cache(maxsize=None)
    def cross_edge(a, b):
        lhs,x = concrete(a)
        rhs,y = concrete(b)
        t = -x/(y-x)
        return tuple(p+t*(q-p) for p,q in zip(lhs,rhs,strict=True))

    coplanar = Counter()
    directed = defaultdict(set)
    isolated = set()
    coincident = set()
    for index in _candidates(vertices,faces,plane):
        f = tuple(map(int,faces[index]))
        points, tests = zip(*(concrete(j) for j in f),strict=True)
        surface_normal = cross(subtract(points[1],points[0]),subtract(points[2],points[0]))
        if not any(tests):
            sign = 1 if dot(surface_normal,plane.normal)>0 else -1
            for a,b in zip(points,points[1:]+points[:1],strict=True):
                key = tuple(sorted((a,b)))
                coplanar[key] += sign if a<b else -sign
            continue
        found = set(p for p,t in zip(points,tests,strict=True) if not t)
        for j,k in ((0,1),(1,2),(2,0)):
            if tests[j]*tests[k]<0:
                found.add(cross_edge(*sorted((f[j],f[k]))))
        if len(found)==2:
            pair = tuple(sorted(found))
            if tests.count(0)==2:
                coincident.add(pair)
            directed[pair].add(_oriented(pair,cross(plane.normal,surface_normal)))
        elif len(found)==1:
            isolated.update(found)
    for raw in mesh.points:
        p = tuple(Q(float(v)) for v in raw)
        if plane.distance_numerator(p)==0:
            isolated.add(p)
    for pair, count in coplanar.items():
        if count:
            directed[pair] = {pair if count>0 else pair[::-1]}
    segments = [next(iter(choices)) for _,choices in sorted(directed.items()) if len(choices)==1]
    spans = sorted(pair for pair in coincident if len(directed[pair])>1)
    points = sorted(isolated-{q for pair in segments+spans for q in pair})
    loops, open_chains = _loops(segments)
    signed_areas = [_signed_area(loop,plane) for loop in loops]
    return {"segments":segments,"coincident_strata":spans,"points":points,"loops":loops,
            "open_chains":open_chains,"area_model2":abs(sum(signed_areas)),
            "signed_loop_areas_model2":signed_areas}


def _loops(segments):
    links = defaultdict(set)
    incoming = Counter()
    for a,b in segments:
        links[a].add(b)
        incoming[b] += 1
    remaining = set(segments)
    loops, chains = [], []
    while remaining:
        origin,destination = min(remaining)
        remaining.remove((origin,destination))
        chain = [origin,destination]
        while destination!=origin and len(links[destination])==1 and incoming[destination]==1:
            following = next(iter(links[destination]))
            if (destination,following) not in remaining:
                break
            remaining.remove((destination,following))
            chain.append(following)
            destination = following
        (loops if chain[0]==chain[-1] else chains).append(chain)
    return loops, chains


def _signed_area(loop, plane):
    u,v = plane.basis()
    projected = [(dot(p,u),dot(p,v)) for p in loop]
    sum_cross = sum(x*y2-y*x2 for (x,y),(x2,y2) in zip(projected[:-1],projected[1:],strict=True))
    return float(sum_cross)/2/sqrt(float(dot(u,u)*dot(v,v)))


def line_intervals_xy(section, y):
    """Pair parity transitions through an exact XY section at an exact y."""
    y = Q(y)
    if section["open_chains"]:
        return {"intervals":[],"contacts":[],"status":"OPEN"}
    ticks = Counter()
    boundary = set()
    boundary_spans = []
    for a,b in section["segments"] + section["coincident_strata"]:
        if a[1]==b[1]==y:
            boundary_spans.append(tuple(sorted((a[0],b[0]))))
            continue
        if a[1]==y:
            boundary.add(a[0])
        if b[1]==y:
            boundary.add(b[0])
        low,high = sorted((a,b),key=lambda p:p[1])
        if low[1] <= y < high[1]:
            x = low[0]+(y-low[1])*(high[0]-low[0])/(high[1]-low[1])
            ticks[x] += 1
    hits = sorted(x for x,n in ticks.items() if n%2)
    if len(hits)%2:
        return {"intervals":[],"contacts":[],"status":"OPEN"}
    spans = sorted(list(zip(hits[::2],hits[1::2],strict=True))+boundary_spans)
    intervals = []
    for a,b in spans:
        if intervals and a<=intervals[-1][1]:
            intervals[-1] = intervals[-1][0],max(b,intervals[-1][1])
        else:
            intervals.append((a,b))
    contacts = sorted(p for p in boundary|{p[0] for p in section["points"] if p[1]==y}
                      if not any(a<=p<=b for a,b in intervals))
    return {"intervals":[list(map(str,span)) for span in intervals],
            "contacts":list(map(str,contacts)),"status":"COMPLETE"}


def wire_cut(result):
    def point(p):
        return list(map(str,p))
    return {**result,
            **{name:[[point(p) for p in item] for item in result[name]]
               for name in ("segments","coincident_strata","loops","open_chains")},
            "points":[point(p) for p in result["points"]]}
