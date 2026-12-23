"""Boundary patches for admitted signed Narrow surfaces and finite cut metrics."""
from fractions import Fraction as Q
from math import asin, atan2, cos, pi, sin, sqrt

import numpy as np

from ...uru_02f5d.reconstruct.topology import Mesh
from ...uru_02g_atlas import signed as basis
from .positive import limit_y, numerical_bounds
from .triangles import triangle_cut
from .wire import Plane


def _quad_indices(i,j,k,axes):
    indices=[]
    for b,d in ((0,0),(1,0),(1,1),(0,1)):
        xyz=[i,j,k]
        xyz[axes[0]]+=b
        xyz[axes[1]]+=d
        indices.append(tuple(xyz))
    return indices


def sweep(geometry,rows,sheet,c,nz,nphi,name,mode,spacing="cosine",stable=False,knots=None):
    """Reuse the published patch incidence. Replace only the height law."""
    def vertex(i,j,k):
        r,lo,hi,a,b,*_=rows[i]
        if j==0 or lo==hi:
            z=lo
        elif j==nz:
            z=hi
        else:
            v=(knots[j]+1)/2 if knots is not None else j/nz
            if spacing=="cosine":
                z=(lo+hi)/2+(hi-lo)/2*sin(pi*(2*v-1)/2)
            elif spacing=="latitude":
                l,h=asin(lo/r),asin(hi/r)
                z=r*sin(l+(h-l)*v)
            else:
                # This branch preserves the operation ordering of the
                # original registered linear height patch.
                z=lo+(hi-lo)*j/nz
        angular=2*k/nphi-1
        apex=(j==0 and a) or (j==nz and b) or (lo==hi and (a or b))
        if stable:
            h=sqrt(max(0.,(r-z)*(r+z)))
            if apex:
                phi=0.
            else:
                yaw_y=limit_y(r,z,c)
                phi=angular*atan2(yaw_y,c/sin(basis.ALPHA)+yaw_y*cos(basis.ALPHA)/sin(basis.ALPHA))
            point=sheet*h*cos(phi),h*sin(phi),z
        else:
            point=basis.mapped(r,z,angular,sheet,c,on_yaw=apex)
        return geometry.vertex(point)

    def face(i,j,k,axes,reverse):
        points=[vertex(*index) for index in _quad_indices(i,j,k,axes)]
        geometry.quad(tuple(points),reverse!=(sheet==1),name)

    nr=len(rows)-1
    for i in range(nr):
        for j in range(nz):
            face(i,j,0,(0,1),True)
            face(i,j,nphi,(0,1),False)
        for k in range(nphi):
            low_join=(mode=="central-top" and rows[i][1]==0==rows[i+1][1])
            high_join=(mode=="central-bottom" and rows[i][2]==0==rows[i+1][2])
            if not low_join:
                face(i,0,k,(0,2),False)
            if not high_join:
                face(i,nz,k,(0,2),True)
    for j in range(nz):
        for k in range(nphi):
            face(0,j,k,(1,2),True)
            face(nr,j,k,(1,2),False)


def original_charts(case, physical, record):
    evidence=record["evidence"]
    scope=evidence["scope"]
    lengths=tuple(map(Q,physical["abc"]))
    arm=case.split("-")[0]
    marks={key:Q(value["estimate"]) for key,value in scope["events"].items()}
    charts=[]
    for info in evidence["charts"]:
        name,mode=info["name"],info["mode"]
        rows=[]
        for word in info["radial_rows"]:
            r=Q(word)
            low,high,a,b,_=basis.row_band(lengths,arm,r,mode,marks)
            rows.append((float(r),low,high,a,b))
        charts.append((name,mode,rows))
    return charts


def experimental_positives(chart, rows, old_resolution):
    _,nz,nphi=old_resolution
    c=float(chart.lengths[-1])
    wires={}
    for style in ("linear","latitude","cosine"):
        patch=basis.Geometry()
        sweep(patch,rows,1,c,nz,nphi,"positive","whole",style)
        mesh=patch.mesh()
        wires[style]=Mesh(mesh.vertices.astype(np.float32),mesh.faces,mesh.points)
    return wires


def cap_knots(chart, starter, tolerance):
    """Use event boundaries and sampled chord deviations to place height knots."""
    _,upper,h0,c=numerical_bounds(chart)
    zmax=sqrt((upper-h0)*(upper+h0))
    def boundary(t):
        z=zmax*sin(pi*t/2)
        h=sqrt((upper-z)*(upper+z))
        return np.asarray((h,limit_y(upper,z,c),z))
    leaves=[]
    pending=[(-1+2*i/starter,-1+2*(i+1)/starter,0) for i in range(starter-1,-1,-1)]
    maximum=0.
    while pending:
        lo,hi,depth=pending.pop()
        a,b=boundary(lo),boundary(hi)
        error=max(float(np.linalg.norm(boundary(lo+f*(hi-lo))-(a+f*(b-a)))) for f in (.25,.5,.75))
        if error>tolerance and depth<16:
            mid=(lo+hi)/2
            pending.extend(((mid,hi,depth+1),(lo,mid,depth+1)))
        else:
            leaves.append(lo)
            maximum=max(maximum,error)
    return leaves+[1.],maximum


def positive_mesh(chart, resolution):
    nr,nz,nphi=resolution
    lo,hi,h0,c=numerical_bounds(chart)
    lower=max(lo,h0)
    rows=[]
    for i in range(nr+1):
        r=lower if i==0 else hi if i==nr else lower+(hi-lower)*i/nr
        z=sqrt(max(0.,(r-h0)*(r+h0)))
        rows.append((r,-z,z,True,True))
    tolerance=float(sum(chart.lengths))/(3*nz*nz)
    knots,error=cap_knots(chart,nz,tolerance)
    builder=basis.Geometry()
    sweep(builder,rows,1,c,len(knots)-1,nphi,"positive","whole",stable=True,knots=knots)
    return builder.mesh(),{"height_intervals":len(knots)-1,"sampled_meridian_chord":error,
                           "sampled_meridian_chord_objective":tolerance,
                           "max_refinement_depth":16}


def negative_mesh(chart, source_rows, resolution):
    c=float(chart.lengths[-1])
    _,nz,nphi=resolution
    builder=basis.Geometry()
    for name,mode,rows in source_rows:
        if name!="positive":
            sweep(builder,rows,-1,c,min(96,nz),nphi,name,mode,stable=True)
    return builder.mesh()


def section_metrics(triangles, z):
    """Fast numerical diagnostic for noncontact cuts, with an exact fallback."""
    minimum=triangles[:,:,2].min(axis=1)
    maximum=triangles[:,:,2].max(axis=1)
    if np.any((minimum==z)|(maximum==z)):
        verts=triangles.reshape(-1,3)
        mesh=Mesh(verts,np.arange(len(verts)).reshape(-1,3),np.empty((0,3)))
        return triangle_cut(mesh,Plane.create((0,0,1),str(z)))["area_model2"]
    tri=triangles[(minimum<z)&(maximum>z)]
    if not len(tri):
        return 0.
    points=[]
    for step in (1,-1):
        other=np.roll(tri,step,axis=1)
        indices=np.where((tri[:,:,2]<z)&(other[:,:,2]>z))
        a,b=tri[indices],other[indices]
        p=a+(b-a)*((z-a[:,2])/(b[:,2]-a[:,2]))[:,None]
        points.append(p[np.argsort(indices[0])])
    if any(len(values)!=len(tri) for values in points):
        verts=tri.reshape(-1,3)
        mesh=Mesh(verts,np.arange(len(verts)).reshape(-1,3),np.empty((0,3)))
        return triangle_cut(mesh,Plane.create((0,0,1),str(z)))["area_model2"]
    p,q=points
    return float(abs(np.sum(p[:,0]*q[:,1]-p[:,1]*q[:,0]))/2)
