"""Publication checks for exact negative-sheet fixed-radius specimens."""
from fractions import Fraction

from ..uru_02f3.directions import verify_heading
from ..uru_02f5c import boundary, verify_disk


def active_margins(radius, disk_pair, upper, outside=None):
    """Directed signed slacks of the strict witness and its shoulder crossing."""
    a, b = (boundary.P(Fraction(v)) for v in disk_pair)
    a2, _, q, t, _, _ = boundary.wrist_frame(radius, a)
    circle = boundary.ONE - a2 - b.square()
    parallel = q*a + t*b
    perpendicular = t*a - q*b
    pitch_distance = boundary.I(
        max(0, perpendicular.lo, -perpendicular.hi),
        max(abs(perpendicular.lo), abs(perpendicular.hi)),
    )
    pitch = boundary.sin(15) - pitch_distance
    yaw = parallel.square()*boundary.sin(15).square() - circle*boundary.cos(15).square()
    result = {"circumference_interior_A2_B2":circle.json(),"opposing_wrist_forward":parallel.json(),
              "opposing_alternate_pitch_slack":pitch.json(),"opposing_principal_yaw_slack_squared":yaw.json()}
    if outside:
        outside_z=abs(Fraction(outside["tip"][2]))
        result["outside_shoulder_crossing_clearance"]=str(outside_z-upper)
    return result


def specimen(proof, radius):
    x,y,z=map(Fraction,proof["tip"])
    if x>=0 or x*x+y*y+z*z != radius**2:
        raise ValueError("section specimen does not have the claimed radius and negative-X sheet")
    if (boundary.sin(13).scale(-x)-boundary.cos(13).scale(abs(y))).lo < boundary.C:
        raise ValueError("section specimen is outside the admitted closed yaw wedge")
    # check_radius establishes the radial shell over this sheet through the
    # interval-authorized upper radius calculation.
    return boundary.profile((x,y,z)),abs(z)


def certify_section(proof):
    """Open the bracket and its exact inside-outside evidentiary specimens."""
    if proof["status"]=="OPEN":
        return proof
    radius,lower,upper=map(Fraction,(proof["radius"],proof["lower"],proof["upper"]))
    clip=boundary.check_radius(radius)
    if type(proof["width"]) is not float or proof["width"]!=float(upper-lower) or lower>upper:
        raise ValueError("fixed-radius width differs from exact endpoints")
    if proof["yaw_maximum_height"]!=clip.json():
        raise ValueError("fixed-radius yaw ceiling differs from directed geometry")
    if (proof["status"]!="VERIFIED" or
            boundary.check_strict_pair(radius,*map(Fraction,proof["strict_upper_witness"])).hi!=upper):
        raise ValueError("fixed-radius upper witness or closed threshold changed")
    boundary.verify_partition(radius,lower,proof["partition"])
    inside=proof["inside"]
    query, height=specimen(inside,radius)
    if (height>lower or inside["readback"] is not True or inside["disk"]["strict_status"]!="YES"
            or not verify_disk.verify(query,inside["disk"])):
        raise ValueError("fixed-radius inside disk at claimed side did not reopen")
    outside=proof["outside"]
    if outside is None:
        # Even an exact equality here cannot attain a strictly larger z.
        if lower<clip.hi:
            raise ValueError("missing outside ray for observable or unresolved crossing")
        if proof.get("outside_domain_reason") not in (None,"yaw ceiling at or below the proved inner threshold"):
            raise ValueError("unsupported missing outside specimen reason")
    else:
        query,height=specimen(outside,radius)
        if (not upper<height or outside["verification"]["strict_status"]!="NO"
                or not verify_heading(query,outside["ray"],outside["verification"])):
            raise ValueError("fixed-radius outside ray did not reopen above the strict crossing")
    measured=active_margins(radius,proof["strict_upper_witness"],upper,outside)
    if isinstance(proof["active"],dict) and proof["active"]!=measured:
        raise ValueError("claimed active margins differ from directed witness arithmetic")
    repaired={**proof,"active":measured}
    if outside is None:
        repaired["outside_domain_reason"]="yaw ceiling at or below the proved inner threshold"
    return repaired
