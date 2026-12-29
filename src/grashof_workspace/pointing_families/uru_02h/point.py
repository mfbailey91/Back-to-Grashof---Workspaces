"""Independent reader for the 02H.0 offline Typical90 point packet."""

from fractions import Fraction
from math import ceil, dist, floor, hypot, isfinite

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f1.request import physical_input
from ..uru_02f3.directions import verify_heading
from ..uru_02f3.rays import parse_ray
from ..uru_02f5d.balanced import five_axis
from ..uru_02f5e import typical_verify
from ..uru_02f5e.model import pose_receipt
from ..uru_02g2.records import encoded, unseal
from ..uru_02g5 import geometry, patches

Q = Fraction
SCHEMA = "uru.02h.point.v1"
TOLERANCE = 2e-10
FIELDS = {
    "schema", "case", "physical_id", "physical", "tip", "task", "frame", "units",
    "reach", "full_pointing", "status", "active_features", "clearance", "authority",
    "full_certificate", "missing_heading", "position_witness",
}
WITNESS_FIELDS = {"q_deg", "direction", "tip", "axis"}


def _tip(values):
    try:
        p = tuple(map(Q, values))
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        raise ValueError("point tip is not exact finite XYZ") from exc
    if len(p) != 3 or max(map(abs, p)) > 10**6:
        raise ValueError("point tip exceeds the admitted XYZ domain")
    return p


def _meridian(profile, p):
    """Resolve the physical polar branch in radial squares and retain its guard."""
    a, b, c = profile.lengths
    x, y, z = p
    r2 = x*x + y*y + z*z
    vertical = abs(z) - a
    horizontal2 = x*x + y*y
    radius2 = horizontal2 + vertical*vertical
    # The outer-circle meridian begins at z=a-b/sqrt(2). Its normal
    # displacement must lie at or above that lower diagonal ray.
    in_chart = radius2 > 0 and (vertical >= 0 or horizontal2 >= vertical*vertical)
    radial_upper = (a+b+c)**2 - r2
    full_upper = profile.outer**2 - r2
    polar_lower = radius2 - (b-c)**2
    polar_upper = (b+c)**2 - radius2

    margins = [("outer-reach", radial_upper), ("outer-full", full_upper)]
    owners = []
    if radial_upper == 0:
        owners.append("outer-reach-contact")
    if full_upper == 0:
        owners.append("outer-full-contact")
    if in_chart:
        margins.extend((("cap-inner", polar_lower), ("cap-outer", polar_upper)))
        if z >= 0:
            owners.append("positive-cap-arc")
        if z <= 0:
            owners.append("negative-cap-arc")
        if polar_lower == 0:
            owners.append("cap-inner-contact")
        if polar_upper == 0:
            owners.append("cap-outer-contact")
    clearances = [{"feature": feature, "quantity": "squared-radius-slack", "units": "model^2",
                   "enclosure": [str(slack), str(slack)]} for feature, slack in margins]
    return radial_upper, in_chart and polar_lower >= 0 and polar_upper >= 0, sorted(owners), clearances


def _wire_full(profile, p, chart):
    """Bind an ambiguous meridian readback to the submitted chart's 88-bit grade.

    Used only to distinguish OPEN from a sharper grade. All decisive results
    still require a separate physical proof from the clipped meridian reader.
    """
    grid = 2**88

    def rounded(bound):
        return I(Q(floor(grid*bound.lo), grid), Q(ceil(grid*bound.hi), grid))

    def box(name):
        return rounded(I(*map(Q, chart[name])))

    a, b, c = profile.lengths
    x, y, z = p
    X, Y, Z, C = (rounded(I.point(v)) for v in (-x, abs(y), abs(z), c))
    radius2 = sum(v*v for v in p)
    r2 = rounded(X.square()) + rounded(Y.square()) + rounded(Z.square())
    inner = r2 - rounded((box("fold") + C).square())
    if radius2 > profile.outer**2 or inner.hi < 0:
        return "NO"
    u = (b*b + c*c - x*x - y*y - (abs(z)-a)**2)/(2*b)
    h = rounded(box("cos")*X) + rounded(box("sin")*Y)
    d = rounded(box("cos")*Y) - rounded(box("sin")*X)
    if u >= c or h.hi <= 0:
        angle = "YES"
    elif d.hi <= 0 and h.lo > 0:
        angle = "NO"
    elif d.lo > 0:
        U = rounded(I.point(max(Q(0), u)))
        margin = rounded(d.square()) + rounded(U.square()) - rounded(C.square())
        angle = "YES" if margin.lo >= 0 else "NO" if margin.hi < 0 and h.lo > 0 else "OPEN"
    else:
        angle = "OPEN"
    return "OPEN" if inner.lo < 0 and angle != "NO" else angle


def _grades(physical, p, profile, radial_upper, cap_admits, chart):
    reach, full = typical_verify.read_point(physical, p)
    if radial_upper < 0:
        return "NO", "NO"
    if radial_upper == 0:
        # At full extension all three links are collinear. Use the independently
        # isolated sine half-angle to test whether that yaw is admitted.
        cosine, sine = geometry.independent_angles()
        clearance = sine.scale(p[0]) + cosine.scale(abs(p[1]))
        reach = typical_verify.nonnegative(clearance)
    if cap_admits:
        if reach == "NO":
            raise ValueError("closed polar branch conflicts with the independent meridian")
        reach = "YES"
    sharp = patches.classify(profile, p, reader=True)
    # The legacy meridian reader and the browser use lower-precision
    # enclosures than the clipped patch reader. OPEN is a lack of separation,
    # not a contradictory physical verdict. Preserve an honest unresolved
    # packet and require independent support for every decisive assertion.
    if full != "OPEN" and sharp != "OPEN" and full != sharp:
        raise ValueError("independent full-pointing readers disagree")
    if full == "OPEN":
        full = _wire_full(profile, p, chart)
        if full != "OPEN" and full != sharp:
            raise ValueError("unsupported full-pointing grade at chart precision")
    return reach, full


def _vector(value, count):
    if (not isinstance(value, list) or len(value) != count
            or any(type(x) not in (int, float) or abs(x) > 10**12 or not isfinite(x) for x in value)):
        raise ValueError("pose has nonfinite or malformed vector data")
    return value


def _replay_pose(physical, lengths, p, position, witness):
    if witness is None:
        return None
    if position == "NO" or not isinstance(witness, dict) or set(witness) != WITNESS_FIELDS:
        raise ValueError("point witness conflicts with scope or shape")
    q = _vector(witness["q_deg"], 6)
    if q[-1] != 0:
        raise ValueError("point witness must use the recorded zero-roll gauge")
    checked = pose_receipt(physical, q)
    received_axis = _vector(witness["axis"], 3)
    received_tip = _vector(witness["tip"], 3)
    received_heading = _vector(witness["direction"], 3)
    tolerance_length = TOLERANCE * float(sum(lengths))
    residual_tip = dist(checked["tip"], p)
    residual_direction = dist(checked["tool_axis"], received_heading)
    if (max(residual_tip, dist(checked["tip"], received_tip)) > tolerance_length
            or max(residual_direction, dist(checked["tool_axis"], received_axis),
                   abs(hypot(*received_heading) - 1), abs(hypot(*received_axis) - 1)) > TOLERANCE):
        raise ValueError("pose fails independent position or unit heading FK")
    return {"position": {"value": residual_tip, "quantity": "euclidean-tip-error", "units": "model"},
            "direction": {"value": residual_direction, "quantity": "unit-axis-chord-error",
                          "units": "dimensionless"},
            "stop_margin": {"value": min(checked["stop_margin_deg"]),
                            "quantity": "minimum-closed-joint-margin", "units": "degrees"}}


def _read_heading(physical, tip, block, expected):
    if block != expected:
        raise ValueError("missing direction changed the registered strict proof")
    if block is None:
        return
    try:
        proof = block["proof"]
        ray = block["ray"]
        _, _, display = parse_ray(ray)
        normalized = _vector(proof["normalized"], 3)
        if (block["tip"] != tip or proof["strict_status"] != "NO"
                or tuple(normalized) != display):
            raise ValueError("missing heading changed the physical direction")
        # Browser JSON uses integer notation for the zero and cardinal entries.
        restored = {**proof, "normalized": list(display)}
        request = physical_input({**five_axis(physical), "p": tip})
        if not verify_heading(request, ray, restored):
            raise ValueError("missing heading failed strict all-branch readback")
    except (KeyError, TypeError, ArithmeticError) as exc:
        raise ValueError("malformed missing-heading evidence") from exc


def verify_point(artifact, row, expected_tip=None):
    """Return a fresh readback using the trusted physical row and optional requested XYZ."""
    if not isinstance(artifact, dict):
        raise TypeError("point receipt must be an object")
    packet = unseal(artifact) if "sha256" in artifact else artifact
    if set(packet) != FIELDS:
        raise ValueError("unexpected or missing point receipt fields")
    physical = row["physical"]
    profile = patches.bind(physical)
    a, b, c = profile.lengths
    if not a >= b > c > 0 or profile.stops[-1] != (-360, 360):
        raise ValueError("the physical row is outside the signed cap receipt domain")
    identity = {"schema": SCHEMA, "physical_id": profile.identity, "physical": physical,
                "case": row["case"], "task": "full-pointing", "frame": "shoulder-xyz", "units": "model"}
    if encoded({key: packet[key] for key in identity}) != encoded(identity):
        raise ValueError("point receipt changed the physical request")
    p = _tip(packet["tip"])
    if list(map(str, p)) != packet["tip"] or expected_tip is not None and _tip(expected_tip) != p:
        raise ValueError("point receipt changed the exact authored tip")
    radius, cap, features, clearance = _meridian(profile, p)
    reach, full = _grades(physical, p, profile, radius, cap, row["chart"])
    if (packet["reach"], packet["full_pointing"]) != (reach, full):
        raise ValueError("point receipt changed an independent physical grade")
    if packet["active_features"] != features or packet["clearance"] != clearance:
        raise ValueError("point receipt changed physical feature or typed clearance")
    certificate = patches.describe(physical) if full == "YES" else None
    if encoded(packet["full_certificate"]) != encoded(certificate):
        raise ValueError("full pointing certificate was lost, changed or forged")
    block = next((proof for proof in row["blocked"] if proof["tip"] == packet["tip"]), None)
    if block is not None and full == "YES":
        raise ValueError("full pointing and strict heading evidence conflict")
    authority = {"reach": "typical90-closed-cap-and-meridian.v1",
                 "full_pointing": "typical90-closed-radial-angular.v1",
                 "missing_heading": "strict-all-branches.v1" if block is not None else None}
    if packet["authority"] != authority:
        raise ValueError("point receipt changed the scientific authority")
    _read_heading(physical, packet["tip"], packet["missing_heading"], block)
    residuals = _replay_pose(physical, profile.lengths, p, reach, packet["position_witness"])
    incomplete = "OPEN" in (reach, full) or reach == "YES" and residuals is None
    status = "INCOMPLETE" if incomplete else "COMPLETE"
    if packet["status"] != status:
        raise ValueError("point receipt changed its verification status")
    description = f"Positional reach {reach}. Full pointing {full}."
    if reach == "YES" and residuals is None:
        description += " The analytical reach proof reopened. A legal pose was not recovered."
    if block is not None:
        description += " The supplied counterheading is excluded across the admitted branches."
    return {**identity, "schema": "uru.02h.point-readback.v1", "tip": packet["tip"], "reach": reach,
            "full_pointing": full, "status": status, "active_features": features,
            "clearance": clearance, "missing_heading": block, "residuals": residuals,
            "description": description}
