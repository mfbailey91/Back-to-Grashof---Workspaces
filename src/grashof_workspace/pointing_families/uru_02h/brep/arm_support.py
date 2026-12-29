"""Signed support charts and exact domain inequalities for calibrated Typical90 arms."""

from fractions import Fraction as Q
from math import cos, isfinite, pi, sin, sqrt

from ...uru_02f._predicate_math import Interval as I
from ...uru_02f5e.registry import CLASSES, make_profile, physical_id
from ...uru_02g5 import patches

P = I.point
C, S = cos(pi/18), sin(pi/18)
CASES = {"01-typical90": ("6/5", "6/5", "3/5"), "02-typical90": ("8/5", "6/5", "1/5"),
         "06-typical90": ("19/10", "9/10", "1/5")}
ARM_KINDS = frozenset(("arm02-typical90", "typical90"))


def physical_card(case="02-typical90"):
    return make_profile(CASES[case], CLASSES["typical90"])


def physical_case(physical):
    identity = physical_id(physical)
    for case in CASES:
        if identity == physical_id(physical_card(case)):
            return case
    raise ValueError("analytical B-rep requires one of the three admitted Typical90 physical cards")


def bind(physical):
    profile = patches.bind(physical)
    physical_case(physical)
    if profile.shell != "NONEMPTY":
        raise ValueError("the admitted boundary requires a nonempty radial shell")
    return profile


def signs(letter):
    value = {"n": -1, "p": 1}.get(letter)
    if value is None:
        raise ValueError("unexpected reflection sign")
    return value


def t0(profile, r):
    a, b, c = profile.lengths
    return (r.square() + P(a*a-b*b-c*c)).scale(1/(2*a))


def _signed(h, d, z, sy, sz):
    return (-C*h + S*d, sy*(S*h + C*d), sz*z)


def _box(h, d, z, sy, sz):
    c10, s10 = patches.rear_angles()
    return [(-c10*h+s10*d).json(), (s10*h+c10*d).scale(sy).json(), z.scale(sz).json()]


def radius_box(profile, which):
    return {"inner": profile.inner, "outer": P(profile.outer)}[which]


def event_box(profile, radius, kind, sy, sz):
    a, b, c = profile.lengths
    r = radius_box(profile, radius)
    if kind == "pole":
        if radius != "outer" or sz not in (-1, 1) or sy is not None:
            raise ValueError("the outer tangency has one physical vertex per signed pole")
        return [P(0).json(), P(0).json(), r.scale(sz).json()]
    if kind == "rear-joint":
        z = t0(profile, r) + P(b*c/a)
        span2 = (r+z)*(P(profile.outer)-r)*(r-P(a-b+c)).scale(1/(2*a))
        return _box(patches.clipped_sqrt(span2), P(0), z, sy, sz)
    if kind == "low-joint":
        z = t0(profile, r)
    elif kind == "equator":
        z = P(0)
    else:
        raise ValueError("unknown trim endpoint")
    span2 = r.square()-z.square()-P(c*c)
    return _box(patches.clipped_sqrt(span2), P(c), z, sy, sz if sz is not None else 1)


def domain_proof(profile):
    """Check the exact rational guards used by the signed strip and pole link.

    D(r,w)=r²−Z²−d² is minimized at w=1 when the derivative
    dD/dw is strictly negative. At that endpoint, D factors as
    (r+t1)(r_o−r)(r−(a−b+c))/(2a). The positive factors hold over
    the full radial interval, not at selected chart samples.

    On a horizontal section at the outer pole offset ε, the squared
    transverse radii are v*=2r_o ε−ε² and v0=2(b−c)ε−ε². In the
    active middle strip d² >= c²−u² is sin²(θ+10°) >= K(v), with
    K(v)=(1−v0/v)(c/b−(v−v0)/(4b²)). The checked positive bound
    below implies K'(v)>0 for v0<=v<=v*. Hence each near-pole
    plane section is a positive radial disk with one continuous radial
    boundary, and its link collapses to the one named vertex.
    """
    a, b, c = profile.lengths
    r = profile.inner
    outer = profile.outer
    t_low = t0(profile, r).lo
    near = Q(1, 100)
    ell = b-c
    k = b*c/a
    checks = {
        "inner_above_lower_rear_root": r.lo-(a-b+c),
        "low_trim_z_positive": t_low,
        "middle_radicand_decreasing_in_cos_psi": t_low*k-(c*c-k*k),
        "signed_active_torus_has_nonzero_meridian_radius": b-c,
        "pole_link_stays_above_inner_shell": outer-near-r.hi,
        "pole_link_stays_in_upper_middle_branch": c-a*near/b,
        "pole_link_squared_radius_monotonic_margin": b*c*(2*ell-near)-a*near*(outer+ell),
    }
    if outer != a+ell or any(value <= 0 for value in checks.values()):
        raise ValueError("Typical90 chart domains or positive pole link did not close")
    return {key: str(value) for key, value in checks.items()}


def support_records(profile):
    """Fixed chart model and its oriented parameters, with physical guards."""
    a, b, c = profile.lengths
    rows = []
    for name, orientation in (("inner", -1), ("outer", 1)):
        rows.append({
            "id": name, "kind": "radial-sphere", "radius": name,
            "radius_enclosure": radius_box(profile, name).json(),
            "orientation": orientation, "chart": "stereographic-from-negative-x-pole",
            "coordinates": ["y/(r+x)", "z/(r+x)"],
            "domain": "sphere clipped by the closed azimuth notch",
            "legal_residual": "r_tip²-r_inner²" if name == "inner" else "r_outer²-r_tip²",
        })
    for z in ("n", "p"):
        sz = signs(z)
        rows.append({
            "id": f"rear-{z}", "kind": "rear-sphere", "z_sign": sz,
            "center": ["0", "0", str(sz*a)], "radius": str(b-c),
            "orientation": -sz, "coordinates": ["radial_fraction", "rear_azimuth_fraction"],
            "domain": "r_inner<=r<=r_outer, 170deg<=theta<=190deg, Z=t1(r)",
            "legal_residual": "(b-c)²-x²-y²-(Z-a)²",
        })
        for y in ("n", "p"):
            sy = signs(y)
            rows.append({
                "id": f"middle-{z}-{y}", "kind": "middle-torus", "z_sign": sz, "y_sign": sy,
                "orientation": sy*sz, "coordinates": ["radial_fraction", "psi_quarter_turn_fraction"],
                "domain": "r_inner<=r<=r_outer, 0<=psi<=pi/2, h>=0, Y>=0, Z>=0",
                "legal_residual": "d²+u²-c²; inner torus, h>=0, 0<=u<=c",
            })
            rows.append({
                "id": f"low-{z}-{y}", "kind": "low-plane", "z_sign": sz, "y_sign": sy,
                "orientation": -sy*sz, "coordinates": ["radial_fraction", "Z/t0(r)"],
                "domain": "r_inner<=r<=r_outer, 0<=Z<=t0(r), d=c, h>=0, Y>=0",
                "legal_residual": "d-c",
            })
    return rows


def unit_parameter(value):
    value = float(value)
    if not isfinite(value) or not 0 <= value <= 1:
        raise ValueError("curve parameter outside [0,1]")
    return value


def _inner(profile):
    return float((profile.inner.lo+profile.inner.hi)/2)


def _radius(profile, parameter):
    if parameter == 1:
        return float(profile.outer)
    inner = _inner(profile)
    return inner + parameter*(float(profile.outer)-inner)


def _float_t0(profile, r):
    a, b, c = map(float, profile.lengths)
    return (r*r+a*a-b*b-c*c)/(2*a)


def _rear_height_span(profile, r):
    a = float(profile.a)
    ro = float(profile.outer)
    ell_lower = float(profile.a-profile.b+profile.c)
    gap = (ro-r)*(r-ell_lower)/(2*a)
    z = r-gap
    return z, sqrt(gap*(r+z))


def _middle_coordinates(profile, r, t, *, radial):
    a, b, c = map(float, profile.lengths)
    ro = float(profile.outer)
    k = b*c/a
    psi = pi/2*t
    d = c * sin(psi)
    loss = 2*sin(psi/2)**2  # stable 1−cos(psi); subtraction loses the pole limit
    z1, rear_span = _rear_height_span(profile, r)
    z = z1-k*loss
    if radial:
        sq = rear_span*rear_span + loss*(2*_float_t0(profile, r)*k-(c*c-k*k)*(2-loss))
    else:
        # Independently lift the torus meridian. The first factor is rho−(Z−a).
        small = (ro-r)*(ro+r)/(2*a)+(c+k)*loss
        large = (b-c+c*loss)+(z-a)
        sq = small*large
    return sqrt(sq), d, z


def side_point(profile, support, uv, *, radial=False):
    """Evaluate a local support chart for display, separate from proof guards."""
    s, t = map(unit_parameter, uv)
    r = _radius(profile, s)
    sz = support["z_sign"]
    kind = support["kind"]
    if kind == "rear-sphere":
        z, h = _rear_height_span(profile, r)
        angle = pi*(17+2*t)/18
        return h*cos(angle), h*sin(angle), sz*z
    sy = support["y_sign"]
    if kind == "middle-torus":
        h, d, z = _middle_coordinates(profile, r, t, radial=radial)
        return _signed(h, d, z, sy, sz)
    if kind == "low-plane":
        d = float(profile.c)
        z = t*_float_t0(profile, r)
        return _signed(sqrt(r*r-z*z-d*d), d, z, sy, sz)
    raise ValueError("support is not a side chart")


def global_point(profile, curve, parameter, supports):
    """A canonical geometric edge evaluator independent of radial pcurves."""
    t = unit_parameter(parameter)
    kind = curve["kind"]
    if kind == "radial-trim":
        s = 0 if curve["radius"] == "inner" else 1
        return side_point(profile, supports[curve["side"]], (s, t), radial=True)
    r = _radius(profile, t)
    sy = curve["y_sign"]
    if kind == "rear-join":
        z, h = _rear_height_span(profile, r)
        return _signed(h, 0, z, sy, curve["z_sign"])
    if kind == "low-join":
        z = _float_t0(profile, r)
        return _signed(sqrt(r*r-z*z-float(profile.c)**2), float(profile.c), z, sy, curve["z_sign"])
    if kind == "low-equator":
        return _signed(sqrt(r*r-float(profile.c)**2), float(profile.c), 0, sy, 1)
    raise ValueError("unknown global trim curve")


def radial_point(profile, support, uv):
    y, z = map(float, uv)
    if not all(map(isfinite, (y, z))):
        raise ValueError("nonfinite stereographic chart point")
    radius = _inner(profile) if support["radius"] == "inner" else float(profile.outer)
    q2 = y*y+z*z
    scale = radius/(1+q2)
    return scale*(1-q2), 2*scale*y, 2*scale*z


def radial_projection(profile, radius, xyz):
    x, y, z = xyz
    r = _inner(profile) if radius == "inner" else float(profile.outer)
    if r+x <= 0:
        raise ValueError("curve reached the excluded stereographic projection point")
    return y/(r+x), z/(r+x)
