"""Reopen a 02F1 receipt without invoking dispatch, search or producer votes."""
from __future__ import annotations

import math
from fractions import Fraction
from typing import Any

from ..limits import LiftedIntervalSet, LockedAngle
from ..source import fk
from ..uru_02f.request import Request, digest, encoded
from .cache import Prepared
from .decision import SOURCE_LIMIT, STAGES, adjudicate
from .exclusion import verify_no
from .request import Policy, unwrap


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def rotation_product(abc, angles):
    """Independent row basis product for active rotations about ZYYZY."""
    basis = [[float(i == j) for j in range(3)] for i in range(3)]
    target = [0.] * 3
    for i, axis in enumerate((2, 1, 1, 2, 1)):
        j, k = (axis+1) % 3, (axis+2) % 3
        co, si = math.cos(angles[i]), math.sin(angles[i])
        for row in basis:
            a, b = row[j], row[k]
            row[j], row[k] = co*a+si*b, co*b-si*a
        if i in (1, 2, 4):
            length = abc[{1: 0, 2: 1, 4: 2}[i]]
            for coordinate, row in enumerate(basis):
                target[coordinate] += length*row[0]
    return tuple(target), tuple(row[0] for row in basis)


def verify_pose(q: Request, witness: dict[str, Any]) -> None:
    src = tuple(witness["source"])
    require(len(src) == 5 and all(math.isfinite(a) for a in src), "nonfinite pose")
    require(q.profile.admits_literal(src), "physical stop violation")
    p, d = rotation_product(q.query.lengths, src)
    source = fk("A", q.query.lengths, src)
    errors = (math.dist(source.position, q.query.target)/q.query.scale,
              math.dist(p, q.query.target)/q.query.scale)
    require(all(math.isfinite(x) and x <= 1e-10 for x in errors), "dual FK residual exceeds threshold")
    submitted = witness["fk_error"], witness["independent_error"]
    require(submitted[0] == errors[0] and 0 <= submitted[1] <= 1e-10
            and abs(submitted[1]-errors[1]) <= 2e-15, "stored FK residual changed")
    require(len(witness["heading"]) == 3 and math.dist(witness["heading"], d) <= 2e-15
            and tuple(witness["heading"]) == tuple(source.direction), "tool heading changed")

    components, margin, active, physical = [], [], [], []
    for joint, angle in zip(q.profile.joints, src, strict=True):
        value = joint.calibration_zero + joint.calibration_sign*angle
        physical.append(value)
        if isinstance(joint.domain, LockedAngle):
            components.append(0)
            margin.append(0.)
            active.append([True, True])
        elif isinstance(joint.domain, LiftedIntervalSet):
            i, v = next((i, v) for i, v in enumerate(joint.domain.components) if v.contains(value))
            components.append(i)
            margin.append(min(value-v.lower, v.upper-value))
            active.append([value == v.lower, value == v.upper])
        else:
            components.append(None)
            margin.append(None)
            active.append([False, False])
    for key, reference in (("physical", physical), ("components", components),
                           ("stop_clearance", margin), ("active_stops", active)):
        require(encoded(witness[key]) == encoded(reference), f"changed {key}")
    principal = tuple(math.remainder(x, math.tau) for x in src)
    turns = tuple(round((x-y)/math.tau) for x, y in zip(src, principal, strict=True))
    require(tuple(witness["principal"]) == principal and tuple(witness["turns"]) == turns,
            "lifted principal angle or turn changed")
    v = principal[-1]
    a = 0 if q.query.lengths[2] == 0 or v in (0., math.pi, -math.pi) else (1 if v > 0 else -1)
    b = 0 if q.query.lengths[2] == 0 or abs(v) == math.pi/2 else (1 if abs(v) < math.pi/2 else -1)
    branch = f"V{a:+d}/wrist{b:+d}"
    require((witness["assembly"], witness["wrist"], witness["branch"]) == (a, b, branch),
            "signed wrist or assembly changed")
    incident = tuple(witness["incident_assemblies"])
    ordinary = set(incident) == {a}
    singular = abs(math.sin(v)) <= 1e-14 or q.query.lengths[2] == 0
    require(len(set(incident)) == len(incident)
            and (ordinary or singular and set(incident) == {-1, 1}), "invalid incident assemblies")
    free = tuple(witness["free"])
    require(len(set(free)) == len(free) and set(free) <= {1, 2, 3, 4, 5}, "invalid free axes")
    require(encoded(witness["free_domains"]) == encoded(
        {str(i): q.profile.joints[i-1].source_domain().to_json_dict() for i in free}), "changed free domain")
    for index in free:
        test = list(src)
        test[index-1] += 0.47
        shifted = rotation_product(q.query.lengths, tuple(test))[0]
        require(math.dist(shifted, p)/q.query.scale <= 2e-10, "declared free axis changes target")
    require(witness["witness_id"] == digest((q.identity, src, turns, components, branch)), "changed witness ID")


def _shell(q, proof):
    if proof.get("side") not in {"inner", "outer"}:
        return False
    links = q.query.exact_lengths
    point_radius2 = sum(v*v for v in q.query.exact_target)
    minimum = max(Fraction(), 2*max(links)-sum(links))
    gap = point_radius2-sum(links)**2 if proof["side"] == "outer" else minimum**2-point_radius2
    return gap > 0 and proof.get("positive_squared_gap") == str(gap)


def verify_vote(q: Request, prepared: Prepared, calc: dict[str, Any], vote: dict[str, Any]) -> None:
    body = {k: v for k, v in vote.items() if k != "id"}
    require(digest(body) == vote["id"] and (q.identity, calc["id"]) ==
            (vote["request_id"], vote["calculation_id"]), "substituted record identity")
    method, proof, pose = vote["method"], vote["proof"], vote["witness"]
    status, grade, stage = vote["status"], vote["grade"], vote["source_stage"]
    require(stage in SOURCE_LIMIT and status in {"YES", "NO"}, "unknown evidence kind or stage")
    if pose is not None:
        verify_pose(q, pose)
    if grade == "NUMERIC":
        require(status == "YES" and pose is not None, "numerical evidence cannot exclude")
        if stage == "F2":
            from .atlas_verify import verify_site

            require(method == "signed-atlas" and isinstance(proof, dict), "missing atlas site")
            site = proof
            native = site["witness"]
            # The native lift identifies a lock without a component index.
            # The display enumerates its single physical component as zero.
            components = tuple(0 if c is None and isinstance(j.domain, LockedAngle) else c
                               for j, c in zip(q.profile.joints, native["components"], strict=True))
            # The chart uses its signed atan2 seam and the display uses remainder.
            # At the antipodal ray, +π and -π can have neighboring turn indexes.
            turns_match = all(
                a == b or abs(a-b) == 1 and abs(principal) == math.pi
                for a, b, principal in zip(native["turns"], pose["turns"], pose["principal"], strict=True)
            )
            require(tuple(native["source"]) == tuple(pose["source"])
                    and tuple(native["physical"]) == tuple(pose["physical"])
                    and components == tuple(pose["components"]) and turns_match
                    and tuple(native["free"]) == tuple(pose["free"])
                    and tuple(native["incident_assemblies"]) == tuple(pose["incident_assemblies"]),
                    "site and displayed witness differ")
            result = verify_site(q, site)
            require(result is not False, "atlas site failed independent readback")
        elif stage in {"02E", "02C"}:
            need_method = {"02E": "02E_signed_yaw_assistance", "02C": "02C_constructive_assistance"}[stage]
            require(method == need_method and proof is None, "incorrect assistance provenance")
        else:
            require(stage == "rules" and method in RULE_POSES and proof is None, "unexpected numerical rule")
        return
    require(grade == "STRICT" and isinstance(proof, dict), "invalid strict evidence")
    if status == "NO":
        require(pose is None, "exclusion has a contradictory pose")
    if method == "ideal_shell":
        require(stage == "rules" and status == "NO" and _shell(q, proof), "altered ideal shell proof")
    elif method == "signed-angular-boxes":
        from .angular_boxes import verify_angular_box

        require(stage == "angular-bound" and status == "NO"
                and proof.get("max_boxes") == calc["policy"]["angular_boxes"]
                and proof.get("max_depth") == calc["policy"]["angular_depth"]
                and verify_angular_box(q, prepared, proof), "signed angular partition failed independent readback")
    elif method in INHERITED_NO:
        require(stage == "rules" and status == "NO" and verify_no(q, prepared, method, proof),
                "inherited exclusion failed independent physical replay")
    else:
        from .strict_verify import verify_strict

        require(stage == ("contact" if method.startswith("lateral-") else "rules"), "wrong strict evidence stage")
        result = verify_strict(q, method, status, proof)
        require(result is not False, "strict evidence failed independent review")


INHERITED_NO = {"symmetric-pitch", "yaw-elbow", "fixed-wrist-pitch", "base-wrist-ellipse", "first-three-distance",
                "zero-terminal-proximal", "five-stop-boxes", "first-three-boxes", "coupled-elbow-pitch"}
RULE_POSES = {"fixed-wrist-pitch", "base-wrist-ellipse", "first-three-distance", "zero-terminal-proximal"}


def reopen(record: dict[str, Any]) -> dict[str, Any]:
    body = {k: v for k, v in record.items() if k != "sha256"}
    require(record["schema"] == "uru.02f1.receipt.v1" and digest(body) == record["sha256"],
            "receipt seal or version changed")
    q = unwrap(record["request"])
    calc = Policy(**record["calculation"]["policy"]).record(q)
    require(calc == record["calculation"], "calculation changed")
    prepared = Prepared.build(q)
    votes = record["evidence"]
    require(len({vote["id"] for vote in votes}) == len(votes), "duplicate evidence")
    for vote in votes:
        verify_vote(q, prepared, calc, vote)
    trace = record["trace"]
    expected = {stage: adjudicate(votes, stage, trace) for stage in STAGES}
    require(encoded(expected) == encoded(record["lanes"]), "adjudication has changed")
    return expected["combined"]
