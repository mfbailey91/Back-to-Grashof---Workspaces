"""Meridian band sweeps for the three independently proved Narrow profiles."""
from fractions import Fraction as Q
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt

import numpy as np
from numpy.polynomial.legendre import leggauss
from scipy.integrate import simpson

from ..uru_02f._predicate_math import Interval,root,trig
from ..uru_02f5d.reconstruct.topology import Mesh
from ..uru_02f5f import edges, verify_edges, verify_shoulders


ALPHA=radians(13)
EDGE_LEAVES=96
# Levels share the same rational endpoints and include every detected event.
LEVELS=((12,8,6),(24,16,12),(48,32,24))
BRACKET=Q(1,10**8)
SHELL_INSET=Q(1,10**12)


@lru_cache(maxsize=4096)
def meridian(lengths,r):
    c=lengths[2]
    yaw=sqrt(max(0,float(r)**2-(float(c)/sin(ALPHA))**2))
    sine=trig(Q(13),True)[1]
    hmin=Interval(c/sine.hi,c/sine.lo)
    y2=Interval.point(r*r)-hmin.square()
    yaw_bounds=root(Interval(max(0,y2.lo),max(0,y2.hi))).json()
    packet=edges.produce(lengths,r*r,budget=EDGE_LEAVES)
    cover=verify_edges.check(lengths,r*r,packet)
    if cover is None:
        raise ValueError("mixed boundary partition failed independent review")
    kind,shoulder=verify_shoulders.shoulder_bound(lengths,r*r)
    if shoulder is None:
        raise ValueError("double-shoulder interval is unresolved")
    return {"r":str(r),"yaw":yaw,"yaw_bounds":yaw_bounds,"edge_packet":packet,"L":cover["L"],"U":cover["U"],
            "active":[cover[k] for k in ("active_lower_candidates","active_upper_candidates")],"B":shoulder.json(),"shoulder_mode":kind}


def mid(v):
    return float(sum(map(Q,v))/2)


def event_gap(lengths,r,event):
    row=meridian(lengths,r)
    ylo,yhi=map(Q,row["yaw_bounds"])
    if event=="polar-birth":
        ulo,uhi=map(Q,row["U"])
        return ylo-uhi,yhi-ulo
    if event=="central-birth":
        lo,hi=map(Q,row["L"])
        blo,bhi=map(Q,row["B"])
        return min(ylo,lo)-bhi,min(yhi,hi)-blo
    if event=="central-yaw":
        lo,hi=map(Q,row["L"])
        return lo-yhi,hi-ylo
    raise ValueError("unknown signed-band event")


def root_bracket(lengths,lo,hi,event):
    original=(lo,hi)
    low=event_gap(lengths,lo,event)
    high=event_gap(lengths,hi,event)
    if low[1]<0<high[0]:
        sign=1
    elif high[1]<0<low[0]:
        sign=-1
    else:
        raise ValueError(f"event has no strict sign bracket: {event} {(low,high)}")
    for _ in range(42):
        if hi-lo<=BRACKET:
            break
        first,second=(2*lo+hi)/3,(lo+2*hi)/3
        narrowed=False
        for r in (first,second):
            gap=event_gap(lengths,r,event)
            if (gap[1]<0 and sign==1) or (gap[0]>0 and sign==-1):
                lo=r
                narrowed=True
            elif (gap[0]>0 and sign==1) or (gap[1]<0 and sign==-1):
                hi=r
                narrowed=True
        if not narrowed:
            break
    return {"event":event,"initial":list(map(str,original)),"bracket":[str(lo),str(hi)],
            "gaps":[list(map(str,event_gap(lengths,r,event))) for r in (lo,hi)],"estimate":str((lo+hi)/2),
            "radius_width":float(hi-lo)}


def scope_data(physical,record):
    lengths=tuple(map(Q,physical["abc"]))
    arm=record["arm"]
    rlo,rhi=[tuple(map(Q,interval)) for interval in record["radius"]]
    lo,hi=rlo[1]+SHELL_INSET,rhi[0]-SHELL_INSET
    events={}
    if arm=="02":
        # The independently admitted lower radial bound is the yaw tangent.
        # Preserve the isolated apex exactly in the chart rather than
        # inventing a tiny ring from an inward numerical offset.
        lo=sum(rlo)/2
        events["yaw-apex"]={"event":"yaw-apex","bracket":list(map(str,rlo)),
            "estimate":str(lo),"radius_width":float(rlo[1]-rlo[0])}
    if arm=="10":
        event=root_bracket(lengths,lo,hi,"polar-birth")
        events["polar-birth"]=event
        events["central-yaw"]=root_bracket(lengths,lo,hi,"central-yaw")
    if arm=="06":
        events["central-birth"]=root_bracket(lengths,lo,hi,"central-birth")
        _,_,turn=verify_shoulders.limits()
        c=lengths[-1]
        events["central-join"]={"event":"central-join",
            "bracket":[str(turn.lo+c),str(turn.hi+c)],
            "estimate":str(turn.hi+c+SHELL_INSET),"radius_width":float(turn.hi-turn.lo+SHELL_INSET)}
    representation={"arm":arm,"shell_end_enclosures":[list(map(str,rlo)),list(map(str,rhi))],
                    "events":events,"shell_sample_endpoints":list(map(str,(lo,hi)))}
    return lengths,lo,hi,events,representation


def plan(arm,lo,hi,events):
    def event(name):
        return Q(events[name]["estimate"])

    bands=[("positive",1,(lo,hi),"whole")]
    if arm=="02":
        return bands+[("negative-central",-1,(lo,hi),"whole")]
    start=lo if arm=="06" else event("polar-birth")
    bands.extend((name,-1,(start,hi),name) for name in ("negative-upper","negative-lower"))
    if arm=="10":
        bands.append(("negative-central",-1,(lo,event("central-yaw"),hi),"central"))
    else:
        knots=(event("central-birth"),event("central-join"),hi)
        bands.extend(("negative-central",-1,knots,mode) for mode in ("central-top","central-bottom"))
    return bands


def row_band(lengths,arm,r,row_type,marks):
    if row_type=="whole":
        if r==marks.get("yaw-apex"):
            return 0.,0.,True,True,None
        h=float(lengths[-1])/sin(ALPHA)
        y=sqrt(max(0,float(r)**2-h*h))
        return -y,y,True,True,None
    row=meridian(lengths,r)
    y=row["yaw"]
    if row_type in ("negative-upper","negative-lower"):
        floor=mid(row["U"])
        if r==marks.get("polar-birth"):
            floor=y
        if floor>y:
            raise ValueError("polar lower boundary exceeds yaw")
        if row_type=="negative-upper":
            return floor,y,floor==y,True,row
        return -y,-floor,True,floor==y,row
    l=mid(row["L"])
    if r==marks.get("central-yaw"):
        l=y
    top=min(y,l)
    if row_type=="central":
        return -top,top,top==y,top==y,row
    floor=0 if r>=marks["central-join"] else mid(row["B"])
    if r==marks["central-birth"]:
        floor=top=(floor+top)/2
    if floor>top:
        raise ValueError("central lower boundary exceeds upper boundary")
    if row_type=="central-top":
        return floor,top,floor==y,top==y,row
    return -top,-floor,top==y,floor==y,row


def radial_ticks(knots,count):
    points=[]
    # Each whole chart gets at least one interval per event-separated domain.
    for a,b in zip(knots[:-1],knots[1:],strict=True):
        segments=max(2,round(count*float((b-a)/(knots[-1]-knots[0]))))
        points.extend(a+(b-a)*Q(i,segments) for i in range(segments))
    return points+[knots[-1]]


def azimuth(r,z,c):
    h=sqrt(max(0,r*r-z*z))
    return max(0.,ALPHA-asin(min(1.,c/h)))


def mapped(r,z,angular,sheet,c,on_yaw=False):
    h=sqrt(max(0,r*r-z*z))
    phi=0. if on_yaw else angular*azimuth(r,z,c)
    return sheet*h*cos(phi),h*sin(phi),z


class Geometry:
    """Combine shared parameter boundaries by exact equality."""
    def __init__(self):
        self.vertices=[]
        self.ids={}
        self.triangles=[]
        self.bands=[]

    def vertex(self,v):
        tag=self.ids.get(v)
        if tag is None:
            tag=len(self.vertices)
            self.vertices.append(v)
            self.ids[v]=tag
        return tag

    def quad(self,ids,flip,band):
        if flip:
            ids=ids[::-1]
        for f in (ids[:3],(ids[0],ids[2],ids[3])):
            if len(set(f))>2:
                self.triangles.append(f)
                self.bands.append(band)

    def mesh(self):
        return Mesh(np.array(self.vertices),np.array(self.triangles,dtype=np.int32),
                    np.empty((0,3)))


def diameter(chart_rows,c,nz,nphi):
    values=[]
    for (ra,la,ha,*_), (rb,lb,hb,*__) in zip(chart_rows[:-1],chart_rows[1:],strict=True):
        dz=max(ha-la,hb-lb)/nz+max(abs(la-lb),abs(ha-hb))
        dr=rb-ra
        hmax=rb
        da=2*ALPHA/nphi+abs(azimuth(ra,(la+ha)/2,c)-azimuth(rb,(lb+hb)/2,c))
        dh=max(abs(sqrt(max(0,ra*ra-z*z))-sqrt(max(0,rb*rb-w*w)))
               for z,w in ((la,lb),(ha,hb),((la+ha)/2,(lb+hb)/2)))
        values.append(sqrt(dr*dr+dz*dz+dh*dh+(hmax*da)**2)*2)
    return max(values)


def sweep_chart(geometry,rows,sheet,c,nz,nphi,band,mode):
    def vertex(i,j,k):
        r,lo,hi,ylo,yhi,*_=rows[i]
        z=lo if j==0 or lo==hi else hi if j==nz else lo+(hi-lo)*j/nz
        return geometry.vertex(mapped(r,z,2*k/nphi-1,sheet,c,
                  on_yaw=(j==0 and ylo) or (j==nz and yhi) or (lo==hi and (ylo or yhi))))

    def face(i,j,k,axes,reverse):
        points=[]
        for b,d in ((0,0),(1,0),(1,1),(0,1)):
            coord=[i,j,k]
            coord[axes[0]]+=b
            coord[axes[1]]+=d
            points.append(vertex(*coord))
        geometry.quad(tuple(points),reverse != (sheet==1),band)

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


def integrate(rows,c,z_order):
    nodes,weights=leggauss(z_order)
    values=[]
    for r,lo,hi,*_ in rows:
        z=lo+(hi-lo)*(nodes+1)/2
        h=np.sqrt(np.maximum(0,r*r-z*z))
        angle=np.maximum(0,ALPHA-np.arcsin(np.clip(c/h,0,1)))
        values.append(r*(hi-lo)*np.dot(weights,angle))
    rr=[row[0] for row in rows]
    return float(simpson(values,x=rr)),float(np.trapezoid(values,x=rr))


def construct(physical,checked,resolution,data=None):
    lengths,lo,hi,events,metadata=scope_data(physical,checked) if data is None else data
    arm=checked["arm"]
    c=float(lengths[-1])
    nr,nz,nphi=resolution
    geometry=Geometry()
    markers={key:Q(event["estimate"]) for key,event in events.items()}
    seen={}
    bands={}
    audits=[]
    for name,sheet,knots,mode in plan(arm,lo,hi,events):
        ticks=radial_ticks(knots,nr)
        chart=[]
        for r in ticks:
            lower,upper,at_low,at_high,receipt=row_band(lengths,arm,r,mode,markers)
            chart.append((float(r),lower,upper,at_low,at_high))
            if receipt is not None:
                seen[str(r)]=receipt
        sweep_chart(geometry,chart,sheet,c,nz,nphi,name,mode)
        volume,trapezoid=integrate(chart,c,32)
        quadrature_fine,_=integrate(chart,c,64)
        prior=bands.setdefault(name,{"volume":0.,"z_quadrature_delta":0.,"r_quadrature_delta":0.})
        prior["volume"]+=quadrature_fine
        prior["z_quadrature_delta"]+=abs(volume-quadrature_fine)
        prior["r_quadrature_delta"]+=abs(volume-trapezoid)
        audits.append({"name":name,"mode":mode,"knots":list(map(str,knots)),
                      "radial_rows":[str(r) for r in ticks],"patch_diameter":diameter(chart,c,nz,nphi)})
    return geometry.mesh(),geometry.bands,{"scope":metadata,"resolution":list(resolution),"quadrature":bands,
        "charts":audits,"sampled_patch_diameter":max(row["patch_diameter"] for row in audits),
        "angular_chord_bound":float(hi)*(1-cos(ALPHA/nphi)),"radius_packets":seen}
