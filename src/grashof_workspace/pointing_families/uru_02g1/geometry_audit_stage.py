"""C06 distinctions among physical grades, exports and unqualified surfaces."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from itertools import product
from pathlib import Path
from gzip import decompress
import csv

import numpy as np

from ..uru_02f5d.reconstruct.topology import Mesh,component_faces
from ..uru_02f5e import typical_verify,typical_verify_grid
from ..uru_02f5e.registry import load
from ..uru_02g_atlas import gallery_stage,mesh_checks,partial
from . import records,section02


RELATIONS=(("FL","RL"),("FL","F0"),("F0","R0"),("RL","R0"))
MODEL_TOLERANCE=1e-6


def atlas(context):
    root=context.parent/"stages/02G.3/atlas"
    data=load(root/"atlas.json")
    return root,{case["case"]:case for case in data["cases"]}


def wide_arithmetic(mesh):
    # Float32 coordinates remain unchanged in Float64. Inset arithmetic must
    # retain differences smaller than a rendering ulp at conforming contacts.
    return Mesh(mesh.vertices.astype(np.float64),mesh.faces,mesh.points.astype(np.float64))


def reopened(root,row,layer):
    metadata=row["layers"][layer]
    return wide_arithmetic(gallery_stage.read_js_mesh(root/metadata["mesh"],metadata["key"]))


def reach_02_edges(context,root,row):
    physical=row["physical"]
    directory=context.parent/"stages/02G.2/attempts/02-typical90-RL"
    grid=partial.coordinates(physical,"typical","02-typical90",80)
    shape=tuple(map(len,grid.ticks))
    ticks=grid.coordinates().reshape(*shape,3)
    source=np.frombuffer(decompress((directory/"L80-grades.txt.gz").read_bytes()),np.uint8)
    initial=typical_verify_grid.read_grid(physical,ticks.reshape(-1,3),grid.denominator)[0]
    if not np.array_equal(source,initial):
        raise ValueError("detached historical reach grades")
    grades=initial.reshape(shape)
    triangles=reopened(root,row,"RL")
    triangles=triangles.vertices[triangles.faces].astype(float)
    denominator=2*grid.denominator
    results=[]
    tested=0
    open_=0
    for direction in product((0,1),repeat=3):
        if not any(direction):
            continue
        a=tuple(slice(0,-1 if i else None) for i in direction)
        b=tuple(slice(i,None) for i in direction)
        same=grades[a]==grades[b]
        start,finish=ticks[a][same],ticks[b][same]
        middle=start+finish
        ref=grades[a][same]
        independent=np.concatenate([typical_verify_grid.read_grid(physical,middle[i:i+64000],denominator)[0]
                                    for i in range(0,len(middle),64000)])
        tested+=len(independent)
        open_+=int((independent==ord("O")).sum())
        for j in np.flatnonzero((independent!=ref)&(independent!=ord("O"))):
            coords=[tuple(Q(int(v),denominator) for v in p) for p in (2*start[j],middle[j],2*finish[j])]
            grades_here=[typical_verify.read_point(physical,p)[0] for p in coords]
            if [grade[0] for grade in grades_here]!=[chr(ref[j]),chr(independent[j]),chr(ref[j])]:
                raise ValueError("targeted reach grade disagrees with the original exact reader")
            result=witness_brackets(physical,coords,grades_here)
            tip=np.array(list(map(float,coords[1])))
            winding=mesh_checks.winding(tip,triangles)
            results.append({"direction":list(direction),"tips":[list(map(str,p)) for p in coords],
                            "grades":grades_here,"winding":winding,"brackets":result})
    return {"tested":tested,"point_open":open_,"examples":results,"reversals":len(results),
            "mesh_inside_no":sum(x["grades"][1]=="NO" and abs(x["winding"]-1)<1e-6 for x in results),
            "mesh_outside_yes":sum(x["grades"][1]=="YES" and abs(x["winding"])<1e-6 for x in results),
            "aperture":partial.aperture(physical),"coordinate_units":"model",
            "hold":"surface repair requires feature-local clipping across these independently bracketed contacts"}


def witness_brackets(physical,tips,grades):
    start,_,finish=tips
    def label(s):
        point=tuple(a+s*(b-a) for a,b in zip(start,finish,strict=True))
        return typical_verify.read_point(physical,point)[0]
    rows=[]
    for (low,high),(left,right) in zip(((Q(0),Q(1,2)),(Q(1,2),Q(1))),zip(grades[:-1],grades[1:],strict=True),strict=True):
        for _ in range(28):
            m=(low+high)/2
            sign=label(m)
            if sign==left:
                low=m
            elif sign==right:
                high=m
            else:
                break
        rows.append({"range":[str(low),str(high)],"grades":[left,right],
                     "scope":"opposite exact signs in a continuous distance profile"})
    return rows


def analytical_ideal(physical):
    a,b,c=map(Q,physical["abc"])
    total=a+b+c
    lower=max(Q(0),2*max(a,b,c)-total)
    reach=[(lower,total)]
    ideal=[]
    outer=a+b-c
    inner=abs(a-b)
    if c>=inner and outer>=0:
        ideal.append((Q(0),min(c-inner,outer)))
    if c+inner<=outer and (c+inner,outer) not in ideal:
        ideal.append((c+inner,outer))
    return {"R0":reach,"F0":ideal}


def extrema(vertices,intervals):
    if not len(vertices):
        return {"outside":0}
    if not intervals:
        return {"outside":len(vertices),"first":vertices[0].tolist()}
    radii=np.linalg.norm(vertices,axis=1)
    distances=np.stack([np.maximum(float(a)-radii,radii-float(b)) for a,b in intervals]).min(axis=0)
    strict=distances>MODEL_TOLERANCE
    top=int(distances.argmax())
    return {"outside":int(strict.sum()),"minimum_radius":float(radii.min()),"maximum_radius":float(radii.max()),
            "outermost_deviation":float(max(0.,distances[top])),
            "strict_witness":vertices[top].tolist() if strict.any() else None}


def cavity_roles(mesh,topology):
    parts=[mesh.vertices[mesh.faces[f]] for f in component_faces(mesh)]
    roles=[]
    count=len(parts)
    volumes=[p.get("signed_volume") for p in topology["components"]]
    for i,triangles in enumerate(parts):
        if volumes[i] is None:
            roles.append({"shell":i,"depth":None,"pass":False})
            continue
        p=triangles[0].mean(axis=0)
        depth=sum(abs(mesh_checks.winding(p,parts[j]))>.5 for j in range(count)
                  if i!=j and volumes[j] is not None and abs(volumes[j])>abs(volumes[i]))
        roles.append({"shell":i,"depth":depth,"pass":(volumes[i]>0)==(depth%2==0)})
    return roles


def mesh_job(job):
    root,row,layer,sampled=job
    mesh=reopened(root,row,layer)
    outer=analytical_ideal(row["physical"])
    isfull=layer.startswith("F")
    triangles=mesh.vertices[mesh.faces]
    tested=np.concatenate((mesh.vertices,mesh.points))
    test_a=extrema(tested,outer["R0"])
    test_b=extrema(tested,outer["F0"]) if isfull else None
    reps=triangles[::max(1,len(triangles)//128)].mean(axis=1) if len(triangles) else np.empty((0,3))
    test_c=extrema(reps,outer["R0"])
    if sampled:
        notes=mesh_checks.inspect(mesh,{})
        nesting=cavity_roles(mesh,notes["topology"])
    else:
        notes=None
        nesting=[]
    return {"case":row["case"],"layer":layer,"physical_id":row["physical_id"],
            "size":{"vertices":len(mesh.vertices),"triangles":len(mesh.faces),"points":len(mesh.points)},
            "range_against_ideal_reach":test_a,"range_against_ideal_full":test_b,
            "representative_triangle_interiors_against_ideal_reach":test_c,
            "sampled_quality":notes,"cavity_nesting":nesting}


def accepted_replacements(context):
    results={}
    for sub in ("C04","C05"):
        base=context.output/"stages"/sub
        for row in records.read(base/"gallery-assets.json"):
            display=gallery_stage.read_js_mesh(base/row["mesh"],row["key"])
            render=mesh_checks.inspect(wide_arithmetic(display),{})
            mesh=display
            if row["qualification"]=="qualified-sampled":
                mesh=mesh_checks.read_obj(base/row["obj"],row["layer"])
                if (not np.array_equal(display.vertices,mesh.vertices.astype("<f4"))
                    or not np.array_equal(display.faces,mesh.faces) or not np.array_equal(display.points,mesh.points)):
                    raise ValueError("replacement display differs from canonical precision conversion")
            rep=mesh_checks.inspect(mesh,{}) if mesh is not display else render
            nesting=cavity_roles(mesh,rep["topology"])
            adverse=bool(rep["nonmanifold_vertex_links"] or rep["contacts"]["possible_unintended_intersections"]
                         or any(not item["pass"] for item in nesting))
            results[row["case"],row["layer"]]={"descriptor":row,"opened_topology":rep["topology"],
                "cavity_nesting":nesting,"attached_mesh_failure":adverse,
                "float32_render_contacts":render["contacts"],
                "float32_max_coordinate_difference":float(np.max(abs(display.vertices-mesh.vertices),initial=0))}
    return results


def calculate(context,*,full=True):
    root,rows=atlas(context)
    coverage=context.parent/"stages/02G.2/coverage.json"
    old={(row["case"],row["layer"]):row["status"] for row in load(coverage)["rows"]}
    with (context.kit/"contracts/atlas_work.csv").open(newline="") as f:
        specs=list(csv.DictReader(f))
    if len(old)!=120 or len(specs)!=120 or set(old)!={(r["case"],r["layer"]) for r in specs}:
        raise ValueError("detached inventory roster")
    tasks=[(root,rows[case],tag,old[case,tag]=="qualified-sampled") for case,tag in old]
    if full:
        with ProcessPoolExecutor(max_workers=min(context.workers,4)) as process:
            report=list(process.map(mesh_job,tasks))
    else:
        report=[mesh_job(job[:-1]+(False,)) for job in tasks]
    replacements=accepted_replacements(context)
    downgrades=[]
    for row in report:
        case,tag=row["case"],row["layer"]
        if old[case,tag] not in ("qualified-sampled","partial"):
            continue
        range_failure=row["range_against_ideal_reach"]["outside"]
        wrong_cavity=any(not v["pass"] for v in row["cavity_nesting"])
        audit=row["sampled_quality"]
        other_failure=audit is not None and (audit["nonmanifold_vertex_links"] or
                           audit["contacts"]["possible_unintended_intersections"])
        witness_failure=(case,tag)==("02-typical90","RL")
        if range_failure or wrong_cavity or other_failure or witness_failure:
            reason="source mesh crosses independently checked ideal-reach boundary" if range_failure else (
                "hidden reach intervals or strict exported witness conflicts" if witness_failure else
                "invalid cavity orientation or sampled triangle intersection")
            # Omit the replacement mesh field so the gallery retains its
            # diagnostic visualization with solid download suppressed.
            downgrades.append({"case":case,"layer":tag,"physical_id":row["physical_id"],"qualification":"partial",
                               "evidence":"inventory.json","first_hold":reason})
    for (case,tag),replacement in replacements.items():
        if replacement["attached_mesh_failure"]:
            downgrades.append({"case":case,"layer":tag,"physical_id":rows[case]["physical_id"],
                "qualification":"partial","evidence":"inventory.json","first_hold":"canonical replacement mesh failed contact audit"})
    controls=[case for case,row in rows.items() if row["cohort"]=="control"]
    return {"rows":report,"controls":[{"case":case,"physical":rows[case]["physical_id"],
             "layers":[mesh_job((root,rows[case],name,False)) for name in ("R0","F0","RL","FL")]}
             for case in sorted(controls)],"relations":list(RELATIONS),
             "relations_scope":"radial containment checked against original ideal models, mesh crossover and physical task kept separate",
             "replacements":{f"{c}-{l}":r for (c,l),r in replacements.items()},
             "prior_sampled":sum(old[j]=="qualified-sampled" for j in old),
             "downgrades":downgrades},downgrades


def verify_attachment_roster(saved,downgrades):
    if records.encoded(saved)!=records.encoded(downgrades):
        raise ValueError("stale or reclassified C06 geometry attachments")

def produce(directory,context,upstream):
    root,data=atlas(context)
    edges=reach_02_edges(context,root,data["02-typical90"])
    local=section02.evaluate(data["02-typical90"]["physical"])
    section02.figure(directory/"reach02-local-overlay.png",reopened(root,data["02-typical90"],"RL"),local)
    records.write(directory/"reach02-local-section.json",local)
    report,downgrades=calculate(context)
    records.write(directory/"reach02-edges.json",edges)
    records.write(directory/"inventory.json",report)
    records.write(directory/"gallery-assets.json",downgrades)


def read(directory,context,upstream):
    root,data=atlas(context)
    edges=reach_02_edges(context,root,data["02-typical90"])
    report,downgrades=calculate(context)
    local=section02.evaluate(data["02-typical90"]["physical"])
    verify_attachment_roster(records.read(directory/"gallery-assets.json"),downgrades)
    for name,expected in (("reach02-edges.json",edges),("inventory.json",report),("gallery-assets.json",downgrades),
                          ("reach02-local-section.json",local)):
        if records.encoded(records.read(directory/name))!=records.encoded(expected):
            raise ValueError(f"stale or reclassified C06 evidence at {name}")
    # The surface remains partial until the local event brackets are connected
    # by checked patches. Point decisions and observed defects are established.
    row=data["02-typical90"]
    return records.result("C06",[
        records.claim("02 Typical90 RL exact missed-edge comparisons","ACCEPT",
                      "same physical reach samples and independently bracketed opposite grades",
                       physical=row["physical_id"],proof=("reach02-edges.json",)),
        records.claim("02 Typical90 RL exact local rear section","ACCEPT",
                      "two independently verified distance branches and fixed-X seam",
                      physical=row["physical_id"],proof=("reach02-local-section.json","reach02-local-overlay.png")),
        records.claim("02 Typical90 RL conforming replacement surface","PARTIAL",
                      "distance feature and clipped patch connectivity remain to be enclosed",
                      physical=row["physical_id"],proof=("reach02-edges.json","gallery-assets.json")),
        records.claim("120 atlas references and independent controls","PARTIAL" if downgrades else "ACCEPT",
                      "reopened files and scoped numerical geometry audit",
                      proof=("inventory.json",))],
        {"layers":len(report["rows"]),"controls":len(report["controls"]),
         "sampled":report["prior_sampled"],"new_meshes":len(report["replacements"]),
         "edge_midpoints":edges["tested"],"verified_reversals":edges["reversals"],"downgrades":len(downgrades)})
