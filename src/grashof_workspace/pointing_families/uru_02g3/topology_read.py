"""Read the full profile by checked inequalities and independent point proofs."""

from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f3.directions import verify_heading
from ..uru_02f5g import disk_cover
from ..uru_02f5g.reader import constants
from ..uru_02f5g.scope import admits
from ..uru_02g2.records import unseal
from ..uru_02g2.topology_math import DISK_POLICY, WIRE_GRID
from .topology import DOMAIN, SCHEMA, control_tips, physical_model


N = I.point
KEYS = {
    "schema", "physical", "physical_id", "domain", "components", "scope",
    "local_cell", "bounds", "point_controls",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def interval_contains(wire, reference):
    if not isinstance(wire, list) or len(wire) != 2:
        return False
    lo, hi = map(Q, wire)
    return (
        wire == [str(lo), str(hi)]
        and lo <= reference.lo <= reference.hi <= hi
        and hi-lo <= reference.hi-reference.lo+Q(6, WIRE_GRID)
    )


def check_geometry(model, bounds):
    a, b, c = model.lengths
    S, U, V = model.half_ranges
    folded, elbow_hi, _, _, yaw_lo, wrist_floor = constants(model)
    outer = elbow_hi-N(c)
    lo, hi = yaw_lo.lo-c, elbow_hi.hi
    K, H = a*a-b*b, a*a+b*b

    # For K>0 the backward coordinate decreases, while cos(gamma) is
    # convex and reaches its minimum at sqrt(K).
    require(a>b>c>0 and lo>c and lo*lo<K<hi*hi<H, "unproved signed shell or triangle")
    backward = I((K/hi-hi)/(2*b), (K/lo-lo)/(2*b))
    gamma = I(root(N(K)).lo/a, max((s+K/s)/(2*a) for s in (lo, hi)))
    expected = {
        "yaw_inner": yaw_lo,
        "elbow_fold": folded,
        "wrist_outward_floor": wrist_floor,
        "tip_outer": outer,
        "wrist_radius": I(lo, hi),
        "forearm_backward": backward,
        "cosine_gamma": gamma,
    }
    require(set(bounds) == set(expected) and all(interval_contains(bounds[key], expected[key])
            for key in expected), "changed physical radius or coordinate bounds")

    # The reader proves the forward condition without propagating a sampled
    # height envelope. Multiply s cos(gamma+eta)>c by 2a. For w=s² it is
    # X(w)>D(w) sin(eta), X(w)=(w+K)cos(eta)-2ac, after checking X>0.
    # Use a lower bound for cos and an upper bound for sin. The squared
    # residual is a convex quadratic increasing from the near endpoint.
    eta = 180-S
    cos_eta, sin_eta = trig(eta, True)
    C, E = cos_eta.lo, sin_eta.hi
    w = lo*lo
    X = (w+K)*C-2*a*c
    det2 = (2*a*b)**2-(w-H)**2
    residual = X*X-E*E*det2
    derivative = 2*C*X+2*E*E*(w-H)
    require(0<eta<90 and E>0 and C>0 and X>0 and min(residual, derivative)>0,
            "negative mixed shoulder strip does not have a uniformly forward normal")

    # Absence of both simultaneous shoulder failures and simultaneous
    # wrist failures belongs to the continuous proof. The wrist threshold
    # equals 3/4 for 150/150, but use a separately enclosed product.
    wrist_swivel = trig(180-U, True)[0]
    wrist_bend, bend_sine = trig(180-V, True)
    P_min = wrist_swivel.lo*wrist_bend.lo
    t_max = max(abs(backward.lo), abs(backward.hi))
    u_min = root(N(1-t_max*t_max)).lo
    sin45 = trig(45, True)[1]
    upper_fraction = trig(13, True)[0].lo*trig(43+eta, True)[1].lo
    margins = {
        "yaw_dominates_fold": yaw_lo.lo-(folded.hi+c),
        "yaw_dominates_outward_wrist": yaw_lo.lo-(wrist_floor.hi+c),
        "shell_width": outer.lo-yaw_lo.hi,
        "positive_shoulder": a*C-b,
        "double_shoulder": C-gamma.hi,
        "double_wrist": P_min-t_max,
        "gamma_above_43": trig(43, True)[0].lo-gamma.hi,
        "gamma_below_49": gamma.lo-trig(49, True)[0].hi,
        "meridional_heading": P_min*u_min-bend_sine.hi*t_max,
        "forward_projection_squared": residual,
        "forward_projection_derivative": derivative,
        "yaw_height_fraction_below_sin45": yaw_lo.lo-outer.hi*sin45.hi,
        "upper_contact_fraction_above_sin45": upper_fraction-sin45.hi,
        "maximum_shoulder_contact_angle_gap": 90-49-eta,
        "minimum_shoulder_contact_angle_gap": 43-eta,
    }
    require(min(margins.values())>0, "a universal strip or component prerequisite failed")
    lower_bounds = {key: Q(value*WIRE_GRID//1, WIRE_GRID) for key, value in margins.items()}
    require(min(lower_bounds.values())>0, "uncertain wire margin")
    return outer, {key: str(value) for key, value in lower_bounds.items()}


def check_controls(model, rows, local_radius):
    tips = control_tips()
    require(isinstance(rows, list) and len(rows)==len(tips), "missing signed controls")
    counts = {"YES": 0, "NO": 0}
    for i, (tip, row) in enumerate(zip(tips, rows, strict=True)):
        base = {"tip", "request", "method", "proof"}
        require(set(row)==(base if i<3 else base | {"ray"}) and row["tip"]==list(map(str, tip))
                and row["request"]==model.key(tip), "point proof is detached from its exact request")
        proof = row["proof"]
        if i < 3:
            require(row["method"]=="full-direction-disk" and proof["grade"]=="YES"
                    and proof["work_budget"]==DISK_POLICY["budget"]
                    and proof["depth_budget"]==DISK_POLICY["max_depth"]
                    and disk_cover.verify(model, tip, proof), "independent signed disk did not verify")
            counts["YES"] += 1
        else:
            r2 = sum(q*q for q in tip)
            require(local_radius[0]**2<r2<local_radius[1]**2
                    and row["method"]=="strict-missing-direction" and proof["strict_status"]=="NO"
                    and verify_heading(model.query(tip), row["ray"], proof),
                    "strict mixed-strip control did not verify")
            counts["NO"] += 1
    return counts


def independently_read(wire):
    try:
        packet = unseal(wire)
        require(set(packet)==KEYS and packet["schema"]==SCHEMA,
                "invalid topology receipt schema")
        model = admits(packet["physical"])
        require(model==physical_model() and packet["physical_id"]==model.identity
                and packet["domain"]==DOMAIN and packet["components"]==2
                and packet["scope"]=="whole-profile", "changed physical model, task, contacts or topology claim")
        outer, margins = check_geometry(model, packet["bounds"])
        boundary = outer.lo*1000//1
        local = (Q(boundary-2, 1000), Q(boundary-1, 1000))
        require(packet["local_cell"]=={"radius": list(map(str, local)), "prior_parameter": ["7/16", "9/16"]},
                "changed first held cell")
        counts = check_controls(model, packet["point_controls"], local)
    except (ArithmeticError, KeyError, TypeError) as error:
        raise ValueError("malformed topology proof or unsupported arithmetic") from error
    return {
        "profile": "G-02-160-150-150",
        "physical_id": model.identity,
        "components": 2,
        "scope": "whole-profile",
        "local_cell": packet["local_cell"],
        "point_controls": counts,
        "strict_margins": margins,
    }
