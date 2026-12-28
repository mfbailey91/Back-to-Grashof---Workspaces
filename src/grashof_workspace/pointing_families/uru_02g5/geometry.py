"""Independent geometry challenges kept out of the analytical segment solver."""

from fractions import Fraction as Q
from itertools import product
from math import asin, pi

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f1.request import physical_input
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5d.balanced import five_axis
from ..uru_02f5e.typical_verify import read_point
from . import fidelity, patches

P = I.point


def independent_angles():
    """Reconstruct the rear angle from the monotone sine triple angle."""
    lo, hi = Q(1, 8), Q(1, 4)
    for _ in range(242):
        m = (lo+hi)/2
        if 3*m-4*m**3 < Q(1, 2):
            lo = m
        else:
            hi = m
    sine = I(lo, hi)
    return patches.clipped_sqrt(P(1)-sine.square()), sine


def onset(physical):
    """Discharge the closed equatorial contact and its signed chart guards."""
    profile = patches.bind(physical)
    a, b, c = profile.lengths
    C, S = independent_angles()
    x, y = C.scale(b)-P(c), S.scale(b)
    window = Q(3, 10)
    seam_y = x*S*I(1/C.hi, 1/C.lo)
    radial = P(a*a)+x.square()
    # Rear cap up to the signed yaw boundary, closed on both sides.
    rear_equatorial_clearance = C.scale(b-c)-x
    # At the contact both strict middle guards must survive algebraic rounding.
    h, d = C*x+S*y, -S*x+C*y
    u = (P(b*b+c*c)-x.square()-y.square()).scale(Q(1, 2*b))
    if (x.lo<=0 or not 0<seam_y.lo<=seam_y.hi<y.lo<=y.hi<window
            or rear_equatorial_clearance.lo<=0
            or not 0<d.lo<=d.hi<c or not 0<u.lo<=u.hi<c or h.lo<=0
            or radial.lo<=profile.inner.square().hi or radial.hi+window**2>=profile.outer**2):
        raise ValueError("failed equatorial contact domain")
    # The rear cap is valid through the yaw seam. On the lateral side
    # u stays positive and the active factor has sign (Y-bS)^2. If u>=c,
    # the radial shell alone suffices and the active chart is redundant.
    window_u = (P(b*b+c*c-window**2)-x.square()).scale(Q(1,2*b))
    window_d = C.scale(window)-S*x
    if window_u.lo<=0 or window_d.hi>=c:
        raise ValueError("contact extends beyond the guarded equatorial branch")
    return {"physical_id": profile.identity, "abs_z": str(a), "abs_y": ["0", str(window)],
            "X": x.json(), "Y": y.json(), "symbolic_X": "b*cos(10 deg)-c",
            "symbolic_Y": "b*sin(10 deg)", "lateral_residual": "(Y-b*sin(10 deg))^2",
            "contact_dimension": 0, "legal_interval_dimension": 1, "isolated_contact": False,
            "rear_join_clearance": rear_equatorial_clearance.json(),
            "local_middle_d": d.json(), "local_middle_u": u.json(),
            "signed_copies": [list(signs) for signs in product((-1,1), repeat=2)],
            "status": "ACCEPT"}


def parameter_controls(physical):
    """Cross-check finite construction points at both joins and in the middle."""
    profile = patches.bind(physical)
    a, b, c = profile.lengths
    C, S = (float((angle.lo+angle.hi)/2) for angle in independent_angles())
    rows = []
    for sy, sz in product((-1, 1), repeat=2):
        for label, psi, cp, sp in (
                ("rear-join", 0., Q(1), Q(0)), ("middle-lateral", asin(.6), Q(4,5), Q(3,5)),
                ("low-join", pi/2, Q(0), Q(1))):
            x, y, z = patches.middle_point(physical, psi, 0., sy, sz)
            rho, d = b-c*cp, c*sp
            radius2 = rho*rho+d*d+a*a
            u = (b*b+c*c-rho*rho-d*d)/(2*b)
            if not (profile.inner.square().hi<radius2<profile.outer**2 and rho>0 and 0<=d<=c
                    and u==c*cp and (rho-b)**2+d*d==c*c):
                raise ValueError("symbolic parameter point is outside its closed primitive domain")
            exact_rho,exact_d,exact_u = map(str,(rho,d,u))
            a_f,b_f,c_f,rho,d = map(float,(a,b,c,rho,d))
            radial_clearance = min((x*x+y*y+z*z)**.5-float(profile.inner.hi),
                                   float(profile.outer)-(x*x+y*y+z*z)**.5)
            offset = min(c_f/10000, radial_clearance/16)
            if not 0<offset or abs((C*x-S*abs(y)+b_f)**2+(S*x+C*abs(y))**2-c_f*c_f)>1e-13:
                raise ValueError("constructed patch exceeds its sampled residual or guard")
            probes = []
            for sign in (1, -1):
                rr, dd = (rho, d+sign*offset) if label=="low-join" else (rho-sign*offset, d)
                tip = tuple(map(Q, map(str, (-C*rr+S*dd, sy*(S*rr+C*dd), sz*a_f))))
                reach, full = read_point(physical, tip)
                expected = "YES" if sign==1 else "NO"
                if full != expected:
                    raise ValueError("independent point disagrees with the signed parameter offset")
                probes.append({"tip": list(map(str,tip)), "reach": reach, "full": full})
            rows.append({"primitive": label, "sign_y": sy, "sign_z": sz, "finite_tip": [x,y,z],
                         "sample_only": True, "offset": offset, "side_probes": probes,
                         "rounded_tip_original_full": read_point(physical, (str(x),str(y),str(z)))[1],
                         "symbolic_contact": {"rho":exact_rho,"d":exact_d,"u":exact_u,"full":"YES"}})
    return rows


def gap_request(physical, tip):
    return physical_input({**five_axis(physical), "p": list(map(str,tip))})


def gap_witnesses(physical, *, saved=None):
    profile = patches.bind(physical)
    x, z = -Q(99,100), profile.a
    packet = fidelity.typed_cut(physical,(x,0,z),(x,Q(3,10),z))
    left, right = fidelity.roots(packet)
    y = Q(3,10)*(sum(left)+sum(right))/4  # rational point in the middle of the two enclosures
    observations = []
    controls = ((y,(99,-15,0),"YES"), (y,(1,0,0),"NO"), (y,(-1,0,0),"YES"),
                (Q(3,20),(99,-15,0),"NO"))
    for index,(position,ray,grade) in enumerate(controls):
        tip = (x,position,z)
        if read_point(physical,tip) != ("YES","NO"):
            raise ValueError("gap heading check detached from point conditions")
        q = gap_request(physical, tip)
        proof = heading(q,ray) if saved is None else saved[index]["strict_proof"]
        if (proof["strict_status"]!=grade or not verify_heading(q,ray,proof)
                or (grade == "YES" and not proof["witness"])):
            raise ValueError("gap heading did not reopen with a strict certificate")
        observations.append({"tip": list(map(str,tip)), "direction": list(ray), "reach": "YES", "full": "NO",
                             "claim": grade, "strict_proof": proof})
    return observations


def controls(physical, *, saved=None):
    a, _, _ = patches.bind(physical).lengths
    x, y = -Q(99,100), Q(3,10)
    plane = [fidelity.typed_cut(physical,(x,0,z),(x,y,z)) for z in (a-Q(1,50), a+Q(1,50))]
    for candidate in plane:
        intervals = candidate["intervals"]
        if (candidate["status"]!="ACCEPT" or len(intervals)!=2
                or intervals[0]["finish_features"]!=["rear-cap"]
                or intervals[1]["start_features"]!=["middle-lateral"]):
            raise ValueError("held-out off-plane cut lost clipped rear and lateral events")
    # The companion near-contact request retains two separated endpoint
    # brackets even though its physical positive span is very small.
    near = -1+Q(1,10**24)
    segments = [((-1,Q(1,10**10),a),(-Q(4,5),Q(1,10**10),Q(19,10))),
                ((near,0,Q(7,5)),(near,0,Q(9,5)))]
    endpoint = [fidelity.typed_cut(physical,*edge) for segment in segments
                for edge in (segment,segment[::-1])]
    if any(row["status"]!="ACCEPT" or len(row["intervals"])!=1 or row["contacts"] for row in endpoint):
        raise ValueError("clipping challenge lost positive one-dimensional extent")
    body = {"equatorial_contact": onset(physical), "signed_parameter_controls": parameter_controls(physical),
            "off_plane": plane, "clipping_and_near_contact": endpoint,
            "direction_challenges": gap_witnesses(physical,saved=saved["direction_challenges"] if saved else None)}
    if saved and body!=saved:
        raise ValueError("detached held-out geometry evidence")
    return body
