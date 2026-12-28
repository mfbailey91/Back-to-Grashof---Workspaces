"""Rational inner and outer transfer in calibrated lifted coordinates."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction as Q
from typing import Any

from ..limits import LiftedIntervalSet, LimitProfile, LockedAngle
from ..uru_02e.lifts import branch_lift
from ..uru_02f.arrangement import axis_events, groups, strata
from ..uru_02f.coordinates import Geometry
from ..uru_02f.cuts import build_cuts
from ..uru_02f.lift import angles, exclusion_mask, sheets
from ..uru_02f.request import Profile, digest
from .atlas import WorkLimits, site_record
from .endpoints import LiftedRay, SourceEndpoint, indexed_components, tangent_bracket

DENOMINATORS = (10**6, 10**8, 10**10, 10**12)
ROLES = ("inner", "outer")


@dataclass(frozen=True, slots=True)
class Transport:
    profile: LimitProfile
    directions: dict[tuple[int, float], tuple[Q, Q]]


def _directed(endpoint: SourceEndpoint, role: str, denominator: int) -> dict[str, Any]:
    n, lo, hi = tangent_bracket(endpoint.scalar, endpoint.units)
    smaller = (role == "outer") == (endpoint.side == "lower")
    if lo == hi:
        tangent = lo
    else:
        scaled = math.floor(lo*denominator) if smaller else math.ceil(hi*denominator)
        tangent = Q(scaled, denominator)
    ray = LiftedRay(n, tangent)
    return {"endpoint": endpoint.record(), "bracket": [str(lo), str(hi)], "direction": ray.record()}


def chart_plan(request: Any, role: str, denominator: int) -> dict[str, Any]:
    if role not in ROLES or denominator not in DENOMINATORS:
        raise ValueError("undeclared chart relation or refinement")
    profile = indexed_components(request.physical_profile.record)
    axes: list[Any] = []
    for components in profile:
        if components is None:
            axes.append(None)
        else:
            axes.append([[_directed(v, role, denominator) for v in ends] for ends in components])
    core = {"schema": "uru.02f1.rational-transfer.v1", "request_id": request.identity,
            "authored_profile_id": request.physical_profile.key, "role": role, "denominator": denominator,
            "compiled_original_profile_id": request.profile.digest, "axes": axes}
    return {**core, "chart_id": digest(core)}


def _merge(arcs: list[tuple[LiftedRay, LiftedRay]]) -> list[tuple[LiftedRay, LiftedRay]]:
    """Union original component enclosures after directed rounding, in lifted order."""
    ordered: list[tuple[LiftedRay, LiftedRay]] = []
    for pair in arcs:
        ix = next((i for i, prior in enumerate(ordered) if pair[0].compare(prior[0]) < 0), len(ordered))
        ordered.insert(ix, pair)
    union: list[tuple[LiftedRay, LiftedRay]] = []
    for lower, upper in ordered:
        if union and lower.compare(union[-1][1]) <= 0:
            lo, hi = union.pop()
            union.append((lo, hi if hi.compare(upper) >= 0 else upper))
        else:
            union.append((lower, upper))
    return union


def coordinate_transport(axes: list[Any], role: str) -> Transport | None:
    """Compile proved auxiliary source rays as synthetic radians for 02F's transport."""
    exact: list[list[tuple[LiftedRay, LiftedRay]] | None] = []
    for originals in axes:
        if originals is None:
            exact.append(None)
            continue
        pairs = [(LiftedRay(row["direction"]["anchor"], Q(row["direction"]["t"])) for row in ends) for ends in originals]
        arcs = []
        for lower, upper in pairs:
            if lower.compare(upper) > 0:
                if role != "inner":
                    raise ValueError("outer auxiliary interval became empty")
                continue
            arcs.append((lower, upper))
        if not arcs:
            return None
        exact.append(_merge(arcs))
    numerical: list[Any] = [None if pairs is None else [(a.angle,b.angle) for a,b in pairs] for pairs in exact]
    compiled = Profile.create(numerical, units="radians").compiled
    mapped: dict[tuple[int,float], tuple[Q,Q]] = {}
    for joint, pairs in zip(compiled.joints, exact, strict=True):
        if pairs is None:
            continue
        js = joint.source_domain()
        literal = ((js.value, js.value),) if isinstance(js, LockedAngle) else tuple(
            (a.lower,a.upper) for a in js.components
        ) if isinstance(js, LiftedIntervalSet) else ()
        if len(literal) != len(pairs):
            raise ValueError("compiled auxiliary layout aliases lifted components")
        for pair, angles_ in zip(pairs, literal, strict=True):
            lo, hi = pair
            if lo.compare(hi) != ((angles_[0] > angles_[1])-(angles_[0] < angles_[1])):
                raise ValueError("compiled auxiliary interval aliases distinct lifted endpoints")
            a, b = lo.unit
            c, d = hi.unit
            cross, dot = a*d-b*c, a*c+b*d
            principal = math.atan2(float(cross), float(dot))+(math.tau if cross < 0 else 0)
            compiled_full = round((angles_[1]-angles_[0]-principal)/math.tau) > 0
            if compiled_full != (hi.full_above(lo) >= 0):
                raise ValueError("compiled wrap count cannot transport the exact lifted angular width")
            for theta, ray in zip(angles_, pair, strict=True):
                key = joint.order, theta
                if key in mapped and mapped[key] != ray.unit:
                    raise ValueError("aliasing in auxiliary endpoint transport")
                mapped[key] = ray.unit
    return Transport(compiled, mapped)


def _chart(request: Any, transport: Transport, limits: WorkLimits) -> dict[str, Any]:
    """Use exact signed primitives; retain the full exclusion ledger when needed."""
    profile, mapped = transport.profile, transport.directions
    g = Geometry.normalized(request.query)
    metrics: Counter[str] = Counter()
    rows: list[dict[str, Any]] = []
    cuts = graphs = events = ()
    reason = None

    def ledger(status: str, coverage: str) -> dict[str, Any]:
        return {"schema": "uru.02f.xs-arrangement.v1", "query_id": request.query.identity,
                "profile_id": profile.digest, "status": status, "coverage": coverage, "witness": None,
                "alternatives": [], "witness_sites": {}, "reason": reason,
                "exact_direction_payload": [[i, t.hex(), str(v[0]), str(v[1])] for (i, t), v in mapped.items()],
                "hard_cut_values": [cut.as_dict() for cut in cuts], "unique_graphs": len(graphs),
                "x_events": [{"x":float(e.x),"exact":e.x.as_list(),"labels":e.labels} for e in events],
                "strata": rows, "counts": dict(metrics)}

    expected_cuts = 18 + sum(2 if i in (2, 3) else 1 for i, _ in mapped)
    metrics["attempted_cuts"] = expected_cuts
    if expected_cuts > limits.cuts:
        reason = "deterministic cut cap reached before allocation"
        return {"status": "OPEN", "ledger": ledger("OPEN", "OPEN")}
    cuts = build_cuts(g, mapped)
    max_bits = max(max(abs(v.numerator).bit_length(), v.denominator.bit_length())
                   for cut in cuts for v in (cut.alpha, cut.beta, cut.gamma, cut.delta))
    metrics["coefficient_bits"] = max_bits
    if max_bits > limits.coefficient_bits:
        reason = "coefficient precision cap reached before event construction"
        return {"status": "OPEN", "ledger": ledger("OPEN", "OPEN")}
    graphs = groups(cuts)
    pairs = math.comb(len(graphs), 2)
    metrics["attempted_graph_pairs"] = pairs
    if pairs > limits.graph_pairs or 2+2*(pairs+sum(not c.alpha for c in cuts)) > limits.events:
        reason = "deterministic graph-pair or event cap reached before allocation"
        return {"status": "OPEN", "ledger": ledger("OPEN", "OPEN")}
    events = axis_events(g, cuts, graphs)
    metrics["events"] = len(events)
    try:
        for row in strata(g, events, graphs):
            if metrics["strata"] >= limits.strata:
                reason = "declared stratum cap exhausted"
                break
            metrics["strata"] += 1
            metrics[f"dim{row.dim}"] += 1
            r, branches = sheets(g, row.x, row.s)
            if metrics["branches"]+len(branches) > limits.branches:
                reason = "declared signed branch cap exhausted"
                break
            rejected = {}
            admitted = []
            for sheet in branches:
                metrics["branches"] += 1
                mask = exclusion_mask(sheet, r, profile, mapped)
                if mask:
                    rejected[sheet.id] = mask
                    continue
                admitted.append(sheet.id)
                metrics["exact_admitted"] += 1
                branch = angles(sheet, r, certified=True)
                if branch is None:
                    continue
                free = [request.profile.joints[i-1].source_domain() for i in branch.free]
                lifts = math.prod(len(v.components) for v in free if isinstance(v, LiftedIntervalSet))
                if metrics["lifts"]+lifts > limits.lifts:
                    reason = "declared physical lift cap exhausted"
                    return {"status": "OPEN", "ledger": ledger("OPEN", "OPEN")}
                metrics["lifts"] += lifts
                poses = branch_lift(request.query, request.profile, branch)
                if poses:
                    site = site_record(row, sheet.signs, request.identity, branch.label)
                    site["kind"] = "exact-auxiliary-site"
                    site["id"] = digest({k:v for k,v in site.items() if k != "id"})
                    return {"status": "YES", "coverage": "OPEN", "site": site,
                            "original_profile_pose": poses[0].as_dict(), "counts": dict(metrics)}
            rows.append({"id":row.id,"dimension":row.dim,"x":float(row.x),"s":float(row.s),
                         "exact_sample":[row.x.as_list(),row.s.as_list()],"walls":row.bounds,
                         "admitted":admitted,"rejected":rejected,"numerical_rejection_mask":{}})
    except ArithmeticError as exc:
        reason = str(exc)
    if reason is None and rows and not metrics["exact_admitted"]:
        return {"status": "NO", "ledger": ledger("NO", "COMPLETE_EXACT_RATIONAL_DIRECTIONS")}
    return {"status": "OPEN", "ledger": ledger("OPEN", "OPEN")}


def solve_enclosure(request: Any, role: str, denominator: int, *, limits: WorkLimits | None = None) -> dict[str, Any]:
    limits = limits or WorkLimits()
    limits.validate()
    try:
        plan = chart_plan(request, role, denominator)
        transport = coordinate_transport(plan["axes"], role)
    except (ArithmeticError, ValueError) as exc:
        return {"role": role, "denominator": denominator, "status": "OPEN", "reason": str(exc)}
    if transport is None:
        return {"plan": plan, "status": "OPEN", "reason": "inner component union is empty"}
    core = {"plan": plan, "chart_profile_id": transport.profile.digest,
            **_chart(request, transport, limits)}
    return {**core, "id": digest(core)}
