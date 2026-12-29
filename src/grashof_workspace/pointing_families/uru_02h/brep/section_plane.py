"""Trim-derived sections in a canonical rational plane basis."""

from fractions import Fraction as Q

from ...uru_02g2.sections.wire import Plane, cross, dot
from .arm_support import ARM_KINDS
from .section_algebra import I, P, sqrt_point
from .section_arm import SectionModel


def _wire(v):
    return list(map(str,v))


def _complete(dimension, kind, **geometry):
    return {"status":"ACCEPT", "dimension":dimension,
            "arrangement":{"kind":kind,**geometry}, "unresolved":[]}


def _empty():
    return _complete(None,"empty")


def _point(p, supports):
    return _complete(0,"point", xyz=_wire(p), supports=supports)


def _part(kind, supports, reason, dimension=None, **domain):
    return {"status":"PARTIAL", "dimension":dimension,
            "arrangement":{"kind":kind,"surviving_carriers":supports,**domain},
            "unresolved":[{"scope":"bounded plane curve arrangement", "reason":reason}]}


def _sphere(model, normal, center, distance, n2):
    kind = model["kind"]
    data = model["parameters"]
    outer = Q(data["outer_radius"] if kind == "shell" else data["radius"])
    limit = outer**2-distance
    if limit < 0:
        return _empty()
    if limit == 0:
        if kind == "clipped-sphere" and center[2] > Q(data["height"]):
            return _empty()
        supports = ["outer" if kind == "shell" else "sphere"]
        if kind == "clipped-sphere" and center[2] == Q(data["height"]):
            supports.append("clip")
        return _point(center,supports)
    if kind == "shell":
        inner = Q(data["inner_radius"])**2-distance
        if inner > 0:
            return _complete(2,"annulus", center=_wire(center), radial_squared=_wire((inner,limit)),
                             supports=["inner","outer"])
        contacts = [{"xyz":_wire(center),"dimension":0,"support":"inner"}] if inner == 0 else []
        return _complete(2,"disk",center=_wire(center),radius_squared=str(limit),
                         supports=["outer"],internal_contacts=contacts)
    if kind == "sphere":
        return _complete(2,"disk",center=_wire(center),radius_squared=str(limit),supports=["sphere"])
    height = Q(data["height"])
    delta = height-center[2]
    vertical = tuple(int(i==2)-normal[2]*v/n2 for i,v in enumerate(normal))
    norm2 = dot(vertical,vertical)
    max_deviation2 = limit*norm2
    if not norm2:
        if delta < 0:
            return _empty()
        return _complete(2,"disk",center=_wire(center),radius_squared=str(limit),supports=["sphere"],
                         coincident_supports=["clip"] if delta == 0 else [])
    if delta >= 0 and delta*delta >= max_deviation2:
        tangent = [{"xyz":_wire(tuple(o+delta*v/norm2 for o,v in zip(center,vertical,strict=True))),
                    "dimension":0,"support":"clip"}] if delta*delta == max_deviation2 else []
        return _complete(2,"disk",center=_wire(center),radius_squared=str(limit),supports=["sphere"],
                         clip_contacts=tangent)
    if delta < 0 and delta*delta > max_deviation2:
        return _empty()
    foot = tuple(o+delta*v/norm2 for o,v in zip(center,vertical,strict=True))
    if delta < 0 and delta*delta == max_deviation2:
        return _point(foot,["sphere","clip"])
    tangent = cross(normal,(Q(0),Q(0),Q(1)))
    return _complete(2,"clipped-disk",center=_wire(center),radius_squared=str(limit),
                     clip={"z_at_most":str(height)}, supports=["sphere","clip"],
                     chord={"center":_wire(foot),"direction":_wire(tangent),
                            "parameter_squared":str((limit-delta*delta/norm2)/dot(tangent,tangent))})


def _torus(data, normal, offset):
    major,minor = Q(data["major_radius"]),Q(data["minor_radius"])
    n2 = dot(normal,normal)
    horizontal2 = dot(normal[:2],normal[:2])
    if horizontal2 == 0:
        z = offset/normal[2]
        remainder = minor**2-z*z
        if remainder < 0:
            return _empty()
        if remainder == 0:
            return _complete(1,"circle",center=["0","0",str(z)],radius=str(major),supports=["torus"])
        return _complete(2,"annulus",center=["0","0",str(z)],
                         radial_interval={"centre_radius":str(major),"halfwidth_squared":str(remainder)},
                         supports=["torus"])
    if normal[2] == offset == 0:
        direction = (-normal[1],normal[0],Q(0))
        return _complete(2,"two-meridian-disks",circle_center_direction=_wire(direction),
                         center_parameter_squared=str(major**2/horizontal2),radius=str(minor),
                         supports=["torus"])
    height = sqrt_point(horizontal2).scale(major)+sqrt_point(n2).scale(minor)
    if abs(offset) > height.hi:
        return _empty()
    if P(abs(offset)) == height:
        # This branch can be reached for rational norms. There is one
        # supporting meridian point because the horizontal normal is nonzero.
        h, l = sqrt_point(horizontal2), sqrt_point(n2)
        if h.lo == h.hi and l.lo == l.hi:
            sign = 1 if offset > 0 else -1
            p = tuple(sign*(minor*q/l.lo+(major*q/h.lo if i < 2 else 0))
                      for i,q in enumerate(normal))
            return _point(p,["torus"])
    return _part("quartic-plane-restriction",["torus"],
                 "oblique torus loops require algebraic curve decomposition",
                 dimension=2 if abs(offset) < height.lo else None,
                 equation="(x²+y²+z²+major²-minor²)² <= 4 major² (x²+y²)")


def _arm(model, graph, normal, offset, center, distance):
    a,b,c = model.a,model.b,model.c
    upper = model.upper
    radius = {"inner":"sqrt(a²+b²-a b sqrt(2))+c", "inner_enclosure":model.lower.json(),
              "outer":str(upper)}
    if distance > upper*upper:
        return _empty()
    if distance == upper*upper:
        grade = model.grade(tuple(map(P,center)))
        if grade == "NO":
            return _empty()
        if grade == "YES":
            supports = ["outer"]
            if center[0] == center[1] == 0:
                sign = "p" if center[2] > 0 else "n"
                supports.extend((f"rear-{sign}",f"middle-{sign}-p",f"middle-{sign}-n"))
            return _point(center,supports)
    available = sorted(x["id"] for x in graph["supports"])
    if normal[:2] == (0,0):
        Z = abs(offset/normal[2])
        # For fixed r, let D²=c²-u² on 0<=u<=c. Then the
        # radicand H=r²-(t0+(b/a)u)²-D² decreases until u=c
        # throughout this arm's radial enclosure. There H=(r-t1)(r+t1),
        # and r-t1=((b-c)²-(r-a)²)/(2a). Low strips have the same
        # minimum as their join at u=0. Consequently D<=rxy on the
        # entire section, and arcsin needs no numerical clipping.
        t0 = (model.lower.square()+P(a*a-b*b-c*c)).scale(1/(2*a))
        if not (model.lower.lo > a-(b-c) and upper == a+b-c and t0.lo > 0
                and (1-(b/a)**2)*c < (b/a)*t0.lo):
            raise ValueError("horizontal arm section has an unproved polar-angle carrier")
        low = model.lower.square()
        bound = I(max(Z*Z,low.lo),max(Z*Z,low.hi))
        return _complete(2,"radial-angular",z=str(offset/normal[2]),
                         radial_squared={"lower":"max(z²,r_inner²)","lower_enclosure":bound.json(),
                                         "upper":str(upper*upper)},
                         closed_azimuth={"signed_half_angle_if_u_ge_c_deg":"180",
                                         "otherwise":"170 degrees - asin(D / sqrt(r²-z²))",
                                         "D_if_u_le_0":str(c),"D_if_0_lt_u_lt_c":"sqrt(c²-u²)",
                                         "u":"(2a*abs(z)-r²-a²+b²+c²)/(2b)",
                                         "axis":"admitted when its radial coordinate is in range"},
                         radicand_proof={"t0_min_enclosure":t0.json(),
                                          "minimum":"(r-t1)(r+t1) at u=c",
                                          "constant_low_join":"u=0"},
                         supports=available)
    if normal == (0,1,0) and offset == 0:
        return _complete(2,"signed-meridian-disks-and-shell",radial=radius,
                         regions=[{"x":"nonnegative", "constraint":"radial shell"},
                                  *({"x":"nonpositive","signed_z":sign,
                                     "closed_disk":{"center":["0","0",str(sign*a)],
                                                    "radius":str(b-c)},"constraint":"also radial shell"}
                                    for sign in (-1,1))],
                         supports=["inner","outer","rear-n","rear-p"],
                         collapsed_poles=[{"xyz":["0","0",str(s*upper)],"dimension":0}
                                          for s in (-1,1)])
    return _part("clipped-quadric-and-quartic-restriction",available,
                 "all support equations restrict to this plane; clipped intersections and loop incidence are unisolated",
                 radial=radius,
                 equations={"radial":"x²+y²+z²=r_inner² or r_outer²",
                            "rear":"x²+y²+(abs(z)-a)²=(b-c)²",
                            "middle":"(sqrt(h²+(abs(z)-a)²)-b)²+d²=c², sqrt(h²+(abs(z)-a)²)<=b",
                            "low":"d=c"},
                 trims={"rear":"h>=0,d<=0,r in shell", "middle":"h>=0,d>=0,0<=u<=c,r in shell",
                        "low":"h>=0,u<=0,r in shell", "reflection":"y and z signs are separate carrier copies",
                        "radial":"retain only angles permitted by the signed meridian"})


def restriction(graph, normal, offset):
    plane = Plane.create(normal,offset)
    n2 = dot(plane.normal,plane.normal)
    distance = plane.offset**2/n2
    center = tuple(v*plane.offset/n2 for v in plane.normal)
    model = graph["model"]
    kind = model["kind"]
    if kind == "empty":
        result = _empty()
    elif kind == "point-contact":
        p = tuple(map(Q,model["parameters"]["point"]))
        result = _point(p,["point"]) if dot(p,plane.normal) == plane.offset else _empty()
    elif kind in {"sphere","shell","clipped-sphere"}:
        result = _sphere(model,plane.normal,center,distance,n2)
    elif kind == "ring-torus":
        result = _torus(model["parameters"],plane.normal,plane.offset)
    elif kind in ARM_KINDS:
        result = _arm(SectionModel.arm(model["physical"]),graph,plane.normal,plane.offset,center,distance)
    else:
        raise ValueError(f"unknown plane section kind {kind!r}")
    return plane.wire(), {**result,"coordinate_origin":_wire(center),
                          "parameterization":"origin + s*basis[0] + t*basis[1]"}
