"""Bounded, independently decoded finite diagnostics for reconstructed FL surfaces."""
from collections import Counter
from fractions import Fraction as Q
from math import atan2, fsum, hypot, pi, sqrt
from types import SimpleNamespace

import numpy as np
from scipy.integrate import quad
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from ..uru_02f._predicate_math import Interval as I, root
from ..uru_02f5e.registry import physical_id
from ..uru_02f5e import typical_verify
from . import records, triangles
from .sections import positive
from .sections.triangles import triangle_cut
from .sections.wire import Plane, request

POLICY = "uru.02g2.d08.fresh-sections.v1"
DENOMINATOR = 1_000_003
FLOAT_TOLERANCE = 256*np.finfo(np.float64).eps
AXIAL = (0,0,1)
N = I.point


def middle(bound):
    return float((bound.lo+bound.hi)/2)


def signed_reference(physical):
    try:
        return positive.admit(physical)
    except ValueError:
        return None


def typical_reference(physical):
    value=typical_verify.good_scope(physical)
    if value is None:
        return None
    (a,b,c),_=value
    inner=root(N(a*a+b*b)-root(N(2)).scale(a*b))+N(c)
    return a,b,c,inner,a+b-c


def event_heights(physical):
    narrow=signed_reference(physical)
    if narrow is not None:
        result=sorted({abs(middle(I(*map(Q,item["z"])))) for item in positive.contacts(narrow)})
        return result or [0.]
    typical=typical_reference(physical)
    if typical is None:
        return [0.,float(sum(map(Q,physical["abc"])))]
    a,b,c,inner,outer=typical
    return [middle(inner), float((inner.lo**2+a*a-b*b-c*c)/(2*a)), float(outer)]


def fresh_planes(physical, key, excluded=()):
    """32 exact planes in four strata, derived after binding both mesh hashes."""
    scale=sum(map(Q,physical["abc"]))
    key=records.digest({"candidate":key,"policy":POLICY,"physical_id":physical_id(physical)})
    declared=(plane if isinstance(plane,Plane) else Plane.create(plane["normal"],plane["offset"])
              for plane in excluded)
    seen={(plane.normal,plane.offset) for plane in declared}
    heights=event_heights(physical)
    roster=[]

    def uniform(index,attempt):
        bits=records.digest({"key":key,"index":index,"attempt":attempt})
        return int(bits[:12],16),int(bits[12:24],16)

    def add(normal, ticks, stratum):
        # Odd-denominator offsets also avoid the prior dyadic mesh vertices
        # and historical evenly spaced section tables.
        while True:
            if ticks % DENOMINATOR == 0:
                ticks+=1
            item=Plane.create(normal,Q(ticks,DENOMINATOR))
            signature=item.normal,item.offset
            if signature not in seen:
                seen.add(signature)
                roster.append((stratum,item))
                return
            ticks+=1

    for i in range(4):
        n,_=uniform(i,0)
        event=round(heights[i%len(heights)]*DENOMINATOR)
        perturbation=max(1,round(float(scale)*(1+n%23)*DENOMINATOR/65536))
        level=event+(1 if i%2 else -1)*perturbation
        add(AXIAL,level,"near-event")
        add(AXIAL,-level,"near-event")
    for i in range(4):
        n,_=uniform(i,1)
        peak=max(heights)
        level=max(1,round(peak*(1+n%13)/16*DENOMINATOR))
        add(AXIAL,level,"reflected")
        add(AXIAL,-level,"reflected")
    for i in range(8):
        n,m=uniform(i,2)
        normal=(1,2*(n%5)-4,2*(m%7)+1)
        offset=round(float(scale)*(i-3.4)*DENOMINATOR/23)
        add(normal,offset,"oblique")
    for i in range(8):
        n,_=uniform(i,3)
        axis=AXIAL if i%2 else (0,1,0)
        level=round(float(scale)*((n%1599)-799)*DENOMINATOR/8000)
        add(axis,level,"interior")
    return roster


def closed_cycles(origin,destination):
    if not len(origin):
        return 0,0
    values=set(map(int,origin))|set(map(int,destination))
    entries=Counter(map(int,origin))
    exits=Counter(map(int,destination))
    irregular=sum(entries[v]!=1 or exits[v]!=1 for v in values)
    if irregular:
        return 0,irregular
    successor=dict(zip(map(int,origin),map(int,destination),strict=True))
    loops=0
    while successor:
        current=next(iter(successor))
        while current in successor:
            current=successor.pop(current)
        loops+=1
    return loops,0


def section(mesh,plane):
    """Intersect actual delivered triangles, using exact arithmetic at contacts."""
    normal=np.asarray(plane.normal,dtype=float)
    offset=float(plane.offset)
    values=mesh.xyz@normal-offset
    uncertainty=32*np.finfo(float).eps*(abs(mesh.xyz)@abs(normal)+abs(offset))
    signs=np.where(values>uncertainty,1,np.where(values< -uncertainty,-1,0))
    hits=signs[mesh.faces]
    crosses=(hits.max(axis=1)>=0)&(hits.min(axis=1)<=0)
    if np.any(hits[crosses]==0) or len(mesh.points):
        raw=triangle_cut(SimpleNamespace(vertices=mesh.xyz,faces=mesh.faces,points=mesh.points),plane)
        segments=np.asarray(raw["segments"],dtype=float).reshape(-1,2,3)
        return segments,len(raw["loops"]),len(raw["open_chains"]),len(raw["points"]),len(raw["coincident_strata"])
    faces=mesh.faces[crosses]
    if not len(faces):
        return np.empty((0,2,3)),0,0,0,0
    first=faces
    second=faces[:,[1,2,0]]
    crossing=signs[first]!=signs[second]
    edge=np.sort(np.stack((first[crossing],second[crossing]),axis=1),axis=1)
    edge_nodes, tags=np.unique(edge,axis=0,return_inverse=True)
    left,right=edge_nodes.T
    t=values[left]/(values[left]-values[right])
    xyz=mesh.xyz[left]+t[:,None]*(mesh.xyz[right]-mesh.xyz[left])
    joins=tags.reshape(-1,2)
    p,q=xyz[joins[:,0]],xyz[joins[:,1]]
    raw=mesh.xyz[faces]
    face_normal=np.cross(raw[:,1]-raw[:,0],raw[:,2]-raw[:,0])
    flip=np.einsum("ij,ij->i",q-p,np.cross(normal,face_normal))<0
    joins[flip]=joins[flip,::-1]
    loops,open_ends=closed_cycles(joins[:,0],joins[:,1])
    return xyz[joins],loops,open_ends,0,0


def section_area(segments,normal):
    if not len(segments):
        return 0.
    n=np.asarray(normal,dtype=float)
    values=np.cross(segments[:,0],segments[:,1])@n
    return abs(fsum(values))/(2*float(np.linalg.norm(n)))


def line_intervals(segments, tolerance):
    if not len(segments):
        return []
    p,q=segments[:,0],segments[:,1]
    crosses=((p[:,1]<=0)&(q[:,1]>0))|((q[:,1]<=0)&(p[:,1]>0))
    a,b=p[crosses],q[crosses]
    hits=sorted(a[:,0]-a[:,1]*(b[:,0]-a[:,0])/(b[:,1]-a[:,1]))
    counted=[]
    for x in hits:
        if counted and abs(x-counted[-1][-1])<=tolerance:
            counted[-1].append(x)
        else:
            counted.append([x])
    ticks=[sum(group)/len(group) for group in counted if len(group)%2]
    return list(zip(ticks[::2],ticks[1::2],strict=True)) if len(ticks)%2==0 else None


def membership(segments,plane,tip,tolerance):
    if not len(segments):
        return "NO"
    u,v=np.asarray(plane.basis(),dtype=float)
    axes=np.array([u/np.linalg.norm(u),v/np.linalg.norm(v)])
    a,b=(segments@axes.T).transpose(1,0,2)
    p=np.asarray(tip,dtype=float)@axes.T
    edge=b-a
    sq=np.einsum("ij,ij->i",edge,edge)
    factor=np.einsum("ij,ij->i",p-a,edge)/np.maximum(sq,np.finfo(float).tiny)
    offsets=a+np.clip(factor,0,1)[:,None]*edge-p
    if np.any(np.einsum("ij,ij->i",offsets,offsets)<=tolerance*tolerance):
        return "OPEN"
    flips=((a[:,1]<=p[1])&(b[:,1]>p[1]))|((b[:,1]<=p[1])&(a[:,1]>p[1]))
    f,g=a[flips],b[flips]
    crossing=f[:,0]+(p[1]-f[:,1])*(g[:,0]-f[:,0])/(g[:,1]-f[:,1])
    return "YES" if np.count_nonzero(crossing>p[0])%2 else "NO"


def typical_area(scope,z):
    """Numerical polar integral from the meridian predicate's clearance root."""
    a,b,c,inner,outer=scope
    a,b,c,lo,hi=float(a),float(b),float(c),max(abs(z),middle(inner)),float(outer)
    t=abs(z)
    if lo>=hi:
        return 0.
    def integrand(r):
        wrist_loss=(2*a*t-r*r-a*a+b*b+c*c)/(2*b)
        if wrist_loss>=c:
            angle=pi
        else:
            gap=sqrt(max(0.,c*c-max(0.,wrist_loss)**2))
            h2=(r-t)*(r+t)
            angle=(pi*17/18)-atan2(gap,sqrt(max(0.,h2-gap*gap)))
        return 2*r*angle
    events=[sqrt(max(0.,2*a*t-a*a+b*b+c*c-2*b*loss)) for loss in (0,c)]
    return quad(integrand,lo,hi,points=[event for event in events if lo<event<hi],epsabs=2e-7)[0]


def grade_at(physical,narrow,typical,tip):
    if typical:
        return typical_verify.read_point(physical,tip)[1]
    x,y,z=tip
    if narrow and x>0:
        row=positive.x_interval(narrow,y,z)
        if row["status"]=="EMPTY":
            return "NO"
        if row["status"]=="INTERVAL":
            lo,hi=map(Q,row["lower"])
            left,right=map(Q,row["upper"])
            return "NO" if x<lo or x>right else "YES" if hi<=x<=left else "OPEN"
    return "OPEN"


def probes_for_plane(plane,scale):
    normal=plane.normal
    norm2=sum(v*v for v in normal)
    # Project two fixed physical seeds onto the exact plane before reading geometry.
    for p in ((scale*Q(2,5),Q(0),Q(0)),(scale*Q(3,10),scale*Q(3,100),scale*Q(2,100))):
        offset=plane.distance_numerator(p)/norm2
        yield tuple(x-offset*n for x,n in zip(p,normal,strict=True))


def line_reference(narrow,typical,z):
    if narrow:
        row=positive.x_interval(narrow,0,z)
        if row["status"]=="EMPTY":
            return []
        if row["status"]=="INTERVAL":
            return [(row["lower"],row["upper"])]
        return None
    if typical:
        a,b,c,lo,hi=typical
        outer=hi*hi-z*z
        if outer<0:
            return []
        inner=lo.square()-N(z*z)
        left=root(I(max(Q(0),inner.lo),max(Q(0),inner.hi)))
        right=root(N(outer))
        if left.hi>=right.lo:
            return None
        allowed_rear=min(outer,2*a*abs(z)-a*a+b*b+c*c-2*b*c-z*z)
        if allowed_rear<0:
            return [(left.json(),right.json())]
        rear=root(N(allowed_rear))
        if left.hi>=rear.lo:
            return None if left.lo<=rear.hi else [(left.json(),right.json())]
        if left.lo==left.hi==0:
            return [((-rear).json(),right.json())]
        return [((-rear).json(),(-left).json()),(left.json(),right.json())]
    return None


def endpoint_error(intervals,reference,tolerance):
    if reference is None or intervals is None:
        return None
    if len(intervals)!=len(reference):
        return {"incidence":False}
    maximum=0.
    ratio=0.
    spans=[(list(map(Q,lo)),list(map(Q,hi))) for lo,hi in reference]
    for i,((a,b),(left,right)) in enumerate(zip(intervals,spans,strict=True)):
        allowed=min([right[0]-left[1]]
                    +([left[0]-spans[i-1][1][1]] if i else [])
                    +([spans[i+1][0][0]-right[1]] if i+1<len(spans) else []))
        if allowed<=0:
            return None
        error=max(*(abs(a-float(v)) for v in left),*(abs(b-float(v)) for v in right))+tolerance
        maximum=max(maximum,error)
        ratio=max(ratio,error/float(allowed))
    return {"incidence":True,"measured_distance_model":maximum,"endpoint_error_over_width":ratio}


def component_volumes(mesh,narrow,typical):
    """Integrate each exterior/cavity shell using actual serialized coordinates."""
    if len(mesh.faces)==0:
        return []
    edge=mesh.faces[:,[0,1,1,2,2,0]].reshape(-1,2)
    graph=coo_matrix((np.ones(len(edge),dtype=np.int8),(edge[:,0],edge[:,1])),
                     shape=(len(mesh.xyz),len(mesh.xyz))).tocsr()
    _,labels=connected_components(graph,directed=False)
    triangles_=mesh.xyz[mesh.faces]
    # Signed divergence integral with compensated accumulation by shell.
    terms=np.einsum("ij,ij->i",triangles_[:,0],np.cross(triangles_[:,1],triangles_[:,2]))
    keys=labels[mesh.faces[:,0]]
    volumes=[]
    for key in np.unique(keys):
        used=keys==key
        section_x=triangles_[used,:,0]
        side="positive-X" if np.min(section_x)>0 else "negative-X" if np.max(section_x)<0 else "mixed"
        volumes.append({"sheet":side,"triangle_count":int(used.sum()),"volume_model3":fsum(terms[used])/6})
    refs={}
    if narrow:
        lo,hi,h0,_=positive.numerical_bounds(narrow)
        cap=sqrt(max(0.,hi*hi-h0*h0))
        inner=sqrt(max(0.,lo*lo-h0*h0))
        value,error=quad(lambda z:positive.numerical_area(narrow,z),0.,cap,points=[inner] if inner else [],
                         epsabs=2e-8)
        refs["positive-X"]=(2*value,2*error)
    if typical and len(volumes)==1:
        value,error=quad(lambda t:typical_area(typical,t),0.,float(typical[-1]),epsabs=2e-6)
        refs["mixed"]=(2*value,2*error)
    for row in volumes:
        sample=refs.get(row["sheet"])
        if sample is not None and sample[0]>0 and sum(x["sheet"]==row["sheet"] for x in volumes)==1:
            value,estimate=sample
            row.update(reference_model3=value,quadrature_error_estimate_model3=estimate,
                       relative_error=abs(row["volume_model3"]-value)/value,
                       reference_scope="independent numerical section integral")
        else:
            row["reference_scope"]="component-specific geometric reference unavailable"
    return volumes


def audit_layer(case,layer,physical,js_path,obj_path,mesh_key,*,excluded_planes=()):
    """Measure both decoded representations. Never promote a sampled surface."""
    if layer!="FL":
        raise ValueError("fresh-section helper expects a D04 or D05 full-pointing candidate")
    hashes={"JS":records.sha(js_path),"OBJ":records.sha(obj_path)}
    meshes={"JS":triangles.wire_mesh(js_path,mesh_key),"OBJ":triangles.obj_mesh(obj_path,layer)}
    if meshes["OBJ"] is None:
        raise ValueError("missing physical OBJ layer")
    key={"case":case,"layer":layer,"physical_id":physical_id(physical),"wire":hashes}
    length=sum(map(Q,physical["abc"]))
    tolerance=float(length)*FLOAT_TOLERANCE
    narrow,typical=signed_reference(physical),typical_reference(physical)
    sections=[]
    for stratum,plane in fresh_planes(physical,key,excluded_planes):
        section_id=request(case,physical,layer,plane,[[-length]*3,[length]*3],key,POLICY)
        xy=plane.normal==AXIAL
        reference=(positive.numerical_area(narrow,float(plane.offset)) if xy and narrow else
                   typical_area(typical,float(plane.offset)) if xy and typical else None)
        expected=line_reference(narrow,typical,plane.offset) if xy else None
        tips=[(tip,grade_at(physical,narrow,typical,tip)) for tip in probes_for_plane(plane,length)]
        editions={}
        for fmt,mesh in meshes.items():
            segments,loops,broken,points,coincident=section(mesh,plane)
            area=section_area(segments,plane.normal)
            measured=section_area(segments[(segments[:,:,0]>0).all(axis=1)],plane.normal) if narrow else area
            intervals=line_intervals(segments,tolerance) if xy and not broken else None
            if intervals is not None and narrow:
                intervals=[(a,b) for a,b in intervals if a>0]
            checks=[{"tip":list(map(str,tip)),"physical":grade,
                     "wire":"OPEN" if broken else membership(segments,plane,tip,tolerance)} for tip,grade in tips]
            editions[fmt]={"loops":loops,"open_incidence":broken,"isolated_points":points,"coincident_segments":coincident,
                           "segments":len(segments),"measured_area_model2":area,"sampled_line_intervals":intervals,
                           "line_error":endpoint_error(intervals,expected,tolerance),"membership":checks,
                           "reference_area_scope":"positive-X only" if narrow and xy else ("whole" if typical and xy else None),
                           "relative_area_error":abs(measured-reference)/max(reference,1e-8*float(length)**2)
                               if reference is not None else None}
        agree=editions["JS"]==editions["OBJ"]
        sections.append({"identity":section_id,"stratum":stratum,"area_reference_model2":reference,
                         "line_reference_enclosures":expected,"wire_observations_equal":agree,
                         "representations":editions})
    volumes={fmt:component_volumes(mesh,narrow,typical) for fmt,mesh in meshes.items()}
    for fmt,mesh in meshes.items():
        component_sum=fsum(v["volume_model3"] for v in volumes[fmt])
        direct=triangles.material_volume(mesh)
        defect=abs(component_sum-direct)
        volumes[fmt]={"shells":volumes[fmt],"full_wire_integral_model3":direct,"absolute_sum_error_model3":defect,
                      "within_shell_sum_tolerance":defect<=1e-10*float(length)**3}
    first=None
    for row in sections:
        for fmt,measure in row["representations"].items():
            error=measure["line_error"]
            reason=("different-serialized-observations" if not row["wire_observations_equal"] else
                    "open-section-incidence" if measure["open_incidence"] else
                    "area-error-outside-measured-budget" if measure["relative_area_error"] is not None and
                       measure["relative_area_error"]>.02 else
                    "line-incidence-differs" if error and not error["incidence"] else
                    "line-endpoint-outside-budget" if error and
                       (error.get("measured_distance_model",0.)>2.5e-4*float(length) or
                        error.get("endpoint_error_over_width",0.)>.1) else
                    "physical-membership-conflict" if any({x["physical"],x["wire"]}=={"YES","NO"}
                                                            for x in measure["membership"]) else
                    "no-independent-contour-reference")
            if first is None:
                first={"request":row["identity"]["request"],"plane":row["identity"]["plane"],
                       "representation":fmt,"reason":reason}
            if reason!="no-independent-contour-reference":
                first={"request":row["identity"]["request"],"plane":row["identity"]["plane"],
                       "representation":fmt,"reason":reason}
                break
        else:
            continue
        break
    axes={}
    for fmt in meshes:
        errors=sorted(row["representations"][fmt]["relative_area_error"] for row in sections
                      if row["representations"][fmt]["relative_area_error"] is not None)
        axes[fmt]={"measured_area_sections":len(errors),
                   "area_relative_error_p95":errors[(95*len(errors)+99)//100-1] if errors else None,
                   "area_relative_error_max":errors[-1] if errors else None,
                   "within_measured_area_policy":errors[-1]<=.02 and errors[(95*len(errors)+99)//100-1]<=.005
                                                  if errors else False}
    return {"scope":"finite section and component-volume diagnostics","qualification":"PARTIAL",
            "identity":key,"planes_per_format":len(sections),"section_observations":sections,
            "component_volumes":volumes,"measured_area_summary":axes,"first_unresolved":first}
