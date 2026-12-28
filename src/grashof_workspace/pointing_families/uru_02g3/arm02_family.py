"""Whole-profile contraction and directed controls for all seven held Arm 02 rows."""
from fractions import Fraction as Q
from functools import lru_cache
from itertools import product

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f._predicate_math import root, trig
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5g import disk_cover, domain
from ..uru_02f5g.scope import ARMS, admits, profile
from ..uru_02g2 import records
from ..uru_02g2.topology_math import DISK_POLICY, term_enclosures
from . import arm02_family_cap as cap
from .topology import DOMAIN, cell_for
from .topology_read import check_geometry, require

SCOPE = tuple(row for row in product((160, 170), (150, 165), (150, 165))
              if row != (170, 165, 165))
SCHEMA = "uru.02g3.arm02-signed-family.v1"
N = I.point


def target(stops):
    require(stops in SCOPE, "outside Arm 02 mixed topology roster")
    return admits(profile(ARMS["02"], stops))


def title(stops):
    return "G-02-"+"-".join(map(str, stops))


def _bounds(model):
    a, b, c = model.lengths
    m, M, _, _, h = domain.dimensions(model.lengths)
    lo, hi = h.lo-c, M.hi
    k = a*a-b*b
    return term_enclosures({
        "yaw_inner": h, "elbow_fold": m, "wrist_outward_floor": domain.floor(model),
        "tip_outer": M-N(c), "wrist_radius": I(lo, hi),
        "forearm_backward": I(domain.back(N(hi), model.lengths).lo,
                               domain.back(N(lo), model.lengths).hi),
        "cosine_gamma": I(root(N(k)).lo/a, max((s*s+k)/(2*a*s) for s in (lo, hi))),
    })


def controls(stops):
    """Frozen challenges in the first held radial cell, reflected across z."""
    if stops[0] == 160:
        x, z = Q(49, 50), Q(19, 25)
        ray = (79370972105, -23626278306, 56053971853)
    else:
        x, z = Q(447, 500), Q(43, 50)
        ray = (95560982442, -25090448574, 15445647448)
    for sign in (-1, 1):
        yield (sign*Q(6, 5), Q(0), Q(0)), None
    yield (x, Q(0), z), None
    for sign in (-1, 1):
        projected = [ray[0], ray[1], sign*ray[2]]
        yield (-x, Q(0), sign*z), None if stops == cap.CLEAR else projected


def propose(stops):
    model = target(stops)
    rows = []
    for tip, ray in controls(stops):
        proof = (disk_cover.propose(model, tip, **DISK_POLICY) if ray is None
                 else heading(model.query(tip), ray))
        rows.append({"tip": list(map(str, tip)), "request": model.key(tip),
                     "ray": ray, "proof": proof})
    return records.sealed({
        "schema": SCHEMA, "physical": model.physical, "physical_id": model.identity,
        "domain": dict(DOMAIN), "components": 2, "scope": "whole-profile",
        "local_cell": cell_for(model), "bounds": _bounds(model), "controls": rows,
        "cap_cover": cap.produce_cover(model) if stops == cap.CLEAR else None,
    })


def read(stops, wire):
    packet = records.unseal(wire)
    model = target(stops)
    require(set(packet) == {"schema", "physical", "physical_id", "domain", "components",
                            "scope", "local_cell", "bounds", "controls", "cap_cover"}
            and packet["schema"] == SCHEMA and packet["physical"] == model.physical
            and packet["physical_id"] == model.identity and packet["scope"] == "whole-profile"
            and packet["domain"] == DOMAIN and packet["components"] == 2,
            "changed scope or physical identity")
    outer, margins = check_geometry(model, packet["bounds"])
    stop = outer.lo*1000//1
    left, right = Q(stop-2, 1000), Q(stop-1, 1000)
    require(packet["local_cell"] == {"radius": [str(left), str(right)],
                                     "prior_parameter": ["7/16", "9/16"]},
            "changed prior radius or wrist cell")
    counts = {"YES": 0, "NO": 0}
    _, _, cosine, sine, _ = domain.dimensions(model.lengths)
    for (tip, ray), row in zip(controls(stops), packet["controls"], strict=True):
        require(set(row) == {"tip", "request", "ray", "proof"}
                and row["tip"] == list(map(str, tip)) and row["request"] == model.key(tip)
                and row["ray"] == ray, "changed control or direction")
        if tip[2]:
            require(left**2 < sum(v*v for v in tip) < right**2
                    and abs(tip[0])*sine.lo-abs(tip[1])*cosine.hi > model.lengths[2],
                    "high control outside yaw or radial cell")
        proof = row["proof"]
        if ray is None:
            require(proof["grade"] == "YES" and proof["work_budget"] == DISK_POLICY["budget"]
                    and proof["depth_budget"] == DISK_POLICY["max_depth"]
                    and disk_cover.verify(model, tip, proof), "unverified signed disk")
            counts["YES"] += 1
        else:
            require(proof["strict_status"] == "NO" and verify_heading(model.query(tip), ray, proof),
                    "unverified mixed exclusion")
            counts["NO"] += 1
    cover = None
    if stops == cap.CLEAR:
        cover = cap.verify_cover(model, packet["cap_cover"])
        cover["determinant_cells"] = cap.determinant_replay(model)
    else:
        require(packet["cap_cover"] is None, "cap clearance claimed outside scope")
    return {"profile": title(stops), "physical_id": model.identity, "components": 2,
            "strict_margins": margins, "controls": counts, "cap_clearance": cover,
            "negative_sheet": "full-clipped-shell" if cover else "strict-mixed-obstruction"}


@lru_cache(maxsize=1)
def _verified_clear():
    model = target(cap.CLEAR)
    check_geometry(model, _bounds(model))
    cap.verify_cover(model, cap.produce_cover(model))
    cap.determinant_replay(model)
    return model


def classify_clear(physical, tip):
    """Exact clipped shell for the one admitted model. Keep ambiguous arithmetic OPEN."""
    model = _verified_clear()
    require(physical == model.physical and admits(physical) == model, "unsupported clear-shell model")
    x, y, z = map(Q, tip)
    a, b, c = model.lengths
    co, si = trig(13, True)
    wedge = si.scale(abs(x))-co.scale(abs(y))-N(c)
    r2 = x*x+y*y+z*z
    # Equivalent to sqrt(r²)+c <= M, after proving M²-r²-c² >= 0.
    slack = a*a+b*b-a*b-r2-c*c
    if wedge.hi < 0 or slack < 0 or slack*slack < 4*c*c*r2:
        return "NO"
    return "YES" if wedge.lo >= 0 else "OPEN"
