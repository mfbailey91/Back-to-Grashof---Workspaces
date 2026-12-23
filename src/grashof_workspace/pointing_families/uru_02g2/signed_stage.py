"""Recover positive cap intervals and refine the registered signed Narrow charts."""
from fractions import Fraction as Q
from math import ceil, sqrt
import os
from pathlib import Path
from shutil import copy2
from statistics import median
import csv

import numpy as np

from ..uru_02f5d.reconstruct.topology import combine
from ..uru_02f5f1 import point, scope, verify_point
from ..uru_02f5g import disk_cover
from ..uru_02f5g.scope import admits
from ..uru_02g1.points import CATALOG
from ..uru_02g_atlas import signed as meridian
from . import records
from .section_stage import ADVERSE, physical
from .sections import assets, positive, signed_surface
from .sections.triangles import line_intervals_xy, triangle_cut, wire_cut
from .sections.wire import Plane, vector

LEVELS=((2,64,16),(2,128,32),(2,256,48))


def source(context, row):
    case=row["case"]
    record=records.read(context.older/"stages/02G.1/levels"/case/f"{case}-FL-L3.json")
    if record["physical_id"]!=row["physical_id"] or record["layer"]!="FL":
        raise ValueError("older signed chart is bound to a different mechanism or task")
    return record


def predict(row, tip):
    model=admits(row["physical"])
    request=scope.request(row["physical"],tip,registry=CATALOG)
    result=point.classify(request)
    witness=disk_cover.propose(model,tip,budget=12_000,max_depth=24)
    if (not verify_point.verify(request,result) or not disk_cover.verify(model,tip,witness) or
        result["grade"]!="YES" or witness["grade"]!="YES"):
        raise ValueError("known contained positive section needs independent point and disk proof")
    return {"physical_id":request.physical_id,"point":result,"disk":witness}


def verified_level(mesh, opened):
    return (np.array_equal(opened.vertices,mesh.vertices.astype(np.float32)) and
            np.array_equal(opened.faces,mesh.faces) and
            np.array_equal(opened.points,mesh.points.astype(np.float32)))


def checkpoint_paths(item):
    return (item["mesh"],item["obj"],str(Path(item["obj"]).with_suffix(".mtl")))


def recover_first_level(directory, checkpoint, binding, item, mesh):
    if checkpoint is None:
        return False
    for manifest in sorted(checkpoint.glob("D04-*/interruption.json")):
        source=manifest.parent
        if source==directory:
            continue
        try:
            saved=records.unseal(records.read(manifest))
            if saved.get("binding")!=binding or saved.get("level")!=item or saved.get("next_level")!=2:
                continue
            relative=checkpoint_paths(item)
            if saved.get("files")!={name:records.sha(records.member(source,name)) for name in relative}:
                continue
            if not verified_level(mesh,assets.readback(source,item,"FL")[0]):
                continue
        except (OSError,ValueError,TypeError,KeyError):
            continue
        for name in relative:
            destination=directory/name
            destination.parent.mkdir(exist_ok=True)
            copy2(source/name,destination)
        print("D04 matched and reused first written signed level",item["key"],flush=True)
        return True
    return False


def finite_levels(directory, row, chart, charts, production, checkpoint=None, recipe=None):
    candidates=[]
    stem=row["case"]
    for level,resolution in enumerate(LEVELS,1):
        prediction, metric=signed_surface.positive_mesh(chart,resolution)
        reflected=signed_surface.negative_mesh(chart,charts,resolution)
        mesh=combine([prediction,reflected])
        key=f"{stem}-FL-L{level}"
        item={"level":level,"key":key,"mesh":f"assets/{key}.js",
              "obj":f"assets/{key}.obj","triangles":len(mesh.faces)}
        first_checkpoint=(stem=="10-narrow" and level==1)
        binding={"policy":list(resolution),"physical_id":chart.physical_id,"recipe":recipe}
        if production and not (first_checkpoint and recover_first_level(directory,checkpoint,binding,item,mesh)):
            assets.candidate(directory,stem,"FL",level,mesh)
        js,obj=assets.readback(directory,item,"FL")
        if not verified_level(mesh,js):
            raise ValueError("signed triangle wire detached from the generated numerical patches")
        if (production and first_checkpoint and os.environ.get("URU02G2_INTERRUPT")=="D04:mid-patch"):
            hashes={name:records.sha(directory/name) for name in checkpoint_paths(item)}
            records.write(directory/"interruption.json",records.sealed({"stage":"D04","phase":"mid-patch",
                "published":False,"binding":binding,"level":item,"files":hashes,"next_level":2,
                "recovery_policy":"rebuild physical vertices and verify both wire formats before reuse"}))
            raise InterruptedError("controlled interruption D04:mid-patch after independent first level readback")
        candidates.append(({**item,**metric,"radius_intervals":resolution[0],"azimuth_intervals":resolution[2]},
                           assets.extract_sign(js,1),assets.extract_sign(obj,1),js))
    return candidates


def benchmark_planes(chart, old_lower):
    _,right,h0,_=positive.numerical_bounds(chart)
    bottom=sqrt(max(0.,(old_lower-h0)*(old_lower+h0)))
    top=sqrt((right-h0)*(right+h0))
    return [bottom+(top-bottom)*(k+.5)/96 for k in range(96)]


def area_rows(chart, mesh, planes):
    triangles=mesh.vertices[mesh.faces].astype(float)
    scale=float(sum(chart.lengths))
    info=[]
    for z in planes:
        reference=positive.numerical_area(chart,z)
        measured=signed_surface.section_metrics(triangles,z)
        error=abs(measured-reference)/max(reference,1e-8*scale**2)
        info.append({"z":z,"analytical_area_model2":reference,"exported_area_model2":measured,
                     "area_relative_error":error})
    return info


def quantiles(rows, baseline=None):
    values=[item["area_relative_error"] for item in rows]
    result={"median":median(values),"nearest_rank_p95":sorted(values)[ceil(.95*len(rows))-1],
            "maximum":max(values)}
    if baseline is not None:
        result["worse_than_uniform"]=sum(bool(x>y["area_relative_error"]+1e-12)
                                         for x,y in zip(values,baseline,strict=True))
    return result


def observation(mesh, chart, tip):
    x,y,z=tip
    slice_=triangle_cut(mesh,Plane.create((0,0,1),z))
    iv=line_intervals_xy(slice_,y)
    spans=[tuple(map(Q,pair)) for pair in iv["intervals"]]
    retained=any(lo<=x<=hi for lo,hi in spans)
    member=next(((lo,hi) for lo,hi in spans if lo<=x<=hi),None)
    reference=positive.x_interval(chart,y,z)
    lower,upper=(tuple(map(Q,reference[word])) for word in ("lower","upper"))
    err=None
    if member:
        width=upper[0]-lower[1]
        err=float(max(*(abs(member[0]-v) for v in lower),*(abs(member[1]-v) for v in upper))/width)
    return {"wire":"actual-serialized-vertices","tip":list(map(str,tip)),"membership":retained,
            "x_intervals":iv,"relative_endpoint_error_upper":err,
            "mesh_area_model2":slice_["area_model2"],
            "mesh_max_abs_y":str(max((abs(p[1]) for s in slice_["segments"] for p in s),default=Q(0))),
            "loops":len(slice_["loops"]),"section":wire_cut(slice_)}


def measured_contacts(chart, mesh, tip):
    x,y,z=tip
    reference=positive.x_interval(chart,y,z)
    left,right=tuple(map(Q,reference["lower"])),tuple(map(Q,reference["upper"]))
    margin=min(x-left[1],right[0]-x)
    # Select independent strictly inside/outside probes from the *physical*
    # interval. A renderer cannot select its own successful probe coordinates.
    width=right[0]-left[1]
    offsets=(left[0]-width/8,left[1]+width/8,right[0]-width/8,right[1]+width/8)
    reflected=[]
    for yy,zz in ((y,z),(-y,z),(y,-z),(-y,-z)):
        observed=observation(mesh,chart,(x,yy,zz))
        spans=[tuple(map(Q,s)) for s in observed["x_intervals"]["intervals"]]
        signature=[any(a<=probe<=b for a,b in spans) for probe in offsets]
        observed.pop("section")
        reflected.append({"tip":list(map(str,(x,yy,zz))),"candidate":observed,
                          "expected_probe_membership":[False,True,True,False],
                          "probe_x":list(map(str,offsets)),"observed":signature})
    return {"reflections":reflected,"strict_tip_margin":str(margin)}


def cap_controls(chart, js, obj):
    lower,upper,h0,_=positive.numerical_bounds(chart)
    symbolic=list(positive.contacts(chart))
    tests=[("equator",Q(0))]
    events=[]
    for item in symbolic:
        if item["sign"]<0:
            continue
        zlo,zhi=map(Q,item["z"])
        center=(zlo+zhi)/2
        error=Q(1,1_000_000)
        tests.extend(((item["feature"]+"-below",center-error),(item["feature"]+"-above",center+error)))
        target=np.asarray((h0,0,float(center)))
        js_gap=float(np.min(np.linalg.norm(js.vertices.astype(float)-target,axis=1)))
        obj_gap=float(np.min(np.linalg.norm(obj.vertices.astype(float)-target,axis=1)))
        events.append({"physical":item,"closest_serialized_vertex_distance_JS":js_gap,
                       "closest_serialized_vertex_distance_OBJ":obj_gap,
                       "scope":"analytical singleton retained; vertex displacement is numerical"})
    top=sqrt((upper-h0)*(upper+h0))
    for numerator in (7,13,23,33,43,54,58,62):
        tests.extend((("fresh-interior-plane",Q(str(sign*top*numerator/67))) for sign in (-1,1)))
    rows=[]
    for label,z in tests:
        plane=Plane.create((0,0,1),z)
        j=triangle_cut(js,plane)
        o=triangle_cut(obj,plane)
        if j!=o:
            raise ValueError("named or fresh positive control differs across serialized formats")
        rows.append({"name":label,"z":str(z),"physical_display_area":positive.numerical_area(chart,float(z)),
                     "measured_serialized_area":j["area_model2"],"loops":len(j["loops"]),
                     "points":len(j["points"]),"unresolved_chains":len(j["open_chains"])})
    return {"numerical_planes":rows,"algebraic_contacts":events,
            "named_count":sum(row["name"]!="fresh-interior-plane" for row in rows)+len(events),
            "fresh_count":sum(row["name"]=="fresh-interior-plane" for row in rows)}


def negative_checks(chart, case, source_record):
    n=source_record["evidence"]["scope"]
    low,high=map(Q,n["shell_sample_endpoints"])
    radii=sorted({low+(high-low)*Q(i,8) for i in range(1,8)} |
                 {Q(e["estimate"]) for e in n["events"].values() if low<Q(e["estimate"])<high})
    if case.startswith("02"):
        return {"scope":"whole negative sheet from reviewed registered proof","events":n["events"],
                "fixed_radius_cuts":[{"r":str(r),"yaw":meridian.meridian(chart.lengths,r)["yaw_bounds"]}
                                     for r in radii]}
    receipts=[]
    for r in radii:
        row=meridian.meridian(chart.lengths,r)
        receipts.append({key:row[key] for key in ("r","yaw_bounds","L","U","B","active",
                                                   "shoulder_mode","edge_packet")})
    return {"scope":"strict bands retained with directed endpoint enclosures; off-axis exported joins pending",
            "events":n["events"],"fixed_radius_cuts":receipts}


def serialize_csv(rows):
    from io import StringIO
    stream=StringIO(newline="")
    fields=["case","scope","format","z","analytical_area_model2","exported_area_model2","area_relative_error"]
    writer=csv.DictWriter(stream,fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def compute(directory,context,production,upstream=None):
    roster=physical(context)
    sections,levels,report,catalogue,csv_rows={},{},{},[],[]
    if production and hasattr(context,"output"):
        from .dependencies import identity
        checkpoint=context.output/"attempts"
        recipe=identity("D04",context,upstream)
    else:
        checkpoint,recipe=None,None
    for case, tip in ADVERSE.items():
        row=roster[case]
        chart=positive.admit(row["physical"])
        tip=vector(tip)
        x,y,z=tip
        analytical=positive.x_interval(chart,y,z)
        if analytical["status"]!="INTERVAL" or not Q(analytical["lower"][1])<x<Q(analytical["upper"][0]):
            raise ValueError("closed section interval must exist before tessellation")
        point_use=predict(row,tip)
        old,_=assets.parent_wires(context,row,"FL")
        old=assets.extract_sign(old,1)
        history=source(context,row)
        charts=signed_surface.original_charts(case,row["physical"],history)
        original=signed_surface.experimental_positives(chart,charts[0][2],history["evidence"]["resolution"])
        baseline=original["linear"]
        if not np.array_equal(old.vertices[old.faces],baseline.vertices[baseline.faces]):
            raise ValueError("the original positive triangles failed coordinate-for-coordinate regeneration")
        planes=benchmark_planes(chart,charts[0][2][0][0])
        expected=positive.numerical_area(chart,float(z))
        old_observation=observation(old,chart,tip)
        if old_observation["membership"]:
            raise ValueError("the old off-axis counterexample did not reproduce")
        base=area_rows(chart,baseline,planes)
        trials={}
        for method,mesh in original.items():
            trial_observation=observation(mesh,chart,tip)
            trial=area_rows(chart,mesh,planes)
            trials[method]={"triangles":len(mesh.faces),**quantiles(trial,base),
                            "tip_recovered":trial_observation["membership"],
                            "adverse_signed_relative_deficit":1-trial_observation["mesh_area_model2"]/expected}
            csv_rows.extend({"case":case,"scope":"same-count-"+method,"format":"JS",**r} for r in trial)
        if len({t["triangles"] for t in trials.values()})!=1:
            raise ValueError("spacing trials use distinguishable face counts")
        generations=finite_levels(directory,row,chart,charts,production,checkpoint,recipe)
        new_levels=[]
        for desc,js,obj,full in generations:
            j=area_rows(chart,js,planes)
            o=area_rows(chart,obj,planes)
            if j!=o:
                raise ValueError("measured signed cut error differs by serialization")
            ref=observation(js,chart,tip)
            second=observation(obj,chart,tip)
            if ref!=second:
                raise ValueError("exact adverse cut differs by serialization")
            error=abs(ref["mesh_area_model2"]-expected)/expected
            new_levels.append({**desc,"historical_positive_96":quantiles(j),
                               "adverse_area_relative":error,"adverse_tip_recovered":ref["membership"],
                               "adverse_endpoint_error_over_width_upper":ref["relative_endpoint_error_upper"],
                               "signed_volume_model3":assets.signed_volume(full)})
        descriptor,js,obj,_=generations[-1]
        final_js=observation(js,chart,tip)
        final_obj=observation(obj,chart,tip)
        diagnostics=measured_contacts(chart,js,tip)
        history_result=area_rows(chart,js,planes)
        for fmt in ("JS","OBJ"):
            csv_rows.extend({"case":case,"scope":"candidate-final","format":fmt,**r} for r in history_result)
            csv_rows.append({"case":case,"scope":"adverse","format":fmt,"z":str(z),
                             "analytical_area_model2":expected,"exported_area_model2":final_js["mesh_area_model2"],
                             "area_relative_error":new_levels[-1]["adverse_area_relative"]})
        sections[case]={"physical_id":chart.physical_id,"plane":{"axis":"z","offset":str(z)},
                        "analytical_x_at_tip_y":analytical,"analytical_area_model2":expected,
                        "point_and_disk":point_use,"old":old_observation,"JS":final_js,"OBJ":final_obj,
                        "reflections":diagnostics,"symbolic_contacts":list(positive.contacts(chart)),
                        "positive_feature_controls":cap_controls(chart,js,obj)}
        qualification=all(row_["candidate"]["membership"] and row_["observed"]==row_["expected_probe_membership"]
                          for row_ in diagnostics["reflections"])
        levels[case]={"triangles_reproduced":True,"trials":trials,"levels":new_levels}
        report[case]={"qualification":"partial","positive_adverse_pass":qualification and
                      new_levels[-1]["adverse_area_relative"] <= .01 and
                      new_levels[-1]["adverse_endpoint_error_over_width_upper"] is not None and
                      new_levels[-1]["adverse_endpoint_error_over_width_upper"] <= .1,
                      "positive_historical_section_metric_pass":new_levels[-1]["historical_positive_96"]["nearest_rank_p95"]<=.005 and
                      new_levels[-1]["historical_positive_96"]["maximum"]<=.02,
                      "negative_sections":negative_checks(chart,case,history),
                      "hold":"remaining off-axis signed contacts and whole-layer D08 qualification"}
        catalogue.append({"case":case,"layer":"FL","physical_id":chart.physical_id,"mesh":descriptor["mesh"],
                          "obj":descriptor["obj"],"key":descriptor["key"],"evidence":"signed_meshes.json",
                          "levels":[d for d,*_ in generations],"qualification":"partial",
                          "inspection":"signed_section_details.json","first_hold":report[case]["hold"]})
    return sections,levels,report,catalogue,csv_rows


def figure(path, case, chart, data):
    from matplotlib import use
    use("Agg")
    from matplotlib import pyplot as plt

    x,y,z=vector(ADVERSE[case])
    _,r,h0,c=positive.numerical_bounds(chart)
    ys=np.linspace(-positive.limit_y(r,float(z),c),positive.limit_y(r,float(z),c),301)
    from math import cos,radians,sin
    s,k=sin(radians(13)),cos(radians(13))
    a=(c+k*np.abs(ys))/s
    b=np.sqrt(r*r-float(z)**2-ys**2)
    fig,ax=plt.subplots(figsize=(7.4,5.7),layout="constrained")
    ax.fill_betweenx(ys,a,b,color="#94d4c1",alpha=.40,label="Physical section")
    for key,color,style,label in (("old","#b14c36","--","02G.1 triangulation"),
                                 ("JS","#144975","-","02G.2 candidate (JS and OBJ)")):
        for i,loop in enumerate(data[key]["section"]["loops"]):
            q=np.array([list(map(float,vector(v))) for v in loop])
            ax.plot(q[:,0],q[:,1],style,color=color,label=label if i==0 else None)
    ax.plot([float(x)],[float(y)],marker="o",color="#152e39",label="Verified tip")
    ax.hlines(float(y),float(Q(data["analytical_x_at_tip_y"]["lower"][0])),
              float(Q(data["analytical_x_at_tip_y"]["upper"][1])),color="#08785c",linewidth=2)
    ax.set(title=f"Arm {case[:2]} Narrow · Positive X at z = {float(z):g}",
           xlabel="Shoulder X (model units)",ylabel="Shoulder Y (model units)",aspect="equal")
    ax.legend(loc="best")
    fig.savefig(path,dpi=140)
    plt.close(fig)


def produce(directory, context, upstream):
    sections,levels,report,catalogue,rows=compute(directory,context,True,upstream)
    for name,data in (("signed_section_details.json",sections),("adaptive_levels.json",levels),
                      ("signed_meshes.json",report),("geometry_assets.json",catalogue)):
        records.write(directory/name,data)
    (directory/"signed_sections.csv").write_bytes(serialize_csv(rows))
    roster=physical(context)
    gallery=[]
    for case,item in sections.items():
        name=f"arm{case[:2]}_comparison.png"
        figure(directory/name,case,positive.admit(roster[case]["physical"]),item)
        gallery.append({"case":case,"title":f"Arm {case[:2]} Narrow positive section",
                        "plane":"XY","offset":item["plane"]["offset"],"figure":name,
                        "evidence":"signed_section_details.json"})
    records.write(directory/"gallery_sections.json",gallery)


def read_stage(directory, context, upstream):
    sections,levels,report,catalogue,rows=compute(directory,context,False)
    for name,data in (("signed_section_details.json",sections),("adaptive_levels.json",levels),
                      ("signed_meshes.json",report),("geometry_assets.json",catalogue)):
        if records.encoded(records.read(directory/name))!=records.encoded(data):
            raise ValueError(f"independent signed section comparison changed {name}")
    if (directory/"signed_sections.csv").read_bytes()!=serialize_csv(rows):
        raise ValueError("detached signed section ledger")
    gallery=records.read(directory/"gallery_sections.json")
    expected=[{"case":case,"title":f"Arm {case[:2]} Narrow positive section",
               "plane":"XY","offset":item["plane"]["offset"],"figure":f"arm{case[:2]}_comparison.png",
               "evidence":"signed_section_details.json"} for case,item in sections.items()]
    if gallery!=expected or any(not (directory/row["figure"]).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
                                for row in expected):
        raise ValueError("missing or detached equal-scale signed comparison figure")
    claims=[]
    for case,row in sections.items():
        admitted=report[case]["positive_adverse_pass"]
        claims.extend([
            records.claim("positive-adverse-physical-and-exported-section","ACCEPT" if admitted else "PARTIAL",
                          "checked-exact-point-and-signed-interval-in-both-wires",physical=row["physical_id"],
                          proof=("signed_section_details.json","gallery_sections.json",f"arm{case[:2]}_comparison.png")),
            records.claim("signed-whole-layer-fidelity","PARTIAL",report[case]["hold"],physical=row["physical_id"],
                          proof=("signed_meshes.json","adaptive_levels.json","geometry_assets.json")),
        ])
    return records.result("D04",claims,{"adverse_sections":len(sections),"historical_planes":96*len(sections),
                                         "levels":len(LEVELS),
                                         "named_positive_sections":sum(r["positive_feature_controls"]["named_count"] for r in sections.values()),
                                         "extra_positive_sections":sum(r["positive_feature_controls"]["fresh_count"] for r in sections.values()),
                                         "adverse_pass":sum(r["positive_adverse_pass"] for r in report.values())})
