"""Exact length law and constructive upper-axis certificate for the admitted KUKA model."""

from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache
from math import acos, atan2, cos, degrees, dist, hypot, isfinite, isqrt, pi, radians, sin

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f._predicate_math import root as independent_root
from ..uru_02f._predicate_math import trig
from ..uru_02g2 import records
from . import screws
from .model import LENGTHS_MM, STOPS_DEG, physical_id

P = I.point
CRITICAL = "C*"
AXIAL_CONTACT = "R*"
LOWER = "m+c"
UPPER = "X-c"
SCHEMA = "pointing.06k2.axial-length-proof.v1"
LONG_SCHEMA = "pointing.06k2.long-tool-obstruction.v1"
WITNESS_SCHEMA = "pointing.06k2.axial-witness.v1"
GRID = 2**192


@dataclass(frozen=True)
class Thresholds:
    elbow_floor: I
    inward_ceiling: I
    critical: I
    contact_height: I
    cosine_50: I


def _sqrt(value):
    if value.lo < 0:
        raise ValueError("negative squared geometric bound")

    def floor(v):
        return Q(isqrt((v.numerator*GRID*GRID)//v.denominator), GRID)

    low, high = floor(value.lo), floor(value.hi)
    return I(low, high if high*high == value.hi else high+Q(1,GRID))


def _half_cosine_polynomial(value):
    return 4*(4*value**3-3*value)**2-3


def _isolate_cosine_50():
    # cos(50°) is in (cos(60°), cos(45°)) ⊂ (1/2,3/4).
    # 4t³−3t is negative and strictly increasing there, so
    # 4(4t³−3t)²−3 is strictly decreasing with a unique root.
    lower, upper = Q(1,2), Q(3,4)
    for _ in range(192):
        midpoint = (lower+upper)/2
        sign = _half_cosine_polynomial(midpoint)
        if sign == 0:
            return I(midpoint, midpoint)
        if sign > 0:
            lower = midpoint
        else:
            upper = midpoint
    return I(lower, upper)


def _from_angles(cosine_50, sine_50_squared, square_root):
    a, b = LENGTHS_MM
    elbow = square_root(P(a*a+b*b-a*b))
    inward = cosine_50.scale(b)+square_root(P(a*a)-sine_50_squared.scale(b*b))
    return Thresholds(elbow, inward, (inward-elbow).scale(Q(1, 2)), (inward+elbow).scale(Q(1, 2)),
                      cosine_50)


@lru_cache(maxsize=1)
def thresholds():
    cosine = _isolate_cosine_50()
    return _from_angles(cosine, P(1)-cosine.square(), _sqrt)


@lru_cache(maxsize=1)
def _independent_thresholds():
    cosine, sine = trig(Q(50), True)
    return _from_angles(cosine, sine.square(), independent_root)


def _proof_guard(bound):
    a, b = LENGTHS_MM
    stops = ((-170,170),(-120,120),(-170,170),(-120,120),(-170,170),(-130,130),(-170,170))
    if tuple(STOPS_DEG) != stops or not a > b > 0:
        raise ValueError("length law is outside the admitted symmetric model")
    m, x, c = bound.elbow_floor, bound.inward_ceiling, bound.critical
    m2 = a*a+b*b-a*b
    sine_8 = trig(Q(8), True)[1]
    guards = {
        "positive_inner_wrist_radius":m.lo > a-b,
        "positive_axial_band":m.hi < x.lo < x.hi < a+b,
        "critical_in_scope":0 < c.lo <= c.hi < m.lo,
        "elbow_angle_monotonic":m2 > a*a-b*b,
        "forearm_angle_strictly_below_ninety":m2+b*b-a*a > 0,
        "upper_link_triangle_angle_below_sixty":m2+a*a-b*b > a*m.hi,
        "wrist_polar_angle_below_eight":c.hi/(m.lo+c.hi) < sine_8.lo,
        "prefix_plane_representative_legal":STOPS_DEG[0][0] <= -90 <= 90 <= STOPS_DEG[0][1],
        "coaxial_gauge_legal":all(STOPS_DEG[j][0] <= 0 <= STOPS_DEG[j][1] for j in (2,4,6)),
    }
    if not all(guards.values()):
        raise ValueError("a strict analytic guard for the upper-axis proof failed")
    return guards, sine_8


def _tool(tool_mm, bound):
    if isinstance(tool_mm, str) and tool_mm.startswith(CRITICAL):
        suffix = tool_mm[len(CRITICAL):]
        if suffix and suffix[0] not in "+-":
            raise ValueError("symbolic critical perturbation requires an explicit sign")
        offset = Q(suffix or 0)
        label = CRITICAL if offset == 0 else CRITICAL+("+" if offset > 0 else "")+str(offset)
        enclosure = bound.critical+P(offset)
    else:
        value = Q(tool_mm)
        label, enclosure = str(value), P(value)
    if enclosure.hi < 0 or enclosure.lo >= bound.elbow_floor.hi:
        return label, enclosure, "UNSUPPORTED"
    if enclosure.lo < 0 or enclosure.hi >= bound.elbow_floor.lo:
        return label, enclosure, "OPEN"
    return label, enclosure, "IN_SCOPE"


def _law(tool_mm, bound):
    label, tool, self_scope = _tool(tool_mm, bound)
    m, x = bound.elbow_floor, bound.inward_ceiling
    if self_scope != "IN_SCOPE":
        return label, tool, self_scope, None
    if label == CRITICAL:
        contact = bound.contact_height
        return label, tool, "NONEMPTY", (contact, contact)
    necessary = m+tool, x-tool
    if label.startswith(CRITICAL):
        return label, tool, "NONEMPTY" if Q(label[len(CRITICAL):]) < 0 else "EMPTY", necessary
    decision = ("EMPTY" if tool.lo > bound.critical.hi else
                "NONEMPTY" if tool.hi < bound.critical.lo else "OPEN")
    return label, tool, decision, necessary


def length_law(tool_mm):
    """Decide existence and retain the exact upper-axis interval for the known model."""
    label, tool, status, necessary = _law(tool_mm, thresholds())
    if necessary:
        interval = {
            "lower":{"expression":AXIAL_CONTACT if label == CRITICAL else LOWER,
                     "enclosure_mm":necessary[0].json()},
            "upper":{"expression":AXIAL_CONTACT if label == CRITICAL else UPPER,
                     "enclosure_mm":necessary[1].json()},
        }
    else:
        interval = None
    return {"tool_mm":label, "tool_enclosure_mm":tool.json(), "status":status,
            "necessary_radius_mm":interval, "positive_axis_bounds_mm":interval if status == "NONEMPTY" else None,
            "positive_axis_shape":("singleton" if label == CRITICAL else "closed-interval") if status == "NONEMPTY"
            else "empty" if status == "EMPTY" else "unresolved",
            "scope":"Static full pointing with admitted KUKA stops, rigid links and no collisions"}


def axis_grade(tool_mm, radius_mm):
    """Separate a rational radius from the certified positive-axis boundaries."""
    bound = thresholds()
    label, _, status, endpoints = _law(tool_mm, bound)
    authored = radius_mm if radius_mm in (AXIAL_CONTACT, LOWER, UPPER) else str(Q(radius_mm))
    if status not in {"NONEMPTY", "EMPTY"}:
        verdict = "OPEN"
        inequality = "length proof is outside its separated scope"
    elif status == "EMPTY":
        verdict, inequality = "NO", "opposed radial constraints are disjoint"
    elif authored in (AXIAL_CONTACT, LOWER, UPPER):
        verdict, inequality = "YES", "exact closed positive-axis event"
    else:
        value = Q(authored)
        low, high = endpoints
        if value < 0:
            verdict, inequality = "OPEN", "negative axis outside the constructive scope"
        elif value < low.lo or value > high.hi:
            verdict, inequality = "NO", "fails a necessary radial inequality"
        elif low.hi <= value <= high.lo:
            verdict, inequality = "YES", "within the certified upper-axis interval"
        else:
            verdict, inequality = "OPEN", "radial comparison not separated"
    return {"tool_mm":label, "axis_height_mm":authored, "status":verdict, "basis":inequality}


def _frame_parameters(tool_mm, radius_mm):
    bound = thresholds()
    _, tool, _, endpoints = _law(tool_mm, bound)
    radius = (bound.contact_height if radius_mm == AXIAL_CONTACT else
              endpoints[0] if radius_mm == LOWER else endpoints[1] if radius_mm == UPPER else P(Q(radius_mm)))
    return tool, radius


def _source_ray(values):
    ray = tuple(map(Q, values))
    if len(ray) != 3 or not any(ray):
        raise ValueError("the requested direction requires a nonzero three-component ray")
    scale = max(map(abs, ray))
    coordinate = tuple(float(value/scale) for value in ray)
    length = hypot(*coordinate)
    return ray, tuple(value/length for value in coordinate)


def _recorded_contacts(law, ray):
    label, authored = law["tool_mm"], law["axis_height_mm"]
    if law["status"] != "YES":
        return []
    on_lower = authored == LOWER or label == CRITICAL
    on_upper = authored == UPPER or label == CRITICAL
    cardinal = ray[0] == ray[1] == 0
    result = []
    if on_lower and (label == "0" or cardinal and ray[2] > 0):
        result.append("elbow-floor")
    if on_upper and cardinal and ray[2] < 0:
        result.append("wrist-inward-stop")
    return result


def _floating_values(tool, radius):
    return float((tool.lo+tool.hi)/2), float((radius.lo+radius.hi)/2)


def _independent_fk(q, c, height, direction):
    if not all(lo <= angle <= hi for angle, (lo, hi) in zip(q, STOPS_DEG, strict=True)):
        return None
    pose = screws.forward(q, tool_mm=c)
    tip_error = dist(pose.tip, (0.,0.,height))
    direction_error = dist(pose.direction, direction)
    if tip_error > 1e-8 or direction_error > 1e-10:
        return None
    return {"tip_mm":pose.tip.tolist(), "unit_direction":pose.direction.tolist(),
            "tip_error_mm":tip_error, "direction_error":direction_error,
            "evidence_type":"finite independent screw-axis FK readback"}


def _law_of_cosines_values(s):
    a, b = LENGTHS_MM
    return (s*s+a*a-b*b)/(2*s*a), (s*s+b*b-a*a)/(2*s*b)


def _construct_pose(contacts, q1, q7, tool, radius, direction):
    c, rho = _floating_values(tool, radius)
    x, y, z = direction
    if q1 is None:
        u = degrees(atan2(y, x)) if x or y else 0.
        if u > 90:
            u -= 180
        elif u < -90:
            u += 180
    else:
        u = float(q1)
    if not STOPS_DEG[0][0] <= u <= STOPS_DEG[0][1] or not STOPS_DEG[6][0] <= q7 <= STOPS_DEG[6][1]:
        return None, "chosen prefix or roll outside the original stop"
    cos_u, sin_u = cos(radians(u)), sin(radians(u))
    h, lateral = x*cos_u+y*sin_u, -x*sin_u+y*cos_u
    if abs(lateral) > 1e-12:
        return None, "chosen prefix plane does not contain the requested heading"
    wz, wx = rho-c*z, -c*h
    s = hypot(wz, wx)
    theta, delta = atan2(wx, wz), atan2(h, z)
    diff = delta-theta
    beta = (diff+pi) % (2*pi)-pi
    sigma = -1 if beta < 0 else 1
    ca, cg = _law_of_cosines_values(s)
    if not -1 <= ca <= 1 or not -1 <= cg <= 1:
        return None, "rounded inverse cosine arguments are unresolved"
    alpha, gamma = acos(ca), acos(cg)
    q = [u, degrees(sigma*alpha-theta), 0., degrees(sigma*(alpha+gamma)),
         0., degrees(sigma*gamma-beta), float(q7)]
    if "elbow-floor" in contacts:
        q[3] = float(120*sigma)
    if "wrist-inward-stop" in contacts:
        q[5] = float(-130*sigma)
    return q, None


def axial_witness(tool_mm, radius_mm, direction, *, q1_deg=None, q7_deg=0):
    """Construct a legal representative of the proven upper-axis all-heading family."""
    if (q1_deg is not None and not isfinite(q1_deg)) or not isfinite(q7_deg):
        raise ValueError("requested joints must be finite")
    law = axis_grade(tool_mm, radius_mm)
    ray, unit = _source_ray(direction)
    contacts = _recorded_contacts(law, ray)
    record = {"schema":WITNESS_SCHEMA, "physical_id":physical_id(), "analytic":law,
              "heading_ray":list(map(str, ray)), "requested_prefix_deg":q1_deg, "requested_roll_deg":q7_deg,
              "contacts":contacts, "q_deg":None, "fk":None,
              "status":law["status"], "numeric_issue":None}
    if law["status"] != "YES":
        return record
    tool, height = _frame_parameters(tool_mm, radius_mm)
    q, issue = _construct_pose(contacts, q1_deg, q7_deg, tool, height, unit)
    if q is None:
        return {**record,"status":"OPEN","numeric_issue":issue}
    fk = _independent_fk(q, *_floating_values(tool, height), unit)
    if fk is None:
        return {**record,"status":"OPEN","numeric_issue":"rounded pose failed strict stop or FK readback"}
    return {**record, "q_deg":q, "fk":fk, "status":"WITNESSED"}


def reopen_witness(saved, *, expected_ray=None):
    """Independently reopen a numerical pose against the exact request and original stops."""
    fields = {"schema", "physical_id", "analytic", "heading_ray", "requested_prefix_deg",
              "requested_roll_deg", "contacts", "q_deg", "fk", "status", "numeric_issue"}
    if set(saved) != fields:
        raise ValueError("changed axial witness schema fields")
    law = saved["analytic"]
    tool, height = law["tool_mm"], law["axis_height_mm"]
    ray, heading = _source_ray(saved["heading_ray"])
    if expected_ray is not None and tuple(map(Q, expected_ray)) != ray:
        raise ValueError("axial witness changed the exact requested ray")
    if (saved["schema"] != WITNESS_SCHEMA or saved["physical_id"] != physical_id()
            or law != axis_grade(tool, height) or saved["contacts"] != _recorded_contacts(law, ray)):
        raise ValueError("changed analytical axial witness identity")
    if saved["status"] != "WITNESSED":
        if saved != axial_witness(tool, height, ray, q1_deg=saved["requested_prefix_deg"],
                                  q7_deg=saved["requested_roll_deg"]):
            raise ValueError("changed unresolved or excluded axial witness")
        return saved
    q = saved["q_deg"]
    if (law["status"] != "YES" or not isinstance(q, list) or len(q) != 7
            or not all(isinstance(v, (int,float)) and isfinite(v) for v in q)):
        raise ValueError("malformed or unsupported axial witness pose")
    if (q[6] != saved["requested_roll_deg"] or
            saved["requested_prefix_deg"] is not None and q[0] != saved["requested_prefix_deg"]):
        raise ValueError("axial witness did not replay requested joints")
    if ("elbow-floor" in saved["contacts"] and abs(q[3]) != 120 or
            "wrist-inward-stop" in saved["contacts"] and abs(q[5]) != 130):
        raise ValueError("axial witness lost an exact closed joint contact")
    reread = _independent_fk(q, *_floating_values(*_frame_parameters(tool, height)), heading)
    if reread is None or reread != saved["fk"] or saved["numeric_issue"] is not None:
        raise ValueError("axial witness failed independent FK or changed its measurement")
    return saved


def off_axis_counterexample():
    """A rational required direction blocked by the shoulder cap inside the radial window."""
    a, b = LENGTHS_MM
    direction = (Q(40,401), Q(0), Q(-399,401))
    radius, c = Q(450), Q(40)
    tip = tuple(radius*x for x in direction)
    inward = tuple(-x for x in direction)
    wrist = tuple(p-c*d for p,d in zip(tip, inward, strict=True))
    s = radius+c
    k = (s*s+a*a-b*b)/2
    z_upper = k*direction[2]/s+a*direction[0]
    bound = thresholds()
    if (sum(x*x for x in direction) != 1 or not bound.elbow_floor.hi+c < radius < bound.inward_ceiling.lo-c
            or z_upper >= -Q(a,2)):
        raise ValueError("off-axis all-elbow counterexample did not separate")
    return {"tool_mm":str(c), "tip_mm":list(map(str,tip)), "radius_mm":str(radius),
            "required_inward_ray":list(map(str,inward)), "wrist_mm":list(map(str,wrist)),
            "elbow_z_upper_mm":str(z_upper), "shoulder_cap_floor_mm":str(-Q(a,2)),
            "radial_necessary_window":"STRICT_INTERIOR", "direction":"NO", "full_pointing":"NO",
            "proof":"E parallel center is (k/s) times the wrist unit vector. The perpendicular component has "
                    "length at most a. Its Z projection is bounded by a times the transverse wrist unit component."}


def theorem_packet():
    """Emit exact inequalities separately from any finite FK tests."""
    bound = thresholds()
    guards, sine = _proof_guard(bound)
    examples = [length_law(value) for value in (0,40,60,61,118,CRITICAL,CRITICAL+"-1/1000",CRITICAL+"+1/1000")]
    return records.sealed({
        "schema":SCHEMA, "physical_id":physical_id(),
        "authority":"Closed-stop geometric construction and outward rational interval guards",
        "m_mm":bound.elbow_floor.json(), "X_mm":bound.inward_ceiling.json(),
        "C_star_mm":bound.critical.json(), "R_star_mm":bound.contact_height.json(),
        "cosine_50_enclosure":bound.cosine_50.json(), "sine_8_enclosure":sine.json(),
        "cosine_50_isolation":"unique root of 4(4t³−3t)²−3 on (1/2,3/4)",
        "positive_X_isolation":"unique positive root of s²−2b cos(50°)s+b²−a²=0",
        "radial_condition":"m+c ≤ ||p|| ≤ X−c for any full-pointing tip",
        "existence_condition":"0 ≤ c < m admits some full-pointing tip exactly when c ≤ C*",
        "positive_axis_condition":"Every upper-axis radius in [m+c,X−c] has all headings",
        "joint_formula":"q1 fixes the direction plane; q2=σ α−θ; q3=0; q4=σ(α+γ); q5=0; q6=σ γ−β; q7 free",
        "strict_guards":guards, "nominal_and_virtual_tools":examples,
        "off_axis_counterexample":off_axis_counterexample(),
    })


def reopen_theorem(saved):
    """Check the packet and use independent Taylor constants and squared guards."""
    records.unseal(saved)
    if records.encoded(saved) != records.encoded(theorem_packet()):
        raise ValueError("changed axial length-law packet")
    independent = _independent_thresholds()
    _proof_guard(independent)
    for field, value in (("m_mm",independent.elbow_floor), ("X_mm",independent.inward_ceiling),
                         ("C_star_mm",independent.critical), ("R_star_mm",independent.contact_height)):
        lo, hi = map(Q, saved[field])
        if not value.lo <= lo <= hi <= value.hi:
            raise ValueError("independent Taylor/squared readback did not enclose the algebraic root")
    if (independent.critical.lo <= 60 or independent.critical.hi >= 61
            or independent.elbow_floor.lo+118 <= independent.inward_ceiling.hi-118):
        raise ValueError("independent opposed direction controls did not separate")
    off_axis = _reopen_off_axis(saved["off_axis_counterexample"], independent)
    return {"schema":"pointing.06k2.axial-proof-readback.v1",
            "theorem_sha256":saved["sha256"], "status":"ACCEPT",
            "independent_taylor_enclosure":{"m_mm":independent.elbow_floor.json(),
                                             "X_mm":independent.inward_ceiling.json(),
                                             "C_star_mm":independent.critical.json(),
                                             "R_star_mm":independent.contact_height.json()},
            "independent_off_axis_circle":off_axis,
            "finite_witnesses_used_to_certify_coverage":0}


def _reopen_off_axis(saved, bound):
    # Compare the exact circle's Z extent, independently of the producer's |E_perp| <= a bound.
    a, b = LENGTHS_MM
    rho, tool = Q(saved["radius_mm"]), Q(saved["tool_mm"])
    tip, direction = (tuple(map(Q, saved[key])) for key in ("tip_mm", "required_inward_ray"))
    wrist = tuple(p-tool*d for p, d in zip(tip, direction, strict=True))
    s = rho+tool
    if (sum(d*d for d in direction) != 1 or tip != tuple(-rho*d for d in direction)
            or wrist != tuple(map(Q, saved["wrist_mm"]))
            or not bound.elbow_floor.hi+tool < rho < bound.inward_ceiling.lo-tool):
        raise ValueError("off-axis independent request or radial interval failed")
    k = (s*s+a*a-b*b)/2
    center_z = k*wrist[2]/(s*s)
    cap_gap = -Q(a, 2)-center_z
    circle_radius_squared = a*a-k*k/(s*s)
    z_extent_squared = circle_radius_squared*(1-(wrist[2]/s)**2)
    if cap_gap <= 0 or z_extent_squared < 0 or cap_gap**2 <= z_extent_squared:
        raise ValueError("off-axis independently reconstructed elbow circle could cross the shoulder cap")
    return {"status":"NO", "circle_center_z_mm":str(center_z),
            "squared_cap_gap_mm2":str(cap_gap**2), "squared_z_extent_mm2":str(z_extent_squared)}


def long_tool_packet():
    """Seal the separate all-space obstruction on the closed c ≥ m domain."""
    bound = thresholds()
    guards = _long_tool_guards(bound)
    if not all(guards.values()):
        raise ValueError("long-tool obstruction hypotheses did not verify")
    return records.sealed({
        "schema":LONG_SCHEMA,
        "physical_id":physical_id(),
        "authority":"all-space obstruction via a direction placing the wrist on the lower axis",
        "scope":"c ≥ m (including equality)",
        "status":"EMPTY",
        "m_mm":bound.elbow_floor.json(),
        "X_mm":bound.inward_ceiling.json(),
        "opposed_direction_constraints":"ρ+c ≤ X and |ρ−c| ≥ m",
        "upper_branch_rejection":"ρ ≥ c+m implies ρ+c ≥ 2c+m ≥ 3m > X",
        "lower_branch_geometry":"ρ ≤ c−m; choose d_xy=p_xy/c and d_z=+sqrt(1−|p_xy|²/c²)",
        "resulting_wrist":"w_xy=0 and w_z≤ρ−c≤−m",
        "all_elbow_obstruction":"E_z=−(s²+a²−b²)/(2s)≤−(m²+a²−b²)/(2m)<−a/2",
        "strict_guards":guards,
    })


def _long_tool_guards(bound):
    a, b = LENGTHS_MM
    m = bound.elbow_floor
    m2 = a*a+b*b-a*b
    return {
        "disjoint_upper_radial_branch":3*m.lo > bound.inward_ceiling.hi,
        "downward_elbow_projection_monotone":m2 > a*a-b*b,
        "strict_shoulder_obstruction_at_m":m2+a*a-b*b > a*m.hi,
    }


def reopen_long_tool(saved):
    """Reopen the long-tool proof with independent trigonometry and squared checks."""
    records.unseal(saved)
    if records.encoded(saved) != records.encoded(long_tool_packet()):
        raise ValueError("changed long-tool obstruction packet")
    a,b = LENGTHS_MM
    m2 = a*a+b*b-a*b
    independent = _independent_thresholds()
    _proof_guard(independent)
    # Direct squared comparisons avoid rounding the two critical inequalities.
    if (not a > b > 0 or m2 <= (a*a-b*b)
            or 9*m2 <= independent.inward_ceiling.hi**2
            or (m2+a*a-b*b)**2 <= a*a*m2):
        raise ValueError("independent long-tool obstruction failed")
    return {
        "schema":"pointing.06k2.long-tool-readback.v1",
        "theorem_sha256":saved["sha256"],
        "status":"ACCEPT",
        "scope":saved["scope"],
        "checked_phi":"If s=c√(1−|p_xy|²/c²)−p_z, then s≥c−ρ by the reverse triangle inequality",
        "finite_witnesses_used_to_certify_exclusion":0,
    }
