"""Validate all ten Typical90 FL chart admissions and export numerical patches."""
from collections import Counter
from fractions import Fraction as Q
from io import StringIO
import csv
import json

import numpy as np

from ..uru_02f5d.reconstruct.topology import Mesh, audit
from ..uru_02f5e import typical_verify, typical_verify_grid
from ..uru_02g_atlas import gallery_stage, mesh_checks, partial
from . import records
from .section_stage import physical
from .sections import assets, typical
from .sections.triangles import triangle_cut, wire_cut
from .sections.wire import Plane, vector

DENSE_LEVELS=((24,20,32),(48,40,64),(96,80,128))


def validate_points(chart,profile,appearance):
    seed=201903
    rng=np.random.default_rng(seed)
    scale=float(sum(chart.lengths))
    mixed=np.rint(rng.uniform(-scale,scale,(70_000,3))*100_000_000).astype(np.int64)
    def compare(ticks,denom):
        independent=typical_verify_grid.read_grid(profile,ticks,denom)[1]
        forecast=typical.float_prediction(chart,ticks,denom)
        differences=np.flatnonzero((independent!=ord("O"))&(forecast!=independent))
        return {"requests":len(ticks),"reader_open":int((independent==ord("O")).sum()),
                "disagreements":int(len(differences)),"first_differing_ticks":ticks[differences[:1]].tolist(),
                "denominator":denom}
    a,b,c=map(float,chart.lengths)
    left=(float(chart.lower.lo)+float(chart.lower.hi))/2
    right=float(chart.outer)
    rng=np.random.default_rng(seed)
    count=4096
    r=rng.uniform(left+1e-5,right-1e-5,count)
    t0=(r*r+a*a-b*b-c*c)/(2*a)
    t1=t0+b*c/a
    t=np.concatenate((rng.random(count)*t0,t0+(t1-t0)*rng.random(count),t1-2e-6,t1+2e-6))
    t0=np.tile(t0,4)
    radius=np.tile(r,4)
    h=np.sqrt((radius-t)*(radius+t))
    u=a/b*(t-t0)
    phi=typical.ANGLE-np.arcsin(np.sqrt(np.maximum(0,c*c-np.maximum(u,0)**2))/h)
    phi[2*count:]=np.deg2rad(175)
    samples=[]
    for sign in (-1,1):
        angles=phi+sign*2e-5
        sy=np.where(rng.random(4*count)<.5,-1,1)
        sz=np.where(rng.random(4*count)<.5,-1,1)
        samples.append(np.column_stack((h*np.cos(angles),sy*h*np.sin(angles),sz*t)))
    denom=300_000_000
    focused=np.rint(np.concatenate(samples)*denom).astype(np.int64)
    return {"profile":appearance,"seed":seed,"mixed":compare(mixed,100_000_000),"focused":compare(focused,denom)}


def old_centers(context,row,chart):
    from gzip import decompress
    source=context.older/"stages/02G.2/attempts/01-typical90-FL"
    results={}
    for level in partial.LEVELS:
        grid=partial.coordinates(row["physical"],"typical","01-typical90",level)
        ticks=grid.coordinates()
        prior=np.frombuffer(decompress((source/f"L{level}-grades.txt.gz").read_bytes()),dtype=np.uint8)
        baseline=typical_verify_grid.read_grid(row["physical"],ticks,grid.denominator)[1]
        if not np.array_equal(prior,baseline):
            raise ValueError("original Arm 01 center grades no longer match the independent reader")
        prediction=typical.float_prediction(chart,ticks,grid.denominator)
        results[str(level)]={"checked":len(prior),"mismatch":int(((prior!=ord("O"))&(prior!=prediction)).sum())}
    from ..uru_02g1.typical01_stage import challenge
    locations,denom=challenge()
    baseline=typical_verify_grid.read_grid(row["physical"],locations,denom)[1]
    grades=typical.float_prediction(chart,locations,denom)
    return {"levels":results,"prior_boundary":{"checked":len(baseline),
                                               "mismatch":int(((baseline!=ord("O"))&(baseline!=grades)).sum())}}


def edges(context):
    with (context.kit/"edge/edges.jsonl").open() as stream:
        for line in stream:
            edge=json.loads(line)
            if edge["layer"]=="FL" and edge["case"].endswith("typical90"):
                yield edge


def event_rows(context,roster,charts):
    for edge in edges(context):
        case=edge["case"]
        physical=roster[case]["physical"]
        chart=charts[case]
        if edge["physical_id"]!=chart.physical_id:
            raise ValueError("Typical90 event check mismatches physical identity")
        source=edge["probes"]
        origin,finish=vector(source[0]["tip"]),vector(source[-1]["tip"])
        controls=[]
        for sample in source:
            observed=typical.classify(chart,sample["tip"])
            independent=typical_verify.read_point(physical,sample["tip"])[1]
            if independent!=sample["grade"] or observed!=independent:
                raise ValueError("exact calibrated Typical90 point failed at a registered edge")
            controls.append({"t":sample["t"],"tip":sample["tip"],"reader":independent,"chart":observed})
        measured=typical.edge(chart,origin,finish,physical)
        yield {"case":case,"edge_id":edge["edge_id"],"physical_id":chart.physical_id,
               "controls":controls,"affine_partition":measured}


def levels(directory, case, chart, production):
    descriptors=[]
    resolutions=typical.LEVELS if case=="01-typical90" else DENSE_LEVELS
    js,obj=None,None
    for number,resolution in enumerate(resolutions,1):
        mesh,labels=typical.boundary(chart,resolution)
        if production:
            descriptor=assets.candidate(directory,case,"FL",number,mesh)
        else:
            key=f"{case}-FL-L{number}"
            descriptor={"level":number,"key":key,"mesh":f"assets/{key}.js",
                        "obj":f"assets/{key}.obj","triangles":len(mesh.faces)}
        js,obj=assets.readback(directory,descriptor,"FL")
        if not np.array_equal(js.vertices,mesh.vertices.astype(np.float32)):
            raise ValueError("Typical90 decoded vertices differ from their patch reconstruction")
        stable=Mesh(js.vertices.astype(float),js.faces,js.points)
        proof=audit(stable)
        link_failures=mesh_checks.vertex_links(stable)
        descriptors.append({**descriptor,"resolutions":list(resolution),"decoded_shells":proof["components"],
                            "nonmanifold_vertex_links":len(link_failures),"first_link_failure":link_failures[:1],
                            "patch_triangles":dict(Counter(labels)),"signed_volume_model3":assets.signed_volume(stable)})
    return descriptors,js,obj


def inspect_case(context, row, js, obj):
    case = row["case"]
    # Select inspection after construction, from registered adverse controls.
    edge = next((e for e in edges(context) if e["case"]==case and
                 Q(e["probes"][0]["tip"][2])==Q(e["probes"][-1]["tip"][2])), None)
    if edge is None:
        return None
    selected=next(p for p in edge["probes"] if p["t"]==edge["adverse_t"])
    tip=vector(selected["tip"])
    z=tip[2]
    plane=Plane.create((0,0,1),z)
    cut_js=wire_cut(triangle_cut(js,plane))
    cut_obj=wire_cut(triangle_cut(obj,plane))
    if cut_js!=cut_obj:
        raise ValueError("Typical90 inspection differences between JS and OBJ cuts")
    data=row["layers"]["FL"]
    root=context.parent/"stages/C08/atlas"
    old=gallery_stage.read_js_mesh(root/data["mesh"],data["key"]) if data.get("mesh") else None
    return {"plane":{"axis":"z","offset":str(z)},"tip":list(map(str,tip)),"physical_id":row["physical_id"],
            "edge_id":edge["edge_id"],"full":selected["grade"],"new":cut_js,
            "historical":None if old is None else wire_cut(triangle_cut(old,plane))}


def scope_csv(rows):
    result=StringIO(newline="")
    names=("case","physical_id","chart","surface","volume_estimate","first_hold")
    writer=csv.DictWriter(result,names)
    writer.writeheader()
    writer.writerows({name:row[name] for name in names} for row in rows)
    return result.getvalue().encode()


def plots(path,details):
    from matplotlib import use
    use("Agg")
    from matplotlib import pyplot as plt
    fig,axs=plt.subplots(1,2,figsize=(10,4.7),layout="constrained")
    for case,ax in zip(("02-typical90","06-typical90"),axs,strict=True):
        record=details[case]
        for name,color,linestyle,title in (("historical","#a65b49","--","02G.1"),
                                            ("new","#146964","-","candidate JS and OBJ")):
            for i,loop in enumerate(record[name]["loops"] if record[name] else []):
                coordinate=np.array([vector(p) for p in loop],float)
                ax.plot(coordinate[:,0],coordinate[:,1],linestyle,color=color,label=title if i==0 else None)
        x,y,z=map(float,vector(record["tip"]))
        ax.plot([x],[y],"o",color="#172d38",label=f"Verified tip ({record['full']})")
        radius=min(.20,.10*abs(x))
        ax.set(title=f"Arm {case[:2]} Typical90 FL · z = {z:g}", xlabel="Shoulder X",
               ylabel="Shoulder Y",aspect="equal",xlim=(x-radius,x+radius),ylim=(y-radius,y+radius))
        ax.legend(loc="best")
    fig.savefig(path,dpi=140)
    plt.close(fig)


def calculate(directory,context,production):
    atlas=physical(context)
    roster={case:row for case,row in atlas.items() if case.endswith("-typical90")}
    charts={case:typical.bind(row["physical"]) for case,row in roster.items()}
    comparisons={}
    report={}
    scope_rows=[]
    descriptors=[]
    inspections={}
    for case,row in roster.items():
        chart=charts[case]
        state=chart.shell
        count={"case":case,"physical_id":row["physical_id"],"chart":state,"first_hold":"", "surface":state,
               "volume_estimate":None,"guard":chart.guards}
        if state!="NONEMPTY":
            for p in ((0,0,0),(chart.outer,0,0),(0,0,chart.outer)):
                if state=="EMPTY" and typical_verify.read_point(row["physical"],p)[1]!="NO":
                    raise ValueError("independent reader differs on the empty radial shell")
        else:
            audit_rows,js,obj=levels(directory,case,chart,production)
            numeric=typical.volume(chart)
            last=audit_rows[-1]
            history=inspect_case(context,row,js,obj)
            if history:
                inspections[case]=history
            report[case]={"physical_id":row["physical_id"],"numeric_integral":numeric,"mesh_levels":audit_rows,
                          "status":"partial","construction":"inner/outer charts, signed lateral patches, rear seam and single poles",
                          "continuous_topology":"pending patch containment and contact qualification"}
            descriptors.append({"case":case,"layer":"FL","physical_id":row["physical_id"],"mesh":last["mesh"],
                                "obj":last["obj"],"key":last["key"],"levels":audit_rows,
                                "evidence":"typical_meshes.json","inspection":"typical_section_details.json",
                                "qualification":"partial","first_hold":"whole-layer boundary qualification and D08 edge readback"})
            comparisons[case]=validate_points(chart,row["physical"],case)
            count.update(volume_estimate=numeric["estimate"],surface="partial",
                         first_hold="whole-layer boundary qualification and D08 edge readback")
        scope_rows.append(count)
    controls=old_centers(context,roster["01-typical90"],charts["01-typical90"])
    reviewed=list(event_rows(context,roster,charts))
    return {"scope":scope_rows,"report":report,"comparisons":comparisons,"inspections":inspections,
            "geometry":descriptors,"checked_events":reviewed,"control01":controls}


def produce(directory,context,upstream):
    study=calculate(directory,context,True)
    for name,data in (("seam_audit.json",{"comparisons":study["comparisons"],"contact_control01":study["control01"],
                                         "scopes":study["scope"]}),
                      ("typical_meshes.json",study["report"]),("geometry_assets.json",study["geometry"]),
                      ("typical_section_details.json",study["inspections"])):
        records.write(directory/name,data)
    (directory/"chart_scope.csv").write_bytes(scope_csv(study["scope"]))
    (directory/"event_brackets.jsonl").write_bytes(b"".join(records.encoded(value) for value in study["checked_events"]))
    plots(directory/"typical_comparison.png",study["inspections"])


def read_stage(directory,context,upstream):
    study=calculate(directory,context,False)
    for name,value in (("seam_audit.json",{"comparisons":study["comparisons"],"contact_control01":study["control01"],
                                          "scopes":study["scope"]}),
                       ("typical_meshes.json",study["report"]),("geometry_assets.json",study["geometry"]),
                       ("typical_section_details.json",study["inspections"])):
        if records.encoded(records.read(directory/name))!=records.encoded(value):
            raise ValueError(f"independent Typical90 readback mismatch in {name}")
    if ((directory/"chart_scope.csv").read_bytes()!=scope_csv(study["scope"]) or
        (directory/"event_brackets.jsonl").read_bytes()!=b"".join(records.encoded(row) for row in study["checked_events"])):
        raise ValueError("Typical90 measured evidence changed identity or ordering")
    if not (directory/"typical_comparison.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Typical90 section comparison image missing")
    claims=[]
    for row in study["scope"]:
        checks=study["comparisons"].get(row["case"])
        admitted=(row["chart"]=="EMPTY" or bool(checks) and
                  all(checks[name]["disagreements"]==0 for name in ("mixed","focused")))
        claims.append(records.claim("Typical90-FL-chart","ACCEPT" if admitted else "PARTIAL",
                                    "checked-ordered-geometry-shell-and-closed-polar-branches",
                                    physical=row["physical_id"],proof=("chart_scope.csv","seam_audit.json"),
                                    detail={"case":row["case"],"shell":row["chart"]}))
        if row["surface"]=="partial":
            claims.append(records.claim("Typical90-FL-geometry","PARTIAL",row["first_hold"],physical=row["physical_id"],
                                        proof=("typical_meshes.json","geometry_assets.json")))
    controls=study["control01"]
    return records.result("D05",claims,{"mixed":sum(r["mixed"]["requests"] for r in study["comparisons"].values()),
                          "focused":sum(r["focused"]["requests"] for r in study["comparisons"].values()),
                          "legacy_centers":sum(row["checked"] for row in controls["levels"].values()),
                          "legacy_boundary":controls["prior_boundary"]["checked"],
                          "reviewed_edges":len(study["checked_events"]),
                          "empty_profiles":sum(row["chart"]=="EMPTY" for row in study["scope"])})
