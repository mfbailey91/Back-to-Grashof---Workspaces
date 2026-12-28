"""Reopen a recorded signed site without invoking spatial search or dispatch."""
from __future__ import annotations

import json
import math
from typing import Any

from ..source import fk
from ..uru_02e.lifts import branch_lift, independent_position
from ..uru_02f.arrangement import _fast_branches, groups
from ..uru_02f.coordinates import Geometry, Q, Quad
from ..uru_02f.cuts import build_cuts, coefficients
from ..uru_02f.request import digest
from .endpoints import LiftedRay, indexed_components, prepare_atlas, tangent_bracket


def canonical(value: Any) -> Any:
    return json.loads(json.dumps(value, sort_keys=True, allow_nan=False))


def _point(values: list[str]) -> Quad:
    a, b, d = map(Q, values)
    q = Quad(a, b, d)
    if q.as_list() != values:
        raise ValueError("noncanonical signed site coordinate")
    return q


def _check_incidence(request: Any, g: Geometry, x: Quad, s: Quad, site: dict[str, Any], values: Any = None) -> None:
    kind, event, section, ordinal = site["stratum"].split("/")
    if (kind not in {"event", "slab"} or section not in {"level", "interval"}
            or int(event) < 0 or int(ordinal) < 0
            or (kind == "slab") + (section == "interval") != site["dimension"]):
        raise ValueError("invalid signed chart site stratum")
    if values is None:
        prepared = prepare_atlas(request)
        values = {(i, t): (c, v) for i, t, c, v in prepared.rows}
    cuts = build_cuts(g, values)
    ceiling = min(Quad(g.r2), g.rho2-g.p(x).sq(), g.c*g.c-x.sq())
    heights: list[tuple[Quad, set[str]]] = []
    evaluated = sorted((coefficients(*p, x), labels) for p, labels in groups(cuts))
    for level, labels in evaluated:
        if 0 <= level <= ceiling:
            if heights and heights[-1][0] == level:
                heights[-1][1].update(labels)
            else:
                heights.append((level, set(labels)))
    levels = [level for level, _ in heights]
    i = int(ordinal)
    if i >= len(levels):
        raise ValueError("signed site references missing level")
    if section == "level":
        valid = s == levels[i]
        walls = [heights[i][1]]
    else:
        valid = i+1 < len(levels) and levels[i] < s < levels[i+1]
        walls = [heights[i][1], heights[i+1][1]] if valid else []
    if not valid or walls != [set(v) for v in site["walls"]]:
        raise ValueError("signed site escaped its recorded wall incidence")


def verify_site(request: Any, evidence: dict[str, Any], *, verify_walls: bool = True) -> dict[str, Any]:
    """Replay one numerical witness using shared algebra and separate forward checks.

    An event/slab label records the producing search's location. The sample,
    the local level incidence and the signed lift are reproduced here. This
    compact check never claims that other sites were visited.
    """
    if (evidence.get("schema") != "uru.02f1.signed-sites.v1"
            or evidence.get("request_id") != request.identity
            or evidence.get("compiled_profile_id") != request.profile.digest
            or (evidence.get("status"), evidence.get("strict_status"), evidence.get("coverage"))
            != ("YES", "OPEN", "OPEN")):
        raise ValueError("wrong signed site request, grade or scope")
    pose, site = evidence["witness"], evidence["site"]
    if (site["kind"] != "numerical-signed-site" or site["request_id"] != request.identity
            or site["id"] != digest({k: v for k, v in site.items() if k != "id"})):
        raise ValueError("signed site identity changed")
    x, s = (_point(v) for v in site["sample"])
    g = Geometry.normalized(request.query)
    if not (-g.c <= x <= g.c and 0 <= s <= g.r2 and all(r.sign() >= 0 for r in g.roots(x, s))):
        raise ValueError("signed site outside ideal chart domain")
    if verify_walls:
        _check_incidence(request, g, x, s, site)
    for branch in _fast_branches(g, x, s):
        if list(branch.signs) != list(site["signs"]) or branch.label != site["branch"]:
            continue
        expected = [canonical(w.as_dict()) for w in branch_lift(request.query, request.profile, branch)]
        if canonical(pose) not in expected:
            break
        q = tuple(pose["source"])
        query = request.query
        check = fk("A", query.lengths, q)
        e0 = math.dist(check.position, query.target)/query.scale
        e1 = math.dist(independent_position(query.lengths, q), query.target)/query.scale
        if (not all(math.isfinite(v) and v <= 1e-10 for v in (e0, e1))
                or not request.profile.admits_literal(q)):
            raise ValueError("independent forward witness check failed")
        return {"witness_id": pose["witness_id"], "errors": [e0, e1],
                "pose_status": "VERIFIED_NUMERIC", "strict_status": "OPEN"}
    raise ValueError("changed witness or signed sheet")


def verify_chart_plan(request: Any, plan: dict[str, Any]) -> None:
    """Check the lift and directed relation from authored scalars, before chart replay."""
    from .enclosures import DENOMINATORS, ROLES

    role, denominator = plan["role"], plan["denominator"]
    base = {k:v for k,v in plan.items() if k != "chart_id"}
    if (plan.get("schema") != "uru.02f1.rational-transfer.v1"
            or plan.get("request_id") != request.identity
            or plan.get("authored_profile_id") != request.physical_profile.key
            or plan.get("compiled_original_profile_id") != request.profile.digest
            or role not in ROLES or denominator not in DENOMINATORS
            or base.keys() != {"schema", "request_id", "authored_profile_id", "compiled_original_profile_id",
                               "role", "denominator", "axes"}
            or plan["chart_id"] != digest(base)):
        raise ValueError("auxiliary chart identity or declared scope changed")
    originals = indexed_components(request.physical_profile.record)
    if len(plan["axes"]) != len(originals):
        raise ValueError("incomplete auxiliary joint axis inventory")
    for entities, expected in zip(plan["axes"], originals, strict=True):
        if expected is None:
            if entities is not None:
                raise ValueError("unrestricted axis was narrowed in auxiliary declaration")
            continue
        if not isinstance(entities, list) or len(entities) != len(expected):
            raise ValueError("auxiliary component correspondence changed")
        for bound, endpoints in zip(entities, expected, strict=True):
            if len(bound) != 2:
                raise ValueError("incomplete indexed lifted interval")
            for row, endpoint in zip(bound, endpoints, strict=True):
                if row["endpoint"] != endpoint.record():
                    raise ValueError("auxiliary endpoint index, side or calibration changed")
                anchor, lo, hi = tangent_bracket(endpoint.scalar, endpoint.units)
                if row["bracket"] != [str(lo), str(hi)]:
                    raise ValueError("directed remainder enclosure changed")
                direction = row["direction"]
                ray = LiftedRay(direction["anchor"], Q(direction["t"]))
                if ray.anchor != anchor or ray.record() != direction:
                    raise ValueError("auxiliary oriented ray or lifted turn changed")
                lower_directed = (role == "inner" and endpoint.side == "upper"
                                  or role == "outer" and endpoint.side == "lower")
                edge = lo if lower_directed else hi
                if (lower_directed and ray.t > edge) or (not lower_directed and ray.t < edge):
                    raise ValueError("auxiliary endpoint lies on the forbidden side")
                if lo == hi:
                    valid = ray.t == lo
                elif lower_directed:
                    valid = ray.t*denominator == math.floor(lo*denominator)
                else:
                    valid = ray.t*denominator == math.ceil(hi*denominator)
                if not valid:
                    raise ValueError("auxiliary endpoint is not the canonical directed refinement")


def verify_enclosure(request: Any, record: dict[str, Any]) -> dict[str, Any]:
    """Reconstruct the auxiliary relation and check its decisive proof independently."""
    from ..uru_02f.arrangement import axis_events
    from ..uru_02f.atlas_check import check_atlas
    from ..uru_02f.lift import angles, exclusion_mask, sheets
    from .enclosures import coordinate_transport

    status = record["status"]
    if status not in {"YES", "NO", "OPEN"}:
        raise ValueError("unrecognized auxiliary outcome")
    plan = record.get("plan")
    if plan is None:
        if status != "OPEN":
            raise ValueError("decisive record lacks an auxiliary relation")
        return {"transfer": "OPEN", "reason": record.get("reason", "auxiliary relation unavailable")}
    verify_chart_plan(request, plan)
    role = plan["role"]
    transport = coordinate_transport(plan["axes"], role)
    if transport is None:
        if status != "OPEN" or role != "inner":
            raise ValueError("impossible transfer from empty auxiliary domain")
        return {"transfer": "OPEN", "reason": "inner lifted domain empty"}
    if (record.get("id") != digest({k:v for k,v in record.items() if k != "id"})
            or record["chart_profile_id"] != transport.profile.digest):
        raise ValueError("auxiliary evidence identity or compiled chart changed")
    g = Geometry.normalized(request.query)
    if status == "NO":
        ledger = record["ledger"]
        if ledger.get("status") != "NO" or ledger.get("coverage") != "COMPLETE_EXACT_RATIONAL_DIRECTIONS":
            raise ValueError("negative transfer lacks a complete exact auxiliary ledger")
        checked = check_atlas(request.query, transport.profile, canonical(ledger),
                              endpoint_directions=transport.directions)
        cuts = build_cuts(g, transport.directions)
        event_inventory = axis_events(g, cuts, groups(cuts))
        if [list(e.labels) for e in event_inventory] != [list(e["labels"]) for e in ledger["x_events"]]:
            raise ValueError("coincident or incident horizontal event label changed")
        return {"transfer": "NO" if role == "outer" else "OPEN", "strict_status": "NO" if role == "outer" else "OPEN",
                "chart_status": "NO", "exact_chart": True, "strata": checked["strata"], "chart_id": plan["chart_id"]}
    if status == "OPEN":
        return {"transfer": "OPEN", "reason": record["ledger"]["reason"], "chart_id": plan["chart_id"]}
    site, pose = record["site"], record["original_profile_pose"]
    if (site.get("kind") != "exact-auxiliary-site" or site.get("request_id") != request.identity
            or site["id"] != digest({k:v for k,v in site.items() if k != "id"})):
        raise ValueError("auxiliary positive site identity changed")
    x, s = (_point(v) for v in site["sample"])
    if not (-g.c <= x <= g.c and 0 <= s <= g.r2 and all(r.sign() >= 0 for r in g.roots(x, s))):
        raise ValueError("auxiliary positive site lies outside its physical domain")
    _check_incidence(request, g, x, s, site, transport.directions)
    roots, branches = sheets(g, x, s)
    for sheet in branches:
        if tuple(sheet.signs) != tuple(site["signs"]):
            continue
        if exclusion_mask(sheet, roots, transport.profile, transport.directions):
            raise ValueError("auxiliary sheet violates an exact stop")
        branch = angles(sheet, roots, certified=True)
        if branch is None or branch.label != site["branch"]:
            break
        alternatives = [canonical(w.as_dict()) for w in branch_lift(request.query, request.profile, branch)]
        if canonical(pose) not in alternatives:
            raise ValueError("original-profile witness changed")
        q = tuple(pose["source"])
        query = request.query
        e0 = math.dist(fk("A", query.lengths, q).position, query.target)/query.scale
        e1 = math.dist(independent_position(query.lengths, q), query.target)/query.scale
        if not all(math.isfinite(e) and e <= 1e-10 for e in (e0, e1)) or not request.profile.admits_literal(q):
            raise ValueError("original-profile forward position or literal joint check failed")
        admitted = role == "inner"
        return {"transfer": "YES" if admitted else "OPEN", "strict_status": "YES" if admitted else "OPEN",
                "chart_status": "YES", "exact_chart": False, "exact_admitted_lift": admitted, "errors": [e0, e1],
                "witness_id": pose["witness_id"], "chart_id": plan["chart_id"]}
    raise ValueError("auxiliary signed sheet, metadata or original witness cannot be reconstructed")
