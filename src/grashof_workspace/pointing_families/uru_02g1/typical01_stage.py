"""C05 physical chart, complete affine-edge covers and re-opened patch export."""
from collections import Counter
from fractions import Fraction as Q
from gzip import decompress
from pathlib import Path
import csv

import numpy as np

from ..uru_02f5d.reconstruct.mesh_manifest import reopen_obj,write_obj
from ..uru_02f5e.contour_study import triangle_distances
from ..uru_02f5e.gallery_build import mesh_asset
from ..uru_02f5e.registry import load
from ..uru_02f5e.sections import slice_mesh
from ..uru_02f5e import typical_verify,typical_verify_grid
from ..uru_02g_atlas import gallery_stage,inventory,mesh_checks,partial
from . import records
from .typical01 import domain,events,surface,topology


KEY="01-typical90-FL"
WHOLE=(Q(33,20),Q(0),Q(0))
FIRST=(Q("-1.275"),Q("-.9"),Q("-.9"))
LAST=(Q("-1.275"),Q("-.825"),Q("-.9"))


def authority(context):
    base=context.parent/"stages/02G.3/atlas"
    case=next(item for item in load(base/"atlas.json")["cases"] if item["case"]=="01-typical90")
    phys=case["physical"]
    domain.admit(phys)
    mesh=case["layers"]["FL"]
    return case,gallery_stage.read_js_mesh(base/mesh["mesh"],mesh["key"])


def challenge():
    rng=np.random.default_rng(233812)
    r=rng.uniform(float(domain.RI.lo)+1e-5,float(domain.RO)-1e-5,10_000)
    seam=np.array([domain.split(v)[1] for v in r])
    z=np.concatenate((r*rng.uniform(-1,1,len(r)),seam-2e-6,seam+2e-6))
    r=np.tile(r,3)
    h=np.sqrt((r-z)*(r+z))
    phi=np.array([domain.half_angle(s,abs(t)) for s,t in zip(r,z,strict=True)])
    phi[len(phi)//3:]=np.deg2rad(175)
    parts=[]
    for side in (-1,1):
        angle=phi+side*2e-5
        parts.append(np.column_stack((h*np.cos(angle),side*h*np.sin(angle),z)))
    denominator=500_000_000
    return np.rint(np.concatenate(parts)*denominator).astype(np.int64),denominator


def compare(ticks,denominator,reference):
    guess=domain.predict(ticks,denominator)
    different=np.flatnonzero((reference!=ord("O"))&(guess!=reference))
    return {"points":len(guess),"predicted_yes":int((guess==ord("Y")).sum()),
            "reference_open":int((reference==ord("O")).sum()),"disagreement":len(different),
            "differing_ticks":ticks[different[:3]].tolist()}


def replay_chart(physical,context):
    prior=context.parent/"stages/02G.2/attempts/01-typical90-FL"
    report={}
    for n in partial.LEVELS:
        grid=partial.coordinates(physical,"typical","01-typical90",n)
        ticks=grid.coordinates()
        expected=np.frombuffer(decompress((prior/f"L{n}-grades.txt.gz").read_bytes()),dtype=np.uint8)
        actual=typical_verify_grid.read_grid(physical,ticks,grid.denominator)[1]
        if not np.array_equal(expected,actual):
            raise ValueError("independent old lattice mismatched")
        report[str(n)]=compare(ticks,grid.denominator,actual)
    ticks,den=challenge()
    reference=typical_verify_grid.read_grid(physical,ticks,den)[1]
    contacts=[]
    controls=load(context.kit/"contracts/planning_controls.json")
    for entry in controls["extra_contacts"]:
        tip=tuple(map(Q,entry["tip"]))
        forecast=domain.classify(physical,tip)
        original=typical_verify.read_point(physical,tip)[1]
        contacts.append({"feature":entry["feature"],"tip":entry["tip"],
                         "algebraic":forecast,"original":original})
    return {"lattice":report,"fresh":compare(ticks,den,reference),"contact":contacts,
            "radial_bounds":[domain.RI.json(),[str(domain.RO)]*2]}


def load_edges(context):
    with (context.kit/"contracts/edge_inputs.csv").open(newline="") as f:
        return [
            (row["edge"],*[tuple(Q(row[name+i]) for name in "xyz") for i in ("0","m","1")])
            for row in csv.DictReader(f) if row["case"]=="01-typical90" and row["layer"]=="FL"
        ]


def root_free(origin,finish,events_rows,physical):
    bounds={Q(0),Q(1)}
    withheld=[]
    for row in events_rows:
        lo,hi=map(Q,row["range"])
        if row["kind"]=="coincident":
            continue
        bounds.update((lo,hi))
        if lo<hi:
            withheld.append((lo,hi))
    values=[]
    for lo,hi in zip(sorted(bounds)[:-1],sorted(bounds)[1:],strict=True):
        if any(a<=lo<hi<=b for a,b in withheld):
            continue
        point=events.coordinate(origin,finish,(lo+hi)/2)
        new=domain.classify(physical,point)
        old=typical_verify.read_point(physical,point)[1]
        values.append({"parameter_interval":[str(lo),str(hi)],"physical_witness":list(map(str,point)),
                       "algebraic":new,"original":old})
    return values


def event_study(physical,context):
    result=[]
    for edge,a,m,b in load_edges(context):
        if events.coordinate(a,b,Q(1,2))!=m:
            raise ValueError("detached midpoint registration")
        brackets=events.chart_events(a,b)
        values=root_free(a,b,brackets,physical)
        result.append({"edge":edge,"points":[list(map(str,p)) for p in (a,m,b)],"events":brackets,
                       "grade":[typical_verify.read_point(physical,p)[1] for p in (a,m,b)],
                       "root_free":values})
    return result


def verify_edges_file(saved,physical,context):
    current=event_study(physical,context)
    if records.encoded(saved)!=records.encoded(current):
        raise ValueError("edge root completeness or independent grade evidence changed")
    return current


def mesh_picks(mesh,rows):
    triangles=mesh.vertices[mesh.faces].astype(float)
    defects=[]
    checked={}
    for row in rows:
        tips=[np.array([float(Q(x)) for x in p]) for p in row["points"]]
        signed=[mesh_checks.winding(tip,triangles) for tip in tips]
        grades=["YES" if abs(w-1)<1e-6 else "NO" if abs(w)<1e-6 else "OPEN" for w in signed]
        checked[row["edge"]]={"classified":grades,"winding":signed}
        if grades!=row["grade"]:
            defects.append(row["edge"])
    return checked,defects


def cut_crossings(mesh):
    section=slice_mesh(mesh,2,-.9)
    x=-1.275
    roots=[]
    for (xa,ya,_),(xb,yb,_) in section["segments"]:
        if xa!=xb and min(xa,xb)<=x<=max(xa,xb):
            y=ya+(yb-ya)*(x-xa)/(xb-xa)
            if -.9<=y<=-.825:
                roots.append(float(y))
    return sorted(set(roots)),section


def make_meshes(directory,rows,old,*,reopen=False):
    report=[]
    result=[]
    output=directory/"assets"
    if not reopen:
        output.mkdir(exist_ok=True)
    for i,level in enumerate(surface.LEVELS,1):
        model,patches=surface.boundary(level)
        file=output/f"{KEY}-L{i}.obj"
        if not reopen:
            write_obj(file,{"FL":model})
        reopen_obj(file,{"FL":model})
        model=mesh_checks.read_obj(file,"FL")
        result.append(model)
        quality=mesh_checks.inspect(model,{"interior":tuple(map(float,WHOLE))})
        lengths=np.linalg.norm(model.vertices[model.faces[:,1:]]-model.vertices[model.faces[:,:1]],axis=2)
        report.append({"mesh":file.name,"resolution":list(level),"quality":quality,
                       "patch_diameter_sampled":float(lengths.max()),"patches":dict(Counter(patches))})
    transitions=[]
    for a,b,oldrow in zip(result[:-1],result[1:],report[:-1],strict=True):
        distances=[triangle_distances(a,b),triangle_distances(b,a)]
        transitions.append({"directions":distances,"preceding_patch_diameter":oldrow["patch_diameter_sampled"],
                            "passed":all(row["max"]<=oldrow["patch_diameter_sampled"] for row in distances)})
    mesh=result[-1]
    picks,missed=mesh_picks(mesh,rows)
    old_crossings,_=cut_crossings(old)
    new_crossings,section=cut_crossings(mesh)
    measured=surface.quadrature()
    quality_ok=all(row["quality"]["witness_bijection"] and not row["quality"]["nonmanifold_vertex_links"]
                   and not row["quality"]["contacts"]["possible_unintended_intersections"]
                   and len(row["quality"]["topology"]["components"])==1
                   and all(not s["boundary_edges"] and not s["degenerate_faces"] and not s["inconsistent_edges"]
                           and s["winding"]=="outward"
                           for s in row["quality"]["topology"]["components"]) for row in report)
    final_size=report[-1]["quality"]["topology"]["signed_volume_estimate"]
    volume_ok=final_size is not None and abs(final_size-measured["value"])<=.045*measured["value"]
    qualified=quality_ok and volume_ok and not missed and len(new_crossings)==2 and all(t["passed"] for t in transitions)
    js=output/(KEY+".js")
    if not reopen:
        mesh_asset(js,KEY,mesh)
    if any(not np.array_equal(a,b) for a,b in zip(inventory.read_mesh_script(js,KEY),
                 (mesh.vertices.astype("<f4"),mesh.faces.astype("<u4"),mesh.points.astype("<f4")),strict=True)):
        raise ValueError("display asset detached from reconstructed patch coordinates")
    receipt={"levels":report,"transitions":transitions,"quadrature":measured,"picks":picks,
             "classification_misses":missed,"sections":{"old":old_crossings,"reopened":new_crossings,"slice":section},
             "mesh_qualifiers":{"quality":quality_ok,"volume":volume_ok,"interior_controls":not missed},
             "qualified":qualified}
    row={"case":"01-typical90","layer":"FL","physical_id":domain.ID,"qualification":"qualified-sampled" if qualified else "partial",
         "mesh":f"assets/{KEY}.js","key":KEY,"evidence":"mesh.json",
         "first_hold":None if qualified else "mesh qualification"}
    if qualified:
        row.update(obj=f"assets/{KEY}-L3.obj",numerical_volume=final_size,
                   material_components=1)
    return receipt,[row]


def figure(path,graded,old):
    from matplotlib import use
    use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    edge=next(row for row in graded["edges"] if row["points"][0]==list(map(str,FIRST)))
    envelope=[row for row in edge["root_free"] if row["algebraic"]=="YES"][0]["parameter_interval"]
    interval=[float(events.coordinate(FIRST,LAST,Q(t))[1]) for t in envelope]
    data=graded["mesh"]["sections"]
    before=slice_mesh(old,2,-.9)
    fig,ax=plt.subplots(1,2,figsize=(10,4),layout="constrained")
    for item,title,lim in zip(ax,("XY section at Z = −0.9","Two crossings on the registered edge"),
                             (((-1.8,1.8),(-1.8,1.8)),((-1.39,-1.15),(-.965,-.755))),strict=True):
        item.add_collection(LineCollection(np.array(before["segments"])[:,:,:2],colors="#b34e24",linewidths=1.1,
                                           label="Old binary mesh"))
        item.add_collection(LineCollection(np.array(data["slice"]["segments"])[:,:,:2],colors="#066e67",
                                           linewidths=1.05,label="Reopened analytical patch mesh"))
        item.plot([-1.275]*2,interval,color="#2356a7",linewidth=3,label="Independently bounded legal interval")
        item.scatter([-1.275]*3,[-.9,-.8625,-.825],c=["#282c35","#066e67","#282c35"],s=24,zorder=3)
        item.set_title(title);item.set_xlim(*lim[0]);item.set_ylim(*lim[1]);item.set_aspect("equal")
        item.set_xlabel("X (model units)");item.set_ylabel("Y (model units)")
    ax[0].legend(loc="lower center",fontsize=7)
    fig.savefig(path,dpi=180)
    plt.close(fig)


def chart_ready(chart):
    return (all(not row["disagreement"] and not row["reference_open"] for row in chart["lattice"].values())
            and not chart["fresh"]["disagreement"]
            and all(row["algebraic"]==row["original"] for row in chart["contact"]))


def enforce_scope(chart,audit,assets):
    if chart_ready(chart):
        return
    audit["qualified"]=False
    for row in assets:
        row.update(qualification="partial",first_hold="unresolved angular chart comparison")
        for field in ("obj","numerical_volume","material_components"):
            row.pop(field,None)

def produce(directory,context,upstream):
    case,old=authority(context)
    windows=event_study(case["physical"],context)
    chart=replay_chart(case["physical"],context)
    audit,assets=make_meshes(directory,windows,old)
    enforce_scope(chart,audit,assets)
    for name,value in (("chart.json",chart),("edges.json",windows),("mesh.json",audit),("gallery-assets.json",assets)):
        records.write(directory/name,value)
    records.write(directory/"topology.json",topology.verify(case["physical"]))
    figure(directory/"section-overlay.png",{"edges":windows,"mesh":audit},old)


def read(directory,context,upstream):
    case,old=authority(context)
    physical=case["physical"]
    # Independently re-read each exact Cartesian grade and the complete
    # candidate event roster rather than trusting any report summary.
    windows=verify_edges_file(records.read(directory/"edges.json"),physical,context)
    chart=replay_chart(physical,context)
    audit,assets=make_meshes(directory,windows,old,reopen=True)
    enforce_scope(chart,audit,assets)
    for name,value in (("chart.json",chart),("edges.json",windows),("mesh.json",audit),("gallery-assets.json",assets)):
        if records.encoded(records.read(directory/name))!=records.encoded(value):
            raise ValueError(f"C05 published {name} fails independent replay")
    identity=case["physical_id"]
    if records.read(directory/"topology.json")!=topology.verify(physical):
        raise ValueError("continuous topology proof binding changed")
    matched=chart_ready(chart)
    strict=all(row["grade"]==["NO","YES","NO"] and any(x["original"]=="YES" for x in row["root_free"])
               and all(x["algebraic"]==x["original"] for x in row["root_free"]) for row in windows)
    unresolved=sum(ev["kind"]=="touch-unresolved" for row in windows for ev in row["events"])
    return records.result("C05",[
        records.claim("01 Typical90 FL chart","ACCEPT" if matched else "PARTIAL",
                      "closed angular chart and independent point replay",physical=identity,proof=("chart.json",)),
        records.claim("01 Typical90 FL edge control","ACCEPT" if strict and not unresolved else "PARTIAL",
                      "ordered algebraic partitions and independently graded witnesses",physical=identity,
                      proof=("edges.json","section-overlay.png")),
        records.claim("01 Typical90 FL continuous topology","ACCEPT" if matched else "PARTIAL",
                      "annulus between radial disks, with the outer seam collapsed only at poles",
                      physical=identity,proof=("topology.json",)),
        records.claim("01 Typical90 FL reconstructed sampled mesh","ACCEPT" if audit["qualified"] and matched else "PARTIAL",
                      "reopened patch seams, poles, section and numerical refinement",physical=identity,
                      proof=("mesh.json","gallery-assets.json"))],
       {"lattice":sum(v["points"] for v in chart["lattice"].values()),"fresh":chart["fresh"]["points"],
        "edges":len(windows),"unresolved_events":unresolved,"qualified":audit["qualified"]})
