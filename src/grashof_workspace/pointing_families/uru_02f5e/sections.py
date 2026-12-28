"""Current planes and dimensional features in the shoulder frame."""
import numpy as np


def slice_mesh(mesh, axis, offset):
    tolerance=1e-10 * max(1,abs(offset),np.abs(mesh.vertices).max(initial=0))
    segments={}
    coplanar={}

    def key(point):
        return tuple(np.rint(np.array(point)/tolerance).astype(np.int64))

    def edge(first,second):
        points=sorted((key(first),key(second)))
        return tuple(points) if points[0]!=points[1] else None

    tri=mesh.vertices[mesh.faces]
    values=tri[:,:,axis]-offset
    selected=np.flatnonzero((values.min(axis=1)<=tolerance)&(values.max(axis=1)>=-tolerance))
    for index in selected:
        triangle=tri[index]
        v=values[index]
        zeros=np.abs(v)<=tolerance
        hits={}
        for i,j in ((0,1),(1,2),(2,0)):
            a,b=triangle[i],triangle[j]
            if zeros[i]:
                point=a.copy()
                point[axis]=offset
                hits[key(point)]=point.tolist()
            if zeros.all():
                pair=edge(a,b)
                if pair is not None:
                    old=coplanar.get(pair, (0,a.tolist(),b.tolist()))
                    coplanar[pair]=(old[0]+1,*old[1:])
            elif not zeros[i] and not zeros[j] and (v[i]<0)!=(v[j]<0):
                point=a+(b-a)*(-v[i]/(v[j]-v[i]))
                point[axis]=offset
                hits[key(point)]=point.tolist()
        if len(hits)==2:
            a,b=hits.values()
            segments[edge(a,b)]=[a,b]
    for pair,(count,a,b) in coplanar.items():
        if count==1:
            a[axis]=b[axis]=offset
            segments[pair]=[a,b]
    points=[p.tolist() for p in mesh.points if abs(p[axis]-offset)<=tolerance]
    for p in points:
        p[axis]=offset
    return {"axis":axis,"offset":offset,"segments":list(segments.values()),"points":points}
