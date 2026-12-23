"""Reach-only feature and edge audit with independent wire volume checks."""
from collections import Counter
from fractions import Fraction as Q
from math import fsum, lcm
from io import StringIO
import csv
import json

import numpy as np

from ..uru_02f.request import REACH, Profile, Request
from ..uru_02f3.inner_alignment import BoundaryEngine
from ..uru_02f5c import reach, verify_reach
from ..uru_02f5d.reconstruct.topology import Mesh, component_faces
from ..uru_02f5e import narrow, typical_verify
from ..uru_02f5e.reach_replay import record_for, verify_record
from ..uru_02g1 import recover08, section02
from ..uru_02g_atlas import gallery_stage, mesh_checks
from . import records
from .section_stage import physical
from .sections import assets, reach_cells, reach_distance
from .sections.triangles import triangle_cut, wire_cut
from .sections.wire import Plane, vector

ARM08_EDGE=(201555,208866)
ARM08_NEGATIVE_CONTROLS=((255898,263124),(257088,264314),(349810,357036),(351000,358226))
STATUS={"Y":"YES","N":"NO","O":"OPEN"}


def narrow_grade(physical,tip,engine):
    model=narrow.describe(physical)
    if model is None:
        raise ValueError("reach challenge not from a registered Narrow physical model")
    profile=Profile.create(model["stops"],units="degrees")
    lengths=tuple(map(Q,physical["abc"]))
    target=vector(tip)
    denom=lcm(*(q.denominator for q in target))
    coordinates=[int(q*denom) for q in target]
    request=Request.from_profile(lengths,target,profile)
    if denom<=2**53 and max(map(abs,coordinates))<=2**53:
        ticks=np.asarray([coordinates],dtype=np.int64)
        proposed=reach.candidate_codes(lengths,profile,ticks,denom)
        verified=verify_reach.read_codes(lengths,profile,ticks,denom,proposed)
        grade=chr(int(verified[0]))
        if grade!="O":
            return {"task":REACH,"request":request.task_id(REACH),"tip":list(map(str,target)),
                    "grade":STATUS[grade],"proof_kind":"independent-closed-circle-or-exclusion",
                    "denominator":denom,"numerators":coordinates,"candidate_code":int(proposed[0])}
    goal={**model,"p":list(map(str,target))}
    receipt=record_for(0,goal,request,engine)
    checked=verify_record(receipt,0,goal,request)
    return {"task":REACH,"request":request.task_id(REACH),"tip":goal["p"],"grade":STATUS[checked],
            "proof_kind":"independent-directed-fallback","receipt":receipt}


def typical_features(row):
    chart=reach_distance.admit(row["physical"])
    scale=sum(chart.lengths)
    knots=tuple(Q(k,4)*scale for k in range(-4,5))
    check=[]
    for x,y,z in ((a,b,c) for a in knots for b in knots[1::3] for c in knots[::2]):
        tip=x,y,z
        forecast=reach_distance.evaluate(chart,row["physical"],tip)
        expected=typical_verify.read_point(row["physical"],tip)[0]
        if forecast["grade"]!=expected:
            # Different outward widths may leave an endpoint inconclusive.
            # Preserve pairs so no undecided arithmetic becomes a conflict.
            if {forecast["grade"],expected}=={"YES","NO"}:
                raise ValueError("opposing decisive reach at a calibrated physical request")
        forecast["independent_reader"]=expected
        check.append(forecast)
    return {"case":row["case"],"physical_id":row["physical_id"],"task":REACH,
            "independent_comparisons":len(check),"grades":dict(Counter(r["grade"] for r in check)),
            "uncertain_or_unequal":sum(r["grade"]!=r["independent_reader"] or r["grade"]=="OPEN" for r in check),
            "active_clipping_join":[chart.join_h.json(),chart.join_z.json()],
            "features":check}


def review_edges(context,roster,engine):
    for observed in ("legacy","screened"):
        if observed=="legacy":
            with (context.kit/"contracts/legacy_edges.csv").open(newline="") as stream:
                source=[]
                for raw in csv.DictReader(stream):
                    if raw["layer"]!="RL":
                        continue
                    probes=[{"tip":[raw[axis+tag] for axis in "xyz"],"t":t,"grade":grade}
                            for tag,t,grade in zip(("0","m","1"),("0","1/2","1"),raw["grades"].split(),strict=True)]
                    source.append({"case":raw["case"],"edge":raw["edge"],"physical_id":raw["physical_id"],"probes":probes})
        else:
            with (context.kit/"edge/edges.jsonl").open() as stream:
                source=[edge for line in stream if (edge:=json.loads(line))["layer"]=="RL"]
        for row in source:
            physical=roster[row["case"]]["physical"]
            if row["physical_id"]!=roster[row["case"]]["physical_id"]:
                raise ValueError("reach edge physical identity changed")
            checks=[]
            for anchor in row["probes"]:
                tip=vector(anchor["tip"])
                if observed=="legacy":
                    chart=reach_distance.admit(physical)
                    receipt=reach_distance.evaluate(chart,physical,tip)
                    classification=typical_verify.read_point(physical,tip)[0]
                    if classification!=receipt["grade"]:
                        raise ValueError("family reach lower envelope disagrees with exact meridian reader")
                else:
                    receipt=narrow_grade(physical,tip,engine)
                    classification=receipt["grade"]
                if classification!=anchor["grade"]:
                    raise ValueError("archived reached-edge counterexample failed independent readback")
                checks.append({"t":anchor["t"],"tip":anchor["tip"],"verified":classification,
                               "proof":receipt})
            yield {"case":row["case"],"cohort":observed,"edge_id":row.get("edge_id",row.get("edge")),
                   "physical_id":row["physical_id"],"task":REACH,"probes":checks}


def _axis_flux(mesh):
    tri=mesh.vertices.astype(float,copy=False)[mesh.faces]
    normal=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    return fsum(normal[:,0]*tri[:,:,0].mean(axis=1))/2


def volumes(mesh):
    cells=component_faces(mesh)
    shells=[]
    for indices in cells:
        subset=Mesh(mesh.vertices,mesh.faces[indices],mesh.points)
        value=assets.signed_volume(subset)
        shells.append({"orientation":"outward" if value>0 else "cavity" if value<0 else "flat",
                       "triangles":len(indices),"signed_model3":value})
    determinant=fsum(s["signed_model3"] for s in shells)
    independent=_axis_flux(mesh)
    if not determinant>0:
        raise ValueError("nonpositive material volume")
    return {"shells":shells,"sum_model3":determinant,"independent_axis_flux_model3":independent,
            "same_triangles_absolute_delta":abs(determinant-independent)}


def audit08(context,row,engine):
    root=context.parent/"stages/C04"
    member,samples,distribution=recover08.complete(context.older,root/"batches",1,only_verify=True)
    if member["physical_id"]!=row["physical_id"]:
        raise ValueError("08 Narrow replay rebound to different stops")
    grid,grades=samples[80]
    coord=grid.coordinates()
    qty=grid.denominator
    def point(index):
        return tuple(Q(int(q),qty) for q in coord[index])

    def probes(indices):
        a,b=map(point,indices)
        mid=tuple((x+y)/2 for x,y in zip(a,b,strict=True))
        evidence=[narrow_grade(row["physical"],p,engine) for p in (a,mid,b)]
        ends="".join(chr(int(grades.ravel()[i])) for i in indices)
        if (evidence[0]["grade"],evidence[-1]["grade"])!=tuple(STATUS[c] for c in ends):
            raise ValueError("08 endpoint grade does not match its lattice readback")
        return {"indices":list(indices),"endpoint_codes":ends,"probes":evidence}
    thin=probes(ARM08_EDGE)
    if [p["grade"] for p in thin["probes"]]!=["NO","YES","NO"]:
        raise ValueError("thin 08 Narrow independently verified legal interval did not reproduce")
    negatives=[probes(pair) for pair in ARM08_NEGATIVE_CONTROLS]
    if any(row_["grade"]!="NO" for pair in negatives for row_ in pair["probes"]):
        raise ValueError("historical narrow reach negative control became positive or unresolved")
    js,obj=assets.parent_wires(context,row,"RL")
    score_js,score_obj=volumes(js),volumes(obj)
    if score_js!=score_obj:
        raise ValueError("08 stable signed volumes differ on identical serialized triangles")
    orientations=Counter(shell["orientation"] for shell in score_js["shells"])
    if orientations!={"outward":1,"cavity":1}:
        raise ValueError("08 cavity did not reopen as one outward and one inward shell")
    volume_scale=float(sum(vector(row["physical"]["abc"])))**3
    if score_js["same_triangles_absolute_delta"]>1e-10*volume_scale:
        raise ValueError("08 independently computed same-triangle material volume failed")
    topology=row["layers"]["RL"]["shells"]
    previous_total=fsum(item["signed_volume"] for item in topology)
    return {"physical_id":row["physical_id"],"task":REACH,"batch_count":sum(v["batch_count"] for v in distribution.values()),
            "recovered_samples":sum(v["prior_pending"] for v in distribution.values()),
            "distribution":distribution,"old_reported_float32_shell_sum":previous_total,
            "old_top_level_estimate":row["layers"]["RL"]["numerical_volume"],"JS":score_js,"OBJ":score_obj,
            "known_missed_interval":thin,"prior_inconclusive_candidates":negatives}


def local_section(directory,context,row,production):
    profile=row["physical"]
    details=section02.evaluate(profile)
    chart=reach_distance.admit(profile)
    example=details["named_control"]["tip"]
    query=reach_distance.evaluate(chart,profile,example)
    if query["grade"]!="NO":
        raise ValueError("02 rear aperture exclusion disagrees with the lower-envelope reader")
    curve=reach_distance.cover(chart,(Q(-27,20),Q(-9,250),Q(-81,40)),
                               (Q(-27,20),Q(-3,100),Q(-39,20)),depth=26,boxes=1200)
    data=row["layers"]["RL"]
    root=context.parent/"stages/C08/atlas"
    old=gallery_stage.read_js_mesh(root/data["mesh"],data["key"])
    plane=Plane.create((1,0,0),Q(-27,20))
    measurement=wire_cut(triangle_cut(old,plane))
    if production:
        section02.figure(directory/"reach02_comparison.png",old,details)
    return {"case":row["case"],"physical_id":row["physical_id"],"task":REACH,
            "physical_section":details,"exact_counterexample":query,"line_cover":curve,
            "plane":{"axis":"x","offset":"-27/20"},"historical_wire_at_plane":measurement,
            "first_hold":"complete side and cap feature intersections and verified stitching of the clipped patches"}


def edge_csv(checked):
    result=StringIO(newline="")
    fields=("case","cohort","edge_id","physical_id","task","probe_t","tip","verified")
    out=csv.DictWriter(result,fields)
    out.writeheader()
    for row in checked:
        for probe in row["probes"]:
            out.writerow({**{k:row[k] for k in fields[:5]},"probe_t":probe["t"],
                          "tip":" ".join(probe["tip"]),"verified":probe["verified"]})
    return result.getvalue().encode()


def calculate(directory,context,production):
    roster=physical(context)
    engine=BoundaryEngine()
    typical=[typical_features(row) for case,row in roster.items() if case.endswith("typical90")]
    inspected=list(review_edges(context,roster,engine))
    narrow_count=Counter(row["case"] for row in inspected if row["cohort"]=="screened")
    prior=context.parent/"stages/C06/reach02-edges.json"
    baseline=records.read(prior)
    if baseline["point_open"] or baseline["reversals"]!=sum(row["cohort"]=="legacy" for row in inspected):
        raise ValueError("older reach-edge denominator mismatches its registered roster")
    local=local_section(directory,context,roster["02-typical90"],production)
    arm08=audit08(context,roster["08-narrow"],engine)
    details=[{"case":case,"physical_id":row["physical_id"],"task":REACH,"qualification":"partial",
              "whole_surface":"held","center_coverage":arm08["recovered_samples"] if case=="08-narrow" else None,
              "ordered_edge_counterexamples":(baseline["reversals"] if case=="02-typical90" else narrow_count[case]),
              "local_section":"reach_section_details.json" if case=="02-typical90" else None,
              "proof_scope":"full distance feature list, whole-layer patch verification open" if case.endswith("typical90")
                              else "directed point receipts, whole-layer joint-stop projection open"}
             for case,row in roster.items() if row["profile"] in ("typical90","narrow")]
    if len(details)!=20:
        raise ValueError("reach reconstruction must keep all twenty physical records")
    cell_covers=[]
    for case,row in roster.items():
        if row["profile"]=="narrow" or case=="02-typical90":
            depth=5 if case=="02-typical90" else 4
            cover=reach_cells.enclosure(row["physical"],row["profile"],depth=depth)
            cell_covers.append({"case":case,**cover})
    return typical,inspected,local,arm08,details,baseline,cell_covers


def signed_report(typical,inspected,details,baseline,cell_covers):
    return {"cases":details,"independent_older_midpoint_audit":{"searched":baseline["tested"],
        "reversals":baseline["reversals"],"mesh_inside_no":baseline["mesh_inside_no"],
        "mesh_outside_yes":baseline["mesh_outside_yes"],"scope":"historical frozen scan reported separately"},
        "new_registered_exact_rechecks":dict(Counter(r["cohort"] for r in inspected)),
        "admitted_distance_families":len(typical),"surface_promotions":0,
        "adaptive_enclosures":[{key:row[key] for key in ("case","physical_id","leaf_depth","counts","material_volume_enclosure_model3")}
                               for row in cell_covers]}


def produce(directory,context,upstream):
    typical,inspected,local,arm08,details,baseline,cell_covers=calculate(directory,context,True)
    for name,value in (("reach_meshes.json",signed_report(typical,inspected,details,baseline,cell_covers)),
                       ("reach_section_details.json",local),("arm08_volume.json",arm08),
                       ("geometry_assets.json",[])):
        records.write(directory/name,value)
    (directory/"reach_edges.csv").write_bytes(edge_csv(inspected))
    (directory/"reach_edge_proofs.jsonl").write_bytes(b"".join(records.encoded(row) for row in inspected))
    (directory/"reach_features.jsonl").write_bytes(b"".join(records.encoded(row) for row in typical))
    (directory/"reach_adaptive_cells.jsonl").write_bytes(b"".join(records.encoded(row) for row in cell_covers))


def read_stage(directory,context,upstream):
    typical,inspected,local,arm08,details,baseline,cell_covers=calculate(directory,context,False)
    for name,value in (("reach_meshes.json",signed_report(typical,inspected,details,baseline,cell_covers)),
                       ("reach_section_details.json",local),("arm08_volume.json",arm08),
                       ("geometry_assets.json",[])):
        if records.encoded(records.read(directory/name))!=records.encoded(value):
            raise ValueError(f"reach replay differs at {name}")
    for name,wanted in (("reach_features.jsonl",b"".join(records.encoded(row) for row in typical)),
                        ("reach_edge_proofs.jsonl",b"".join(records.encoded(row) for row in inspected)),
                        ("reach_edges.csv",edge_csv(inspected)),
                        ("reach_adaptive_cells.jsonl",b"".join(records.encoded(row) for row in cell_covers))):
        if (directory/name).read_bytes()!=wanted:
            raise ValueError(f"reach evidence detached at {name}")
    if not (directory/"reach02_comparison.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("verified local reach comparison image missing")
    return records.result("D06",[
        records.claim("verified-separate-reach-request-and-registered-edges","ACCEPT","independent-distance-and-directed-positional-evidence",
                      proof=("reach_features.jsonl","reach_edge_proofs.jsonl","reach_edges.csv")),
        records.claim("02-Typical90-local-rear-section","ACCEPT","verified-local-yaw-side-and-cap-minimum",
                      physical=local["physical_id"],proof=("reach_section_details.json","reach02_comparison.png")),
        records.claim("08-Narrow-recovered-lattice-and-same-wire-volume","ACCEPT",
                      "preserved-117-batches-and-recomputed-outward-and-cavity-shells",
                      physical=arm08["physical_id"],proof=("arm08_volume.json",)),
        records.claim("adaptive-reach-cell-enclosures","ACCEPT",
                      "entire-cell-distance-covers-and-strict-exclusions-with-open-remainder",
                      proof=("reach_adaptive_cells.jsonl","reach_meshes.json")),
        records.claim("reach-whole-layer-reconstruction","PARTIAL","clipped-reach-patches-and-narrow-stop-projection-unresolved",
                      proof=("reach_meshes.json",)),
    ],{"profiles":len(details),"registered_edge_rechecks":len(inspected),"recovered_08":arm08["recovered_samples"],
       "older_edge_screen_denominator":baseline["tested"],"enclosed_profiles":len(cell_covers)})
