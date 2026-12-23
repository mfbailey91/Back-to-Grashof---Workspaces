"""Exercise exact section events and dimensional contacts before tessellation."""
from fractions import Fraction as Q

import numpy as np

from ..uru_02f5d.reconstruct.topology import Mesh
from ..uru_02f5e.registry import physical_id
from . import records
from .sections.events import P, edge_cover, radial_polynomial, sphere_cut
from .sections.positive import admit, x_interval
from .sections.triangles import line_intervals_xy, triangle_cut, wire_cut
from .sections.wire import Plane, request, vector

POLICY = {"id":"uru.02g2.events.v1","width":"1/10000000000","edge_bisection_depth":48,
          "edge_boxes":4096,"coincident":"oriented cancellation","units":"model"}
ADVERSE = {"10-narrow":("29/100","7/500","7/5"),
           "06-narrow":("1829/2000","29/5000","28/25"),
           "02-narrow":("9057/10000","19/5000","17/20")}


def physical(context):
    atlas=records.read(context.parent/"stages/C08/atlas/atlas.json")
    rows={row["case"]:row for row in atlas["cases"]}
    if len(rows)!=40 or any(row["physical_id"]!=physical_id(row["physical"]) for row in rows.values()):
        raise ValueError("changed parent physical roster")
    return rows


def event_controls():
    # Thin intervals are wholly before the midpoint of the test edge.
    start,finish = (0,0,0),(1,0,0)
    inner=P(Q(1,40000))
    outer=P(Q(1,10000))
    left,right=(Q(1,5),0,0),(Q(4,5),0,0)
    def grades(p):
        x=p[0]
        return "YES" if inner.lo<=(x-left[0])**2<=outer.hi or (x-right[0])**2<=inner.lo else "NO"
    def witnesses(rows):
        return [row["grade"] for row in rows["open_cells"]]
    cases=[]
    for p,q in ((start,finish),(finish,start)):
        polynomials=[(name,radial_polynomial(p,q,r,o),Q(0),Q(1)) for name,r,o in
                     (("outer",outer,left),("inner",inner,left),("other",inner,right))]
        cases.append(edge_cover(p,q,polynomials,grades))
    common=["NO","YES","NO","YES","NO","YES","NO"]
    if witnesses(cases[0])!=common or witnesses(cases[1])!=list(reversed(common)):
        raise ValueError("shell intervals or gap absent under reversal")
    tangency=edge_cover((0,1,0),(2,1,0),[
        ("sphere",radial_polynomial((0,1,0),(2,1,0),P(1),(1,0,0)),Q(0),Q(1)),
        ("plane",(P(0),),Q(0),Q(1))],
        lambda p:"YES" if p[0]==1 else "NO")
    if not any(e.get("multiplicity")==2 for e in tangency["events"]):
        raise ValueError("tangent point lost")
    return {"reversed_thin_shell_and_separated_ball":cases,"tangent_and_coincident":tangency}


def dimensional_controls(profile):
    lengths=vector(profile["abc"])
    a,b,c=lengths
    lower,upper=abs(a-b),a+b
    radius=upper-c
    # Closed directional wrist-radius range is [|r-c|,r+c].
    if c!=lower or radius!=c+lower or radius<=0:
        raise ValueError("09 Wide has a different zero-volume Ideal FL strata derivation")
    cloud=[]
    for axis in range(3):
        normal=tuple(int(axis==j) for j in range(3))
        for side in (-1,1):
            plane=Plane.create(normal,side*radius)
            cut=sphere_cut(plane,radius*radius)
            if cut["dimension"]!=0 or plane.distance_numerator(vector(cut["center"]))!=0:
                raise ValueError("09 Wide tangency lost")
            cloud.append(cut)
    equator=Plane.create(("0/2",0,-2),"0/7")
    if equator!=Plane.create((0,0,1),0):
        raise ValueError("equivalent plane was not canonicalized")
    return {"radial_domain":[["0","0"],[str(radius),str(radius)]],"six_axial_contacts":cloud,
            "equator":{"circle":sphere_cut(equator,radius*radius),"point":["0","0","0"]}}


def triangle_controls():
    xyz=np.asarray([(0,0,0),(1,0,0),(1,1,0),(0,1,0),(1,0,1),
                    (0,0,1),(0,1,1),(1,1,1)],float)
    found={}
    # Coplanar faces must cancel the shared diagonal, even under negative
    # scaling of the rational plane equation.
    cap=Mesh(xyz[:4],np.asarray([(0,1,2),(0,2,3)]),np.asarray([(2,2,0)],float))
    plane=Plane.create((0,0,-2),0)
    result=triangle_cut(cap,plane)
    if len(result["segments"])!=4 or len(result["points"])!=1 or result["area_model2"]!=1:
        raise ValueError("coplanar triangle cancellation failed")
    if line_intervals_xy(result,Q(1,2))["intervals"]!=[["0","1"]]:
        raise ValueError("exact triangle-section intervals disagree")
    found["coplanar_and_isolated"]=wire_cut(result)
    tetra=Mesh(xyz[[0,1,3,5]],np.asarray([(0,2,1),(0,1,3),(0,3,2),(1,2,3)]),np.empty((0,3)))
    cut=triangle_cut(tetra,Plane.create((2,2,2),1))
    if len(cut["loops"])!=1 or not abs(cut["area_model2"]-(3**.5/8))<1e-14:
        raise ValueError("oblique triangle-section area failed")
    found["oblique"]=wire_cut(cut)
    return found


def science(context):
    rows=physical(context)
    cases={}
    for case, tip in ADVERSE.items():
        x,y,z=vector(tip)
        row=rows[case]
        bound=admit(row["physical"])
        section=x_interval(bound,y,z)
        if section["status"]!="INTERVAL" or not Q(section["lower"][1])<x<Q(section["upper"][0]):
            raise ValueError("the reviewed interior tip failed the exact pre-triangulation section")
        plane=Plane.create((0,0,1),z)
        length=sum(bound.lengths)
        rq=request(case,row["physical"],"FL",plane,((0,-length,-length),(length,length,length)),
                   "calibrated-positive-wedge-and-shell",POLICY["id"])
        if x_interval(bound,-y,-z)!=section:
            raise ValueError("reflected section changed under independent sign switches")
        cases[case]={"request":rq,"tip":list(map(str,(x,y,z))),"x_interval":section}
    return event_controls(), {"ideal09":dimensional_controls(rows["09-wide"]["physical"]),
                              "positive_narrow_pretriangulation":cases}, triangle_controls()


def produce(directory, context, upstream):
    events,sections,triangles=science(context)
    records.write(directory/"section_policy.json",POLICY)
    records.write(directory/"section_controls.json",sections)
    records.write(directory/"triangle_controls.json",triangles)
    (directory/"events.jsonl").write_bytes(b"".join(records.encoded({"name":name,"evidence":value})
                                                for name,value in events.items()))


def read_stage(directory,context,upstream):
    events,sections,triangles=science(context)
    for name,value in (("section_policy.json",POLICY),("section_controls.json",sections),
                       ("triangle_controls.json",triangles)):
        if records.encoded(records.read(directory/name))!=records.encoded(value):
            raise ValueError("section control detached from its exact task")
    expected=b"".join(records.encoded({"name":name,"evidence":value}) for name,value in events.items())
    if (directory/"events.jsonl").read_bytes()!=expected:
        raise ValueError("ordered root/contact events differ")
    return records.result("D03",[
        records.claim("section-events-and-triangles","ACCEPT","exact-line-contacts-and-oblique-readback",
                      proof=("events.jsonl","triangle_controls.json","section_policy.json")),
        records.claim("registered-positive-physical-intervals","ACCEPT","three-adverse-tips-before-tessellation",
                      proof=("section_controls.json",)),
        records.claim("general-section-family","PARTIAL","profile-specific-edge-and-patch-completeness-required",
                      proof=("section_controls.json",)),
    ],{"positive_intervals":len(sections["positive_narrow_pretriangulation"]),"ideal_axial_contacts":6})
