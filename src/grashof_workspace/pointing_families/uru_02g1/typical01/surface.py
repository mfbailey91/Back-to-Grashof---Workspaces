"""Seam-conforming boundary patches for the admitted 01 Typical90 chart."""
from collections import defaultdict,deque
from math import cos,pi,sin,sqrt

import numpy as np
from scipy.integrate import quad

from ...uru_02f5d.reconstruct.topology import Mesh
from .domain import ANGLE,RI,RO,half_angle,split


LEVELS=((12,10,16),(24,20,32),(48,40,64))


def value(lo,hi,i,n):
    return lo if i==0 else hi if i==n else lo+(hi-lo)*i/n


class Patches:
    def __init__(self):
        self.vertices=[]
        self.find={}
        self.faces=[]
        self.region=[]

    def vertex(self,r,t,theta,sign):
        if t==r:
            point=(0.,0.,sign*r)
        else:
            h=sqrt((r-t)*(r+t))
            point=(h*cos(theta),h*sin(theta),sign*t)
        if point not in self.find:
            self.find[point]=len(self.vertices)
            self.vertices.append(point)
        return self.find[point]

    def grid(self,ni,nj,coordinates,region):
        previous=[self.vertex(*coordinates(0,j)) for j in range(nj+1)]
        for i in range(1,ni+1):
            current=[self.vertex(*coordinates(i,j)) for j in range(nj+1)]
            for j in range(nj):
                a,b,c,d=previous[j],current[j],current[j+1],previous[j+1]
                for face in ((a,b,c),(a,c,d)):
                    if len(set(face))==3:
                        self.faces.append(face)
                        self.region.append(region)
            previous=current

    def finish(self):
        vertices=np.asarray(self.vertices)
        mesh=np.asarray(self.faces,dtype=np.int32)
        edges=defaultdict(list)
        for i,(a,b,c) in enumerate(mesh):
            for x,y in ((a,b),(b,c),(c,a)):
                edges[(min(x,y),max(x,y))].append((i,x<y))
        bad=[(pair,len(items)) for pair,items in edges.items() if len(items)!=2]
        if bad:
            raise ValueError(f"seam or cap unmatched edges: {bad[:7]}")
        graph=defaultdict(list)
        for (a,da),(b,db) in edges.values():
            flip=da==db
            graph[a].append((b,flip))
            graph[b].append((a,flip))
        status={}
        for first in range(len(mesh)):
            if first in status:
                continue
            status[first]=False
            queue=deque([first])
            shell=[]
            while queue:
                a=queue.popleft()
                shell.append(a)
                for b,opposite in graph[a]:
                    wanted=status[a]!=opposite
                    if b not in status:
                        status[b]=wanted
                        queue.append(b)
                    elif wanted!=status[b]:
                        raise ValueError("patch seam has inconsistent orientation")
            shell=np.array(shell)
            switched=[i for i in shell if status[i]]
            mesh[switched]=mesh[switched,::-1]
            tri=vertices[mesh[shell]]
            if np.einsum("ij,ij->",tri[:,0],np.cross(tri[:,1],tri[:,2]))<0:
                mesh[shell]=mesh[shell,::-1]
        return Mesh(vertices,mesh,np.empty((0,3)))


def limit_angles(r,t,charts):
    if charts=="middle":
        return half_angle(r,t,rear_one_sided=True)
    return half_angle(r,t)


def rearrange(i,n):
    # Preserve shared endpoint identities across the rear seam and ±180°.
    if i==0:
        return ANGLE
    if i==n:
        return -ANGLE
    if 2*i==n:
        return pi
    angle=ANGLE+(2*pi-2*ANGLE)*i/n
    return angle if angle<pi else angle-2*pi


def boundary(resolution):
    nr,nt,np_=resolution
    ns=np_//2
    ri=float(sum((RI.lo,RI.hi))/2)
    ro=float(RO)
    p=Patches()

    def r_tick(i):
        # Sine-squared radial distribution resolves both radial contacts
        # without introducing a numerical cutoff at either boundary.
        weight=sin(pi*i/(2*nr))**2
        return ri if i==0 else ro if i==nr else ri+(ro-ri)*weight

    for sign in (-1,1):
        for side in (-1,1):
            for mode in ("low","middle"):
                def sheet(i,j):
                    r=r_tick(i)
                    t0,t1=split(r)
                    t=value(0,t0,j,nt) if mode=="low" else value(t0,t1,j,nt)
                    return r,t,side*limit_angles(r,t,mode),sign
                p.grid(nr,nt,sheet,f"side-{sign}-{side}-{mode}")

        def seam(i,j):
            r=r_tick(i)
            return r,split(r)[1],rearrange(j,ns),sign
        p.grid(nr,ns,seam,f"rear-{sign}")

        for rd,label in ((ri,"inner"),(ro,"outer")):
            t0,t1=split(rd)
            for mode,limits in (("low",(0,t0)),("middle",(t0,t1)),("pole",(t1,rd))):
                if limits[0]==limits[1]:
                    continue
                def cap(i,j):
                    t=value(*limits,i,nt)
                    half=ANGLE if mode=="pole" else limit_angles(rd,t,mode)
                    return rd,t,value(-half,half,j,np_),sign
                p.grid(nt,np_,cap,f"{label}-{sign}-{mode}")
            if t1!=rd:
                def polar_rear(i,j):
                    return rd,value(t1,rd,i,nt),rearrange(j,ns),sign
                p.grid(nt,ns,polar_rear,f"{label}-{sign}-pole-rear")

    mesh=p.finish()
    return mesh,p.region


def quadrature():
    ri=float(sum((RI.lo,RI.hi))/2)
    ro=float(RO)
    def radial(r):
        t0,t1=split(r)
        first,err1=quad(lambda t:half_angle(r,t),0,t0,epsabs=1e-11)
        second,err2=quad(lambda t:half_angle(r,t,rear_one_sided=True),t0,t1,epsabs=1e-11)
        return 4*r*(first+second+pi*(r-t1)),4*r*(err1+err2)
    volume,error=quad(lambda r:radial(r)[0],ri,ro,epsabs=1e-9)
    inner,_=quad(lambda r:radial(r)[1],ri,ro,epsabs=1e-10)
    return {"value":volume,"outer_error_estimate":error,"inner_error_estimate":inner,
            "units":"model units cubed","scope":"numerical quadrature with separate seam intervals"}
