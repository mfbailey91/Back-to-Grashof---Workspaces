#!/usr/bin/env python3
"""Reopen stock proof trees and refine two nested, one-stop URU transitions."""
from __future__ import annotations

import argparse
import gzip
import json
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f._predicate_math import trig
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.cover import center_ray
from grashof_workspace.pointing_families.uru_02f3.directions import heading, patch_conditions, verify_heading
from grashof_workspace.pointing_families.uru_02f3.evidence import verify_effective
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, full_pointing, verify_full
from grashof_workspace.pointing_families.uru_02f3.rays import parse_ray
from serve_uru_02f4 import AtlasPointwise


RAY = [-1, 0, 0]


def request(pin):
    return {key: deepcopy(pin[key]) for key in ("abc", "p", "stops")}


def change_stop(raw, joint, stop):
    result = deepcopy(raw)
    result["stops"][joint - 1] = [str(-stop), str(stop)]
    return result


def make_probe(engine, raw, *, stop=None, level=None):
    _, q = engine.problem(raw, False)
    point, _ = engine.point(raw, False)
    base = point["base_full"]
    sphere = point["effective_full"]
    if not (verify_full(q, base) and verify_effective(q, sphere)):
        raise ValueError(f"unreopened full proof: {q.identity}")
    ray = heading(q, RAY)
    if not verify_heading(q, RAY, ray):
        raise ValueError(f"unreopened fixed ray: {q.identity}")
    stock = sphere["strict_status"]
    fixed = ray["strict_status"]
    if "CONFLICT" in (stock, fixed) or stock == "YES" and fixed == "NO":
        raise ValueError(f"conflicting sphere and fixed-ray receipts: {q.identity}")
    grade = "NO" if fixed == "NO" else stock
    blocker = None
    if grade == "NO":
        missing = RAY if fixed == "NO" else sphere["missing_ray"]
        if missing is None:
            raise ValueError(f"this bracket requires an explicit verified missing ray: {q.identity}")
        blocker = ray if fixed == "NO" else heading(q, missing)
        if not verify_heading(q, missing, blocker) or blocker["strict_status"] != "NO":
            raise ValueError(f"unreopened blocker: {q.identity}")
    if grade == "YES" and (fixed != "YES" or ray["witness"] is None):
        raise ValueError(f"successful endpoint lacks the formerly blocked ray's pose: {q.identity}")
    summary = {"stop": None if stop is None else str(stop), "level":level, "physical_id":q.identity,
               "sphere_grade":stock, "bracket_grade":grade, "base_method":base["method"],
               "effective_method":sphere["method"], "sphere_calculation_id":sphere["calculation_id"],
               "base_receipt_sha256":digest(base), "sphere_receipt_sha256":digest(sphere),
               "fixed_ray_grade":fixed, "fixed_ray_receipt_sha256":digest(ray),
               "fixed_ray_pose":ray["witness"], "blocker_receipt_sha256":None if blocker is None else digest(blocker)}
    return summary, {"physical":raw, "sphere":sphere, "ray":ray, "blocker":blocker}


def angle_enclosure(cosine):
    lo, hi = Fraction(0), Fraction(180)
    for _ in range(45):
        middle = (lo + hi) / 2
        bound, _ = trig(middle, True)
        if bound.lo > cosine:
            lo = middle
        elif bound.hi < cosine:
            hi = middle
        else:
            break
    return lo, hi


def fixed_ray_limit(raw, joint, lower, upper):
    a, b, c = map(Fraction, raw["abc"])
    x, y, z = map(Fraction, raw["p"])
    if y or z or not x or not x+c:
        raise ValueError("the exact axial derivation requires a nonzero axial wrist center")
    s = abs(x+c)
    elbow_cos = (s*s-a*a-b*b)/(2*a*b)
    if not -1 < elbow_cos < 1:
        raise ValueError("the exact axial derivation requires regular paired elbows")
    gamma = (s*s+a*a-b*b)/(2*a*s)
    beta = (s*s+b*b-a*a)/(2*b*s)
    admitted_yaw = 1 if x+c > 0 else -1
    alternate = [branch for branch in lower["ray"]["certificate"]["branches"]
                 if branch["bearing_sign"] == -admitted_yaw]
    if any(branch["excluded"] != [1] for branch in alternate) or not alternate:
        raise AssertionError("the alternate axial yaw must fail Q1")
    branches = upper["ray"]["certificate"]["branches"]
    for elbow in (-1,1):
        forms = {row["wrist_form"]:row["checks"] for row in branches if row["bearing_sign"] == admitted_yaw
                 and row.get("elbow_sign")==elbow}
        if forms.get(-1) != [True]*5 or forms.get(1) != [True,True,True,False,True]:
            raise AssertionError("both elbows must admit the 0° Q4 form and exclude its 180° alternative")
    proof = {
        "kind":"exact-fixed-ray-contact",
        "ray":RAY, "wrist_center":[str(x+c),"0","0"], "wrist_radius":str(s),
        "cos_elbow_magnitude":str(elbow_cos), "cos_shoulder_offset":str(gamma),
        "cos_forearm_offset":str(beta), "allowed_yaw_degrees":"0", "excluded_yaw_degrees":["-180","180"],
        "elbow_signs":[-1,1],
        "wrist_positive_form":{"q4_degrees":["-180","180"],"blocked_by":"Q4"},
        "wrist_negative_form":{"q4_degrees":"0","feasible_at_contact":True},
        "singularities":"Nonzero wrist center and transverse local wrist component. Elbow sine is nonzero.",
        "combined_grade_below":"NO. The fixed ray is excluded.",
        "combined_grade_at_contact":"The fixed ray is legal. The full sphere still requires a separate proof.",
        "lifting":"Every centered stop in this bracket is narrower than one turn. No extra source lift is admitted.",
        "shoulder_geometry":"Let e=±acos(cos_elbow_magnitude). For planar wrist coordinate w_x and z=0, "
                            "the shoulder bearing is w_x(a+b cos e,-b sin e).",
        "forearm_geometry":"The forearm cosine against the wrist-center ray is cos_forearm_offset. "
                           "For -X the local Y component vanishes. The positive wrist form requires Q4=180°, "
                           "and the negative form has Q4=0° with cos Q5 equal to the local X component."
    }
    if joint == 5 and admitted_yaw == 1 and beta > 0:
        cosine = -beta
        proof.update(active_joint="Q5", derivation="The local X component is -cos_forearm_offset. "
                     "Both signed elbows therefore require the same |Q5|.")
    elif joint == 2 and admitted_yaw == -1 and gamma > 0 and beta < 0:
        cosine = -gamma
        proof.update(active_joint="Q2", derivation="The selected yaw has negative planar reach. "
                     "Both elbow signs require |Q2|=180°-acos(cos_shoulder_offset). "
                     "At this contact the Q4=0° form has cos Q5=cos_forearm_offset and remains within Q5.")
        q5 = Fraction(raw["stops"][4][1])
        if not trig(q5, True)[0].hi < beta:
            raise AssertionError("Q5 feasibility must be proved at the exact Q2 contact")
    else:
        raise ValueError("axial stop proof is limited to the two experimental profiles")
    lo, hi = angle_enclosure(cosine)
    proof.update(symbolic_first_legal_degrees=f"acos({cosine}) in degrees",
                 contact_bearing_cosine=str(cosine),
                 directed_enclosure_degrees=[str(lo),str(hi)],
                 approximate_degrees=float((lo+hi)/2), closure="inclusive")
    return proof


def bracket(engine, base, upper, joint, max_levels):
    first, last = (Fraction(raw["stops"][joint-1][1]) for raw in (base, upper))
    if change_stop(base, joint, last) != change_stop(upper, joint, last):
        raise ValueError(f"Q{joint} endpoints differ in more than the single stop")
    rows, packets = {}, {}
    def probe(value, level):
        if value not in rows:
            rows[value], packets[value] = make_probe(engine,change_stop(base,joint,value),stop=value,level=level)
        return rows[value]["bracket_grade"]
    if probe(first,0) != "NO" or probe(last,0) != "YES":
        raise ValueError(f"Q{joint} endpoint receipts do not bracket the transition")
    lo,hi = first,last
    for level in range(1,max_levels+1):
        denominator=2**level
        for numerator in range(1,denominator,2):
            at=first+(last-first)*Fraction(numerator,denominator)
            if not lo < at < hi:
                continue
            grade=probe(at,level)
            if grade=="YES":
                hi=at
            elif grade=="NO":
                lo=at
    yes=[value for value, row in rows.items() if row["bracket_grade"] == "YES"]
    no=[value for value, row in rows.items() if row["bracket_grade"] == "NO"]
    if min(yes) <= max(no) or (lo,hi)!=(max(no),min(yes)):
        raise AssertionError("the checked ordering contradicts nested physical feasible sets")
    exact = fixed_ray_limit(base,joint,packets[lo],packets[hi])
    exact_lo,exact_hi = map(Fraction,exact["directed_enclosure_degrees"])
    proved_lo=max(lo,exact_lo)
    if hi < exact_hi:
        raise AssertionError("complete sphere conflicts with its exact fixed-ray requirement")
    return {
        "joint":f"Q{joint}","max_dyadic_levels":max_levels,
        "points":list(rows.values()), "certified_endpoint_bracket_degrees":[str(lo),str(hi)],
        "endpoint_width_degrees":str(hi-lo), "target_width_degrees":"1/4",
        "within_target_width":hi-lo <= Fraction(1,4),
        "narrowest_proved_outer_bracket_degrees":[str(proved_lo),str(hi)],
        "narrowest_proved_width_degrees":str(hi-proved_lo),
        "fixed_ray_contact":exact,
        "gap_from_fixed_ray_to_verified_sphere_degrees":[str(hi-exact_hi),str(hi-exact_lo)],
        "unresolved":"No monotone inference comes from OPEN. The fixed-ray contact and first proved full sphere are distinct."
    }, {"selected_stops":{str(value):packet for value,packet in packets.items()}}


def unresolved_ray(q, cover):
    """Use unresolved closed cube cells only to propose exact rays."""
    candidates = []
    for cell in cover["leaves"]:
        if cell["state"] != "OPEN":
            continue
        center = center_ray(cell["face"], cell["path"])
        for guess in (center, [center[0],center[1],"0"]):
            if guess in candidates:
                continue
            candidates.append(guess)
            if patch_conditions(q,parse_ray(guess)[1])["kind"] != "EXCLUDED":
                continue
            proof = heading(q,guess)
            if proof["strict_status"] != "NO" or not verify_heading(q,guess,proof):
                raise AssertionError("a proposed ray failed independent all-branch replay")
            return guess, proof, candidates
    return None, None, candidates


def supplemental_q5(engine, stock, packets):
    """Use a separate depth budget at the same dyadic stop values."""
    policy = FullPolicy(cells=384,depth=9,auto_refine=False)
    selected = {}
    rows = []
    lo,hi = map(Fraction,stock["certified_endpoint_bracket_degrees"])
    for stop,packet in sorted(packets.items(),key=lambda pair:Fraction(pair[0])):
        if packet["sphere"]["strict_status"] != "OPEN":
            continue
        _,q = engine.problem(packet["physical"],False)
        proof = full_pointing(q,policy)
        if not verify_full(q,proof):
            raise ValueError("supplemental whole-sphere receipt did not reopen")
        cover = proof["certificate"]
        guess, blocker, candidates = ((None,None,[]) if proof["strict_status"] != "OPEN"
                                      else unresolved_ray(q,cover))
        missing = proof["missing_ray"] if proof["strict_status"]=="NO" else guess
        if missing is not None and blocker is None:
            blocker = heading(q,missing)
            if blocker["strict_status"]!="NO" or not verify_heading(q,missing,blocker):
                raise AssertionError("the supplemental exclusion has no checked all-branch ray")
        current = "NO" if blocker is not None else proof["strict_status"]
        if current == "YES":
            if packet["ray"]["strict_status"] != "YES" or packet["ray"]["witness"] is None:
                raise AssertionError("supplemental success lacked a checked −X display pose")
            hi=min(hi,Fraction(stop))
        if current == "NO":
            lo=max(lo,Fraction(stop))
        rows.append({"stop":stop,"sphere_grade":proof["strict_status"],"bracket_grade":current,
                     "policy":proof["policy"],"visited":cover.get("visited"),"unresolved":cover.get("unresolved"),
                     "unvisited":cover.get("unvisited"),"physical_id":q.identity,
                     "fixed_ray_grade":packet["ray"]["strict_status"],
                     "fixed_ray_receipt_sha256":digest(packet["ray"]),
                     "sphere_receipt_sha256":digest(proof),"blocked_ray":missing,
                     "blocker_receipt_sha256":None if blocker is None else digest(blocker)})
        selected[stop]={"full":proof,"blocker":blocker,"proposed_rays":candidates,
                        "physical":packet["physical"],"fixed_ray":packet["ray"]}
    if lo >= hi:
        raise AssertionError("a deeper verified exclusion contradicts a wider verified sphere")
    exact=stock["fixed_ray_contact"]
    exact_lo,exact_hi=map(Fraction,exact["directed_enclosure_degrees"])
    return {
        "points":rows,
        "method":"A separately budgeted proof replay and exact probes proposed by open cells of that cover. "
                 "No added stop values or replacement of the stock pipeline.",
        "certified_endpoint_bracket_degrees":[str(lo),str(hi)], "endpoint_width_degrees":str(hi-lo),
        "target_width_degrees":"1/4", "within_target_width":hi-lo<=Fraction(1,4),
        "gap_from_fixed_ray_to_verified_sphere_degrees":[str(hi-exact_hi),str(hi-exact_lo)],
        "excluded_after_fixed_ray_contact":lo>exact_hi,
    },selected


def plot_bracket(result, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax=plt.subplots(figsize=(9,3.4),layout="constrained")
    lo,hi=map(lambda v:float(Fraction(v)),result["certified_endpoint_bracket_degrees"])
    exact=result["fixed_ray_contact"]["approximate_degrees"]
    ax.axvspan(lo,hi,color="#e7b554",alpha=.21,label="Certified endpoint bracket")
    ax.axvline(exact,color="#0c566e",linestyle="--",linewidth=1.8,label="Exact first legal −X")
    if "supplemental" in result:
        inner_lo,inner_hi=map(lambda v:float(Fraction(v)),result["supplemental"]["certified_endpoint_bracket_degrees"])
        ax.axvspan(inner_lo,inner_hi,color="#4988b5",alpha=.25,label="Supplemental bracket")
        ax.scatter([inner_lo,inner_hi],[-1,1],facecolors="none",edgecolors="#0c566e",
                   marker="s",s=62,zorder=4)
    grades={"NO":(-1,"#b64c38","x"),"OPEN":(0,"#5f6675","o"),"YES":(1,"#227653","D")}
    for grade,(y,color,marker) in grades.items():
        values=[float(Fraction(row["stop"])) for row in result["points"] if row["bracket_grade"]==grade]
        ax.scatter(values,[y]*len(values),label=grade,color=color,marker=marker,s=45,zorder=3)
    ax.set(xlabel=f'{result["joint"]} symmetric stop half-range (degrees)',
           yticks=[-1,0,1],yticklabels=["Excluded","Unresolved","Full sphere"],ylim=(-1.35,1.4))
    ax.grid(axis="y",alpha=.2)
    ax.legend(loc="upper left",bbox_to_anchor=(0,1.25),ncols=6,frameon=False,fontsize=7.7)
    fig.savefig(out,dpi=180)
    plt.close(fig)


def reopen_bank(path, pins, engine):
    report=json.loads((path/"transitions.json").read_bytes())
    with gzip.open(path/"transition-receipts.json.gz","rb") as stream:
        receipts=json.load(stream)
    if report["receipt_bank_sha256"] != digest(receipts):
        raise ValueError("transition receipt bank changed")
    if report["physical_contract_sha256"] != digest(list(pins.items())):
        raise ValueError("transition input roster changed")
    def reopen(q, ray, sphere, blocker):
        if not (verify_full(q,sphere["base"]) and verify_effective(q,sphere)
                and verify_heading(q,RAY,ray)):
            raise ValueError("a saved whole-sphere or selected-ray proof failed replay")
        if blocker is not None and (blocker["strict_status"]!="NO"
                                    or not verify_heading(q,blocker["requested"],blocker)):
            raise ValueError("a saved blocking ray failed all-branch replay")
    for joint in (5,2):
        key=f"Q{joint}"
        data=report[key]
        saved=receipts[key]["selected_stops"]
        baseline=pins[data["pin_endpoints"][0]]
        yes,no=[],[]
        if set(saved)!={row["stop"] for row in data["points"]}:
            raise ValueError("saved stop roster changed")
        for row in data["points"]:
            stop=row["stop"]
            physical=change_stop(baseline,joint,Fraction(stop))
            _,q=engine.problem(physical,False)
            packet=saved[stop]
            if (physical!=packet["physical"] or q.identity!=row["physical_id"]
                    or digest(packet["sphere"])!=row["sphere_receipt_sha256"]
                    or digest(packet["ray"])!=row["fixed_ray_receipt_sha256"]):
                raise ValueError("saved stop, physical identity or proof reference changed")
            sphere,ray,blocker=(packet[field] for field in ("sphere","ray","blocker"))
            reopen(q,ray,sphere,blocker)
            actual="NO" if blocker is not None else sphere["strict_status"]
            if actual!=row["bracket_grade"] or ray["strict_status"]!=row["fixed_ray_grade"]:
                raise ValueError("saved whole-sphere or fixed-ray grade changed")
            if actual=="NO":
                no.append(Fraction(stop))
            elif actual=="YES":
                yes.append(Fraction(stop))
        lo,hi=max(no),min(yes)
        if list(map(str,(lo,hi)))!=data["certified_endpoint_bracket_degrees"] or lo>=hi:
            raise ValueError("saved endpoint bracket did not reopen")
        if fixed_ray_limit(baseline,joint,saved[str(lo)],saved[str(hi)])!=data["fixed_ray_contact"]:
            raise ValueError("saved exact minus-X threshold changed")
        if joint!=5:
            continue
        for row in data["supplemental"]["points"]:
            stop=row["stop"]
            packet=receipts[key]["supplemental"][stop]
            _,q=engine.problem(change_stop(baseline,joint,Fraction(stop)),False)
            proof,blocker=packet["full"],packet["blocker"]
            if (packet["physical"]!=saved[stop]["physical"] or q.identity!=row["physical_id"]
                    or digest(proof)!=row["sphere_receipt_sha256"]
                    or digest(packet["fixed_ray"])!=row["fixed_ray_receipt_sha256"]
                    or not verify_full(q,proof) or not verify_heading(q,RAY,packet["fixed_ray"])):
                raise ValueError("saved supplemental physical request or proof did not reopen")
            if blocker is not None and (blocker["strict_status"]!="NO"
                                        or not verify_heading(q,blocker["requested"],blocker)):
                raise ValueError("saved supplemental all-branch exclusion failed replay")
            actual="NO" if blocker is not None else proof["strict_status"]
            if actual!=row["bracket_grade"]:
                raise ValueError("saved supplemental grade changed")
            if actual=="NO":
                no.append(Fraction(stop))
            elif actual=="YES":
                yes.append(Fraction(stop))
        if list(map(str,(max(no),min(yes))))!=data["supplemental"]["certified_endpoint_bracket_degrees"]:
            raise ValueError("saved supplemental bracket did not reopen")
    control=receipts["Q4_only_negative_control"]
    _,q=engine.problem(pins["A05"],False)
    if control["physical"]!=pins["A05"] or control["blocker"] is None:
        raise ValueError("the Q4-only control changed")
    reopen(q,control["ray"],control["sphere"],control["blocker"])
    print("Reopened stock and supplemental Q5, stock Q2, and the Q4-only negative control.",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pins",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--levels",type=int,choices=range(1,7),default=6)
    parser.add_argument("--verify",action="store_true",help="reopen saved receipts without solving")
    args=parser.parse_args()
    pins={row["id"]:request(row) for row in json.loads(args.pins.read_bytes())}
    engine=AtlasPointwise()
    if args.verify:
        reopen_bank(args.output,pins,engine)
        return
    args.output.mkdir(parents=True,exist_ok=False)
    report={"schema":"uru.02f5.stop-transitions.v1","solver":"02F.4 stock Pointwise fallback",
            "physical_contract_sha256":digest(list(pins.items()))}
    receipts={}
    for joint, first,last in ((5,"A04","A06"),(2,"A02","A03")):
        key=f"Q{joint}"
        current,raw=bracket(engine,pins[first],pins[last],joint,args.levels)
        current["pin_endpoints"]=[first,last]
        report[key]=current
        receipts[key]=raw
        print(key,current["certified_endpoint_bracket_degrees"],current["endpoint_width_degrees"],
              current["fixed_ray_contact"]["approximate_degrees"],len(current["points"]),flush=True)
    extra, supplemental=supplemental_q5(engine,report["Q5"],receipts["Q5"]["selected_stops"])
    report["Q5"]["supplemental"]=extra
    receipts["Q5"]["supplemental"]=supplemental
    print("Q5 supplemental",extra["certified_endpoint_bracket_degrees"],extra["endpoint_width_degrees"],flush=True)
    result, raw=make_probe(engine,pins["A05"])
    if result["bracket_grade"]!="NO" or result["fixed_ray_grade"]!="NO":
        raise AssertionError("Q4-only control has unexpectedly lost its obstruction")
    if change_stop(pins["A04"],4,175) != change_stop(pins["A05"],4,175):
        raise AssertionError("A05 changed another physical control")
    report["Q4_only_negative_control"]={"pin":"A05",**result}
    receipts["Q4_only_negative_control"]=raw
    with (args.output/"transition-receipts.json.gz").open("xb") as file:
        with gzip.GzipFile(filename="",mode="wb",fileobj=file,mtime=0) as zipped:
            zipped.write(encoded(receipts))
    report["receipt_bank_sha256"]=digest(receipts)
    (args.output/"transitions.json").write_bytes(encoded(report))
    for joint in ("Q5","Q2"):
        plot_bracket(report[joint],args.output/f"{joint.lower()}-transition.png")


if __name__=="__main__":
    main()
