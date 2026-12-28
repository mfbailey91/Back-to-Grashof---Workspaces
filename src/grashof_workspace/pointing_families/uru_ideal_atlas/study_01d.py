"""Exact reference comparisons and physical replay for the 01D release."""

from __future__ import annotations

import math
import random
from collections import Counter
from fractions import Fraction
from itertools import product
from typing import Any

import numpy as np

from .atlas import angle_image, lift, motion_labels, tool_label
from .circular import AngularPrecisionError
from .model import Query
from .motion import Path, replay
from .pitch_connectivity import classify_pitch_connectivity
from .pitch_sweep import pitch_sweep
from .yaw_turn import classify_yaw_turn


def sign(x: Fraction) -> int:
    return int(x > 0) - int(x < 0)


def radical_sign(constant: Fraction, coefficient: Fraction, radicand: Fraction) -> int:
    """Compare a rational plus one rational multiple of a nonnegative radical."""
    left, right = sign(constant), sign(coefficient) if radicand else 0
    if left == right or not left or not right:
        return left or right
    return left * sign(constant**2 - coefficient**2 * radicand)


def independent_pitch_tests(query: Query) -> dict[str, Any]:
    """Use exact roots and their interval topology, independently of maximization."""
    a, b, c = query.exact_lengths
    rr, zz = query.r2_exact, query.z2_exact
    radius = rr + zz
    delta = c*c - radius
    difference = a*a - b*b
    k = (difference - delta)/2
    d = abs(k)
    rcoeff = 2*a*d
    constant = b*b*delta-d*d

    def fits(ground: Fraction, terminal: Fraction) -> bool:
        return terminal >= 0 and radical_sign(
            b*b*terminal - d*d - a*a*ground, -rcoeff, ground,
        ) >= 0

    def qsign(g2: Fraction) -> int:
        return radical_sign(constant - difference*g2, rcoeff, g2)

    ell2 = c*c-rr
    # If D <= a sqrt(zz), the other term is nonnegative. Otherwise
    # square D-a sqrt(zz), retaining the sign of the remaining radical.
    yaw = ell2 >= 0 and (
        d*d <= a*a*zz or radical_sign(b*b*ell2-d*d-a*a*zz, rcoeff, zz) >= 0
    )
    if difference:
        half_discriminant = b*abs(difference+delta)/2
        all_roots = sorted({(a*d-half_discriminant)/difference,
                            (a*d+half_discriminant)/difference})
    elif rcoeff:
        all_roots = [-constant/rcoeff]
    else:
        all_roots = []
    roots = [g for g in all_roots if g >= 0 and zz <= g*g <= radius]
    ends = [qsign(zz), qsign(radius)]
    touches = bool(roots) or max(ends) >= 0
    vertex = a*d/difference if difference > 0 else None
    maximum_sign = max(ends)
    if vertex is not None and zz <= vertex*vertex <= radius:
        maximum_sign = max(maximum_sign, sign(-difference*vertex**2+rcoeff*vertex+constant))

    def margin(ground: Fraction, terminal: Fraction) -> float | None:
        if terminal < 0:
            return None
        return float(b)*math.sqrt(float(terminal))-float(d)-float(a)*math.sqrt(float(ground))

    return {
        "M": fits(radius, c*c), "T": fits(zz, ell2), "Y": yaw,
        "V": fits(zz, c*c), "K": str(k), "endpoint_signs": ends,
        "max_sign": maximum_sign, "contact_possible": touches,
        "contact_roots": list(map(str, roots)),
        "quadratic": {
            "coefficients": list(map(float, (-difference, rcoeff, constant))),
            "coefficients_exact": list(map(str, (-difference, rcoeff, constant))),
            "interval": [math.sqrt(float(zz)), math.sqrt(float(radius))],
            "interval_squared": [str(zz), str(radius)],
            "max_value": max(
                -float(difference)*g*g+float(rcoeff)*g+float(constant)
                for g in (
                    math.sqrt(float(zz)), math.sqrt(float(radius)),
                    *([float(vertex)] if vertex is not None and zz <= vertex*vertex <= radius else []),
                )
            ),
            "roots": [float(g) for g in roots],
        },
        "margins": {
            "M": margin(radius,c*c), "T": margin(zz,ell2), "V": margin(zz,c*c),
            "Y": float(a)*math.sqrt(float(zz))+float(b)*math.sqrt(float(ell2))-float(d)
            if ell2 >= 0 else None,
        },
    }


def query_from(case: dict[str, Any]) -> Query:
    if "exact_lengths" in case:
        lengths = tuple(case["exact_lengths"])
        semantics = case["target_semantics"]
        if semantics["kind"] == "radius_elevation":
            return Query.from_elevation(lengths, semantics["radius"],
                                        int(semantics["elevation_deg"]), semantics["azimuth_rad"])
        return Query(lengths, tuple(case["exact_target"]))
    lengths = tuple(case["abc"])
    if "radial" in case:
        radius, elevation = case["radial"]
        return Query.from_elevation(lengths, radius, elevation, case.get("azimuth", 0.))
    if "radius" in case:
        return Query.from_elevation(lengths, case["radius"], case["elevation_deg"])
    return Query(lengths, tuple(case["target"] if "target" in case else case["p"]))


def stress_cases(seed: int) -> list[dict[str, Any]]:
    """144 deterministic rational queries, in 24 fixed-size geometry families."""
    rng = random.Random(seed)
    controls = [
        (2,1,5,4,2), (5,4,6,6,3), (4,3,5,5,2), (5,6,4,3,4),
        (7,7,7,7,1), (9,8,10,9,6), (1,1,"3/2","6/5",1), (2,1,4,3,2),
        (1,"3/2","4/5",2,"1/10"), (3,2,4,4,3), (1,1,0,1,1), (2,1,4,0,0),
    ]
    candidates = [tuple(Fraction(rng.randint(1,50),rng.randint(3,19)) for _ in range(5))
                  for _ in range(12)]
    eps = Fraction(1, 10**8)
    rows = []
    for i, (a,b,c,r,z) in enumerate((*controls, *candidates), 1):
        a,b,c,r,z = (Fraction(str(value)) for value in (a,b,c,r,z))
        factor = Fraction(1, 1000) if i % 2 else Fraction(1000)
        variants = (
            ((a,b,c),(r,0,z)), ((a,b,c),(r,0,z-eps)), ((a,b,c),(r,0,z+eps)),
            ((a,b,c),(3*r/5,4*r/5,z)), ((a,b,c),(r,0,-z)),
            ((factor*a,factor*b,factor*c),(factor*r,0,factor*z)),
        )
        for j,(abc,p) in enumerate(variants):
            rows.append({"id": f"R{i:02}-{j}", "abc": list(map(str,abc)), "target": list(map(str,p))})
    return rows


def observed_image(query: Query, joint: int) -> str:
    try:
        return angle_image(query, joint).kind
    except AngularPrecisionError:
        return "OPEN"


def separator_witnesses(query: Query) -> list[dict[str, Any]]:
    """For separated inverse-cosine sheets use pitches zero and pi."""
    witnesses=[]
    for pitch in (0., math.pi):
        poses=lift(query,2,pitch)
        if not poses:
            witnesses.append({"pitch":pitch,"status":"OPEN"})
            continue
        p=poses[0]
        h=query.r*math.cos(p.angles[0]-(query.theta or 0.))
        sheet=math.sin(p.angles[1]-math.atan2(-query.z,h))
        witnesses.append({"pitch":pitch,"angles":p.angles,"branch":p.branch,
                          "sheet_sign":1 if sheet>0 else -1 if sheet<0 else 0,
                          "status":"VERIFIED"})
    return witnesses


def pitch_record(query: Query, *, witnesses: bool = False) -> dict[str, Any]:
    value = classify_pitch_connectivity(query)
    exact = independent_pitch_tests(query)
    g2 = value.contact_squared
    exact["quadratic"].update(contact=math.sqrt(float(g2)) if g2 is not None else None,
                              contact_squared=str(g2) if g2 is not None else None)
    category = {
        "closed":"CLOSED","incomplete":"INCOMPLETE","empty":"NOT_APPLICABLE",
        "sweep-only":"OPEN_SWEEP_ONLY","separated":"NO_COMPONENT","open":"OPEN",
    }[value.category]
    image_answer = "YES" if value.full_image else "NO" if query.reachable else "NOT_APPLICABLE"
    yaw = classify_yaw_turn(query).status
    mismatch = yaw in {"YES","NO"} and (yaw=="YES") != exact["Y"]
    result = {
        "category": category, "status": category, "component_full": value.component_full,
        "closed_turn": value.closed_turn, "full_image": image_answer,
        "separator": value.separator, "reason": str(getattr(value,"reason",value.separator or category)),
        "proof": value.proof,
        "yaw_test_disagreement": mismatch,
        "quadratic_disagreement": value.q_max_sign != exact["max_sign"]
        or list(value.q_endpoint_signs) != exact["endpoint_signs"]
        or list(map(str,value.contact_roots)) != exact["contact_roots"],
        "independent_tests": exact,
        "quadratic": exact["quadratic"],
        **{key:{"status":"YES" if exact[key] else "NO","passes":exact[key],
                "margin":exact["margins"][key]} for key in ("M","T","Y","V")},
    }
    if witnesses and value.separator=="pitch-sheet":
        result["separator_witnesses"] = separator_witnesses(query)
    if value.separator=="yaw-sign":
        k_sign = 1 if Fraction(exact["K"])>=0 else -1
        result["yaw_strip_certificate"]={
            "proof":"Fixed sign of H and one excluded pitch per strip",
            "excluded_pitch":[{"sign_H":eps,"pitch_rad":math.atan2(k_sign*query.z,-k_sign*eps*query.r)}
                              for eps in (-1,1)],
            "transverse_clearance":exact["margins"]["Y"],
            "aligned_clearance":exact["margins"]["M"],
        }
    return result


def rotation_product(lengths: tuple[float,float,float], q: np.ndarray) -> tuple[np.ndarray,np.ndarray]:
    """Vectorized physical product from home axes, separate from the source and inverses."""
    basis = np.broadcast_to(np.eye(3), (len(q),3,3)).copy()
    point = np.zeros((len(q),3))
    for i,axis in enumerate((2,1,1,2,1)):
        j,k=(axis+1)%3,(axis+2)%3
        x,y=basis[:,:,j].copy(),basis[:,:,k].copy()
        co,si=np.cos(q[:,i,None]),np.sin(q[:,i,None])
        basis[:,:,j],basis[:,:,k] = co*x+si*y, co*y-si*x
        if i in (1,2,4):
            point += lengths[{1:0,2:1,4:2}[i]]*basis[:,:,0]
        if i==2:
            diagonal=np.linalg.norm(point,axis=1)
    return point, diagonal


def physical_receipt(query: Query, path: Path | None, joint: int, *,
                     steps: int = 360, keep_samples: bool = False,
                     diagonal: float | None = None) -> dict[str, Any]:
    if path is None:
        return {"status":"OPEN","joint":joint,"reason":"No continuous construction available"}
    try:
        status = replay(query,path,steps,keep_samples=keep_samples,check_rank=keep_samples,
                        audit_samples=True)
    except (ValueError,ArithmeticError) as exc:
        return {"status":"OPEN","joint":joint,"proof":path.proof,"reason":str(exc)}
    if status["status"]!="VERIFIED":
        return status
    angles=np.asarray(status.pop("audit_angles"),dtype=float)
    parameters=status.pop("audit_parameters")
    points, actual_diagonal = rotation_product(query.lengths,angles)
    residual = float((np.linalg.norm(points-query.target,axis=1)/query.scale).max())
    diag_error = float(np.max(np.abs(actual_diagonal/query.scale-diagonal))) if diagonal is not None else None
    increment=float(np.max(np.abs(np.diff(angles,axis=0))))
    net=float(angles[-1,joint-1]-angles[0,joint-1])
    min_increment=float(np.min(np.diff(angles[:,joint-1])))
    wrapped_driven_error=max(abs(math.remainder(
        row[joint-1]-path.at(t)[joint-1],math.tau,
    )) for t,row in zip(parameters,angles,strict=True))
    status.update(independent_rotation_error=residual,diagonal_error=diag_error,
                  max_increment_rad=increment,minimum_driven_increment_rad=min_increment,
                  driven_error_rad=wrapped_driven_error,driven_displacement_rad=net,
                  rank_scope="Analytic if proof attached. Otherwise sampled where available.",
                  replay_scope="Independent rotations and ordered source FK at every retained parameter.")
    if (residual>1e-10 or wrapped_driven_error>1e-10 or abs(net-math.tau)>1e-9
            or min_increment < -1e-10 or increment>.35
            or (diag_error is not None and diag_error>1e-10)):
        status.update(status="OPEN",reason="Independent position, branch or path criteria failed")
    if not keep_samples:
        status.pop("samples",None)
        status.pop("observed_singular_samples",None)
    return status


def status_arrays(query: Query) -> dict[str, Any]:
    labels = [tool_label(query), *(observed_image(query,i) for i in range(1,6))]
    motions = [motion_labels(query,i,labels[i]) for i in range(1,6)]
    pitch = pitch_record(query)
    component = ["NOT_APPLICABLE",*(p["component_full"] for p in motions)]
    winding = ["NOT_APPLICABLE",*(p["nonzero_winding"] for p in motions)]
    monotone = ["NOT_APPLICABLE",*(p["monotone_turn"] for p in motions)]
    regular = ["NOT_APPLICABLE",*(p.get("regular_turn",p["regular"]) for p in motions)]
    component[2] = pitch["component_full"]
    winding[2] = monotone[2] = pitch["closed_turn"]
    tests=pitch["independent_tests"]
    return {"labels":labels,"component":component,"motion":winding,"winding":winding,
            "monotone":monotone,"regular":regular,"sweep":monotone.copy(),"pitch":pitch["category"],
            "routes":{"M":tests["M"],"T":tests["T"]}}


def projected_challenge(query: Query) -> dict[str,Any]:
    """Challenge with direct circle/triangle intervals at reproducible yaw samples."""
    yaw=np.linspace(-math.pi,math.pi,257)
    h=query.r*np.cos(yaw)
    j=query.r*np.sin(yaw)
    ground=np.hypot(h,query.z)
    real=query.c**2-j*j>=-1e-14
    projected=np.sqrt(np.maximum(0.,query.c**2-j*j))
    low=np.maximum(abs(query.a-query.b),abs(ground-projected))
    high=np.minimum(query.a+query.b,ground+projected)
    fixed_yaw_gap=low-high
    # A rotated link tip traces a circle about the projected ground.
    near,far=np.abs(ground-query.a),ground+query.a
    missing=np.maximum(np.abs(query.b-projected)-near,far-query.b-projected)
    return {"yaw_samples":len(yaw),
            "excluded_slices":int(np.count_nonzero(~real | (fixed_yaw_gap>1e-10))),
            "strict_fixed_pitch_circle_slices":int(np.count_nonzero(real & (missing<-1e-10))),
            "scope":"Sampled direct triangle comparisons only"}


def classify_challenge(row: dict[str,Any]) -> dict[str,Any]:
    query=query_from(row)
    evidence=pitch_record(query,witnesses=True)
    result={"id":row["id"],"query_id":query.identity,
            "input":{k:v for k,v in row.items() if k in ("abc","target","p","radial","azimuth","radius","elevation_deg")},
            "evidence":evidence,"yaw_kind":observed_image(query,1),"replay":None}
    result["projected_challenge"]=projected_challenge(query)
    if evidence["category"]=="OPEN_SWEEP_ONLY":
        try:
            result["replay"]=physical_receipt(query,pitch_sweep(query),2)
        except (ValueError,ArithmeticError) as exc:
            result["replay"]={"status":"OPEN","reason":str(exc)}
    return result


def challenge_summary(rows: list[dict[str,Any]]) -> dict[str,Any]:
    return {
        "categories":dict(Counter(row["evidence"]["category"] for row in rows)),
        "replay":dict(Counter(row["replay"]["status"] for row in rows if row["replay"])),
        "yaw_disagreements":[row["id"] for row in rows if row["evidence"]["yaw_test_disagreement"]],
        "quadratic_disagreements":[row["id"] for row in rows if row["evidence"]["quadratic_disagreement"]],
        "sampled_contradictions":[row["id"] for row in rows if (
            row["yaw_kind"]=="FULL" and row["projected_challenge"]["excluded_slices"]
            or row["evidence"]["closed_turn"]=="NO"
            and row["projected_challenge"]["strict_fixed_pitch_circle_slices"]
        )],
    }


def integer_inputs() -> list[dict[str,Any]]:
    """Regenerate the population before comparing any supplied reference rows."""
    result=[]
    for a,b,c,r,z in product(range(1,8),repeat=5):
        q=Query((a,b,c),(r,0,z))
        t=independent_pitch_tests(q)
        if t["Y"] and t["V"] and not t["M"] and not t["T"]:
            result.append({"id":f"I-{a}-{b}-{c}-{r}-{z}","abc":[a,b,c],"target":[r,0,z]})
    return result
