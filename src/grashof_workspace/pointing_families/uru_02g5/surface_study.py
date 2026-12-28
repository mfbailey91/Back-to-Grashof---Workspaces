"""Build and independently reopen the 02G.5 diagnostic mesh study."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from math import fsum
from pathlib import Path
from runpy import run_path
from time import perf_counter

import numpy as np

from ..uru_02f5d.reconstruct.topology import Mesh, audit
from ..uru_02f5e.registry import physical_id
from ..uru_02g2 import records, triangles as V
from ..uru_02g2.sections import typical
from ..uru_02g2.sections.assets import signed_volume
from ..uru_02g3 import endpoints
from ..uru_02g4 import fresh
from . import surface, surface_assets, surface_controls, surface_figures, surface_sections

SCHEMA = "uru.02g5.numerical-surface.v1"
ORDER = ("02-typical90","01-typical90","06-typical90")


def receipt(path, value, create):
    if create:
        records.write(path,value)
    elif path.read_bytes() != records.encoded(value):
        raise ValueError(f"numerical study readback differs: {path.name}")


def onset(profile, mesh, owner, section, treatment, level):
    report = section(mesh)
    picked = sorted({idx for group in report["face_indices"] for idx in group})
    chart = typical.bind(profile)
    labels = owner["labels"][owner["codes"][picked]]
    selected = mesh.xyz[mesh.faces[picked]]
    surface_rows=[]
    for index,label,vertices in zip(picked,labels,selected,strict=True):
        kind = surface.region_kind(label)
        center = vertices.mean(axis=0)
        projected = surface.as_middle(chart,np.vstack((vertices, center))) if kind==surface.Kind.MIDDLE else None
        valid = projected is not None and np.isfinite(projected).all()
        distances=np.linalg.norm(np.vstack((vertices,center))-projected,axis=1).tolist() if valid else None
        residual = None
        if valid:
            a,b,c = map(float,chart.lengths)
            x,y,z = center
            h = -surface.C10*x+surface.S10*abs(y)
            d = surface.S10*x+surface.C10*abs(y)
            residual = (np.hypot(h,abs(z)-a)-b)**2+d*d-c*c
        surface_rows.append({"wire_face":index,"owner":str(label),"kind":kind.value,
                             "id":int(owner["ids"][index]),"parent":int(owner["parents"][index]),
                             "seed":int(owner["seed"][index]),"sampled_projection_distances_model":distances,
                             "centroid_implicit_residual_model2":residual})
    return {**report,"treatment":treatment,"level":level,"sampled_owners":surface_rows}


def geometry(mesh, owner, profile, case, level, treatment):
    value = Mesh(mesh.xyz,mesh.faces,mesh.points)
    shape = audit(value)
    total = signed_volume(value)
    max_error = Q(1,10**10)*sum(map(Q,profile["abc"]))**3
    shells = [component["signed_volume"] for component in shape["components"]]
    conserved = all(volume is not None for volume in shells) and abs(fsum(shells)-total) <= float(max_error)
    stride = max(1,len(mesh.faces)//1024)
    sample = mesh.xyz[mesh.faces[::stride]]
    edges = np.linalg.norm(sample-np.roll(sample,1,axis=1),axis=2)
    result = {"shape":shape,"total_volume_estimate":total,"shell_sum_agrees":conserved,
              "sampled_edge_model":{"maximum":float(edges.max()),"p95":float(np.quantile(edges,.95))}}
    historical={"01-typical90":27195,"02-typical90":120022}
    if level==3 and treatment=="R" and case in historical:
        idx=historical[case]
        label=owner["labels"][owner["codes"][idx]]
        center=mesh.xyz[mesh.faces[idx]].mean(axis=0)
        a,b,c=map(float,map(Q,profile["abc"]))
        radius=b-c
        center[2]-=np.sign(center[2])*a
        result["historical_false_owner"]={"wire_face":idx,"owner":str(label),"kind":surface.region_kind(label).value,
             "unsigned_distance_to_unclipped_rear_sphere_model":float(abs(np.linalg.norm(center)-radius))}
    return result


def line_results(mesh, cuts, scale):
    indexed=endpoints.IndexedWire(mesh)
    counts, rows = {}, []
    for cut in cuts:
        raw=indexed.edge(cut.p,cut.q,tuple(cut.probes)) if cut.disposition!="INAPPLICABLE" else None
        result=surface_controls.grade(cut,raw,scale) if raw is not None else None
        counter = counts.setdefault(cut.group,Counter())
        counter["attempted"]+=1
        counter[cut.disposition.lower()]+=1
        if result is not None:
            counter["passed"]+=result["pass"]
            counter["proper_crossings"]+=bool(raw["crossings"])
            counter["unresolved_wire"]+=raw["status"]!="OK"
        rows.append({"id":cut.id,"group":cut.group,"measurement":result})
    return {"summary":{k:dict(v) for k,v in counts.items()},"rows":rows}


def verify_focused(physical, output, treatment="RL"):
    """Independently qualify the 32 connected and four genuine-gap Arm 02 wires."""
    output=Path(output)
    seal=records.unseal(records.read(output/"wire-seal.json"))
    packet=seal[f"{treatment}/02-typical90-FL-L3"]
    if packet["physical_id"]!=physical_id(physical):
        raise ValueError("Arm 02 lateral receipt has the wrong physical profile")
    scale=sum(map(Q,physical["abc"]))
    cuts=list(surface_controls.lateral_controls(physical))
    wire,_=surface_assets.read(output,"02-typical90",3,treatment,packet)
    result={"wire_sha256":packet["format_sha256"],"profiles":packet["physical_id"],
            "formats":{fmt:line_results(mesh,cuts,scale) for fmt,mesh in wire.items()}}
    V.TriangleMesh.vertex.cache_clear()
    path=output/"arm02-l3-lateral-admission.json"
    if path.exists() and records.unseal(records.read(path))[treatment]!=result:
        raise ValueError("Arm 02 focused wire observations differ on reopening")
    return result


def case_inputs(unit, integration, baseline, review, seed):
    pinned,case,physical,group = unit
    baseline_jobs = list(surface_controls.archived(physical,pinned,case,group,integration,baseline,review))
    excluded = {fresh.segment_id(physical,c.p,c.q) for c in baseline_jobs}
    new = surface_controls.new_roster(physical,seed,excluded)
    return baseline_jobs+new


def measure_case(unit, output, integration, baseline, review, brief, paired_planes, sealed, *, create):
    _,case,physical,_=unit
    scale=sum(map(Q,physical["abc"]))
    seed=records.digest({k:v["format_sha256"] for k,v in sealed.items()})
    cut=run_path(str(brief/"checks"/"plane_slice.py"))["section"] if case==ORDER[0] else None
    cuts=case_inputs(unit,integration,baseline,review,seed)
    receipt(output/f"{case}-line-requests.json",records.sealed({"seed":seed,"rows":[c.wire() for c in cuts]}),create)
    report, timings = {}, {}
    for treatment in surface.TREATMENTS:
        for level in (1,2,3):
            key=f"{treatment}/{case}-FL-L{level}"
            packet=sealed[key]
            wire,owner=surface_assets.read(output,case,level,treatment,packet)
            report[key]={}
            for fmt,mesh in wire.items():
                t=perf_counter()
                lines=line_results(mesh,cuts,scale)
                elapsed=perf_counter()-t
                sections=surface_sections.measure(physical,case,paired_planes,mesh,packet["format_sha256"][fmt])
                shape=geometry(mesh,owner,physical,case,level,treatment)
                local=onset(physical,mesh,owner,cut,treatment,level) if cut else None
                report[key][fmt]={"lines":lines,"sections":sections,"geometry":shape,"onset":local}
                timings[f"{key}/{fmt}"]={"line_queries_s":elapsed,"total_checks_s":perf_counter()-t}
                V.TriangleMesh.vertex.cache_clear()
            print("paired surface",key,{fmt: values["lines"]["summary"].get("lateral")
                   for fmt,values in report[key].items()},flush=True)
            if create:
                summary = {key:value for key,value in report.items()}
                records.write(output/f"{case}-measurements.in-progress.json",summary)
    receipt(output/f"{case}-measurements.json",records.sealed(report),create)
    if create:
        (output/f"{case}-measurements.in-progress.json").unlink()
        records.write(output/f"{case}-query-costs.json",timings)
    return report


def preexport(unit, output, brief, seal, *, create):
    """Replay Arm 02's pre-serialization slice, then compare both actual wires."""
    _,case,physical,group=unit
    cut=run_path(str(brief/"checks"/"plane_slice.py"))["section"]
    observed={}
    for chart,level,control in surface.levels(physical,[endpoints.endpoints(row) for row in group]):
        for treatment in surface.TREATMENTS:
            layer,run=surface.treat(chart,control,treatment,level)
            key=f"{treatment}/{case}-FL-L{level}"
            packet=seal[key]
            expected=surface_assets.array_digest(layer.faces,"<i8")
            if expected!=packet["faces_sha256"] or run["status"]!=packet["status"]:
                raise ValueError(f"pre-export geometry differs from sealed refinement: {key}")
            float_wire=V.TriangleMesh(layer.vertices,layer.faces,layer.points)
            raw=cut(float_wire)
            V.TriangleMesh.vertex.cache_clear()
            wires,_=surface_assets.read(output,case,level,treatment,packet)
            formats={}
            for fmt,mesh in wires.items():
                post=cut(mesh)
                formats[fmt]={"observed":post,"coordinates_equal_after_float32_rounding":
                                 bool(np.array_equal(mesh.xyz,np.asarray(layer.vertices,dtype="<f4"))),
                              "maximum_vertex_displacement_model":
                                 float(np.linalg.norm(mesh.xyz-layer.vertices,axis=1).max()),
                              "slice_onset_displacement_model":post["min_X"]-raw["min_X"]}
                V.TriangleMesh.vertex.cache_clear()
            observed[key]={"pre_export":raw,"formats":formats}
    result={"scope":"direct equatorial slices before and after format serialization","observations":observed}
    receipt(output/"arm02-preexport-comparison.json",records.sealed(result),create)
    return result


def focused_artifacts(output, reports, seals, *, create):
    arm02=reports["02-typical90"]
    arm01=reports["01-typical90"]
    focus, onset_rows, polar = {}, {}, {}
    for treatment in surface.TREATMENTS:
        key=f"{treatment}/02-typical90-FL-L3"
        views=arm02[key]
        scores={}
        for fmt,view in views.items():
            saved=view["lines"]
            names={"genuine-gap","lateral"}
            scores[fmt]={"summary":{k:v for k,v in saved["summary"].items() if k in names},
                         "rows":[r for r in saved["rows"] if r["group"] in names]}
        focus[treatment]={"wire_sha256":seals[key]["format_sha256"],"profiles":seals[key]["physical_id"],
                          "formats":scores}
        onset_rows[treatment]={fmt:{k:v for k,v in view["onset"].items()
                               if k not in ("treatment","level","sampled_owners")} for fmt,view in views.items()}
        polar[treatment]={}
        for level in (1,2,3):
            wire=arm01[f"{treatment}/01-typical90-FL-L{level}"]
            rows={fmt:next(row for row in view["sections"]["observations"]
                           if row["request"]["plane"]["offset"]=="-1799547/1000003") for fmt,view in wire.items()}
            area=rows["JS"]["reference"]["area_model2"]
            polar[treatment][level]={"area_by_format_model2":{fmt:r["mesh_area_model2"] for fmt,r in rows.items()},
                                     "area_reference_model2":area,"relative_error":rows["JS"]["relative_error"]}
    receipt(output/"arm02-l3-lateral-admission.json",records.sealed(focus),create)
    receipt(output/"arm02-l3-onset.json",records.sealed(onset_rows),create)
    receipt(output/"arm01-worst-polar-comparison.json",records.sealed({"rows":polar}),create)
    if create:
        surface_figures.render(output,{name:values["JS"] for name,values in onset_rows.items()},polar)


def science(output, seal, reports):
    comparisons, cost_pairs = {}, {}
    for case, report in reports.items():
        comparisons[case]={}
        for key, formats in report.items():
            comparisons[case][key]={"construction_status":seal[key]["status"],
                "triangles":seal[key]["triangles"],"formats":{
                    fmt:{"line_counts":values["lines"]["summary"],
                         "sections":{k:v for k,v in values["sections"].items() if k!="observations"},
                         "shell_sum_agrees":values["geometry"]["shell_sum_agrees"],
                         "valid_winding":values["geometry"]["shape"]["valid_winding"],
                         "onset_min_X":values["onset"]["min_X"] if values["onset"] else None}
                    for fmt,values in formats.items()}}
        controls = [key for key in report if key.startswith("R/")]
        cost_pairs[case] = {}
        for key, candidate in comparisons[case].items():
            if key in controls:
                continue
            target = candidate["triangles"]
            best = min(controls, key=lambda k:abs(comparisons[case][k]["triangles"]-target))
            count = comparisons[case][best]["triangles"]
            cost_pairs[case][key] = {"closest_control":best,"control_triangles":count,
                                     "candidate_triangles":target,"candidate_to_control_triangle_ratio":target/count}
    return {"schema":SCHEMA,"status":"PARTIAL","qualification":"PARTIAL","engineering_export":False,
            "authority":"physical Typical90 classifier and strict typed cut reader",
            "historical_fresh_score_per_format":"213/216",
            "paired_planes":{"historical":96,"historical_area_references":60,"new_oblique_references":3},
            "analytical_acceptance_evidence":"analytical/",
            "scope":"finite sampled wire, line, section and geometry observations",
            "wire_seal_sha256":records.sha(output/"wire-seal.json"),"cases":comparisons,
            "nearest_triangle_cost_pairs":cost_pairs}


def execute(previous, integration, kit, brief, baseline, review, output, *, create, prepared=False):
    output=Path(output)
    units={u[1]:u for u in endpoints.inputs(previous,kit)}
    if create and not prepared:
        output.mkdir(parents=True,exist_ok=True)
        packets,timings=surface_assets.build([units[name] for name in ORDER],baseline,output)
        records.write(output/"wire-seal.json",records.sealed(packets))
        records.write(output/"construction-costs.json",timings)
    seal=records.unseal(records.read(output/"wire-seal.json"))
    planes=surface_sections.reference_rows(brief,units.values())
    receipt(output/"paired-plane-requests.json",records.sealed(planes),create)
    with ProcessPoolExecutor(max_workers=len(ORDER)) as pool:
        jobs={case:pool.submit(measure_case,units[case],output,integration,baseline,review,brief,
                               planes[case],seal,create=create) for case in ORDER}
        preexport(units["02-typical90"],output,brief,seal,create=create)
        results={case:job.result() for case,job in jobs.items()}
    focused_artifacts(output,results,seal,create=create)
    summary=science(output,seal,results)
    receipt(output/"surface-measurements.json",records.sealed(summary),create)
    manifest={"schema":SCHEMA,"science":summary,"files":records.inventory(output,exclude=("manifest.json",))}
    receipt(output/"manifest.json",records.sealed(manifest),create)
    return summary


def produce(previous, integration, kit, brief, baseline, review, output):
    return execute(previous,integration,kit,brief,baseline,review,output,create=True)


def verify(previous, integration, kit, brief, baseline, review, output):
    return execute(previous,integration,kit,brief,baseline,review,output,create=False)
