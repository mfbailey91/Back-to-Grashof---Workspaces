"""Two-component proof producer for the targeted mixed shoulder and wrist profile."""

from fractions import Fraction as Q
from math import acos, asin, atan2, cos, hypot, pi, sin, sqrt

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f3.directions import heading
from ..uru_02f5g import disk_cover, domain
from ..uru_02f5g.scope import ARMS, admits, profile
from ..uru_02g2.records import sealed
from ..uru_02g2.topology_math import DISK_POLICY, outward, radial_cell


SCHEMA = "uru.02g3.topology.signed-meridian.v1"
DOMAIN = {
    "positive_sheet": "full-yaw-clipped-radial-shell",
    "negative_sheet": "closed-vertical-predecessor-set-at-fixed-radius-and-bearing",
    "failure_arcs": "open",
    "contacts": "closed-yaw-and-elbow-stops",
    "path": "reduce-absolute-height-then-rotate-to-meridian-then-move-radially",
}
N = I.point


def physical_model():
    return admits(profile(ARMS["02"], (160, 150, 150)))


def cell_for(model):
    return {"radius": radial_cell(model).json(), "prior_parameter": ["7/16", "9/16"]}


def control_tips():
    high = Q(367, 500)
    return (
        (-Q(6, 5), Q(0), Q(0)),
        (Q(6, 5), Q(0), Q(0)),
        (Q(1), Q(0), high),
        (-Q(1), Q(0), high),
        (-Q(1), Q(0), -high),
    )


def blocked_ray(model, tip):
    """Propose within the strict mixed band; the exact heading reader grades it."""
    a, b, c = map(float, model.lengths)
    x, y, z = map(float, tip)
    r = sqrt(x*x + y*y + z*z)
    # Backward and normal wrist coordinates strictly inside both wrist gaps.
    P, T = 4/5, -2/5
    K, H = a*a-b*b, a*a+b*b
    low, high = r-c, r+c
    for _ in range(52):
        s = (low+high)/2
        determinant = sqrt(4*a*a*b*b-(s*s-H)**2)
        image = s*s+c*c+c/b*(P*(K-s*s)+T*determinant)
        if image < r*r:
            low = s
        else:
            high = s
    s = (low+high)/2
    t = (K-s*s)/(2*b*s)
    u = sqrt(1-t*t)
    axial, meridional = P*t+T*u, P*u-T*t
    lateral = sqrt(1-P*P-T*T)
    along, across = s+c*axial, c*meridional
    elevation = asin(abs(z)/hypot(along, across))-atan2(across, along)
    gamma = acos((s*s+K)/(2*a*s))
    if not abs(elevation-gamma) < pi/9:
        raise ValueError("control ray lies outside the mixed shoulder failure arc")
    horizontal = along*cos(elevation)-across*sin(elevation)
    bearing = atan2(y, x)-atan2(c*lateral, horizontal)
    projection = axial*cos(elevation)-meridional*sin(elevation)
    up = axial*sin(elevation)+meridional*cos(elevation)
    direction = (
        projection*cos(bearing)-lateral*sin(bearing),
        projection*sin(bearing)+lateral*cos(bearing),
        up if z > 0 else -up,
    )
    return [round(v*10**11) for v in direction]


def independent_controls(model):
    rows = []
    for i, p in enumerate(control_tips()):
        control = {"tip": list(map(str, p)), "request": model.key(p)}
        if i < 3:
            proof = disk_cover.propose(model, p, **DISK_POLICY)
            rows.append(dict(control, method="full-direction-disk", proof=proof))
        else:
            ray = blocked_ray(model, p)
            rows.append(dict(control, method="strict-missing-direction", ray=ray,
                             proof=heading(model.query(p), ray)))
    return rows


def propose():
    model = physical_model()
    a, b, c = model.lengths
    folded, elbow_hi, _, _, yaw_lo = domain.dimensions(model.lengths)
    wrist_lo = domain.floor(model)
    near, far = yaw_lo.lo-c, elbow_hi.hi
    K = a*a-b*b
    near_back, far_back = (domain.back(N(s), model.lengths) for s in (near, far))
    near_gamma, far_gamma = ((s+K/s)/(2*a) for s in (near, far))
    gamma_min = root(N(K)).scale(1/a)
    bounds = {
        "yaw_inner": yaw_lo,
        "elbow_fold": folded,
        "wrist_outward_floor": wrist_lo,
        "tip_outer": elbow_hi-N(c),
        "wrist_radius": I(near, far),
        "forearm_backward": I(far_back.lo, near_back.hi),
        "cosine_gamma": I(gamma_min.lo, max(near_gamma, far_gamma)),
    }
    return sealed({
        "schema": SCHEMA,
        "physical": model.physical,
        "physical_id": model.identity,
        "domain": DOMAIN,
        "components": 2,
        "scope": "whole-profile",
        "local_cell": cell_for(model),
        "bounds": {name: outward(value) for name, value in bounds.items()},
        "point_controls": independent_controls(model),
    })


def reopen(packet):
    from .topology_read import independently_read
    return independently_read(packet)
