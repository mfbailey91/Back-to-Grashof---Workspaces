"""Physical direction proposals for sparse position receipts, with no grading authority."""
from math import acos, atan2, cos, degrees, hypot, radians, sin, sqrt

from scipy.optimize import differential_evolution

from ..uru_02f5c.reach_geometry import profile_scope


def propose(request):
    scope = profile_scope(request.physical_profile)
    x, y, z = map(float, request.query.exact_target)
    a, b, c = map(float, request.query.exact_lengths)
    if scope is None or min(a, b, c) <= 0:
        return
    yaw, elbow_lo, elbow_hi = map(lambda value: radians(float(value)), scope)
    wrist_lo = sqrt(a*a+b*b+2*a*b*cos(elbow_hi))
    wrist_hi = sqrt(a*a+b*b+2*a*b*cos(elbow_lo))

    def geometry(parameters, bend, elbow):
        theta, blend = parameters
        cu, su = cos(theta), sin(theta)
        radial, lateral = cu*x+su*y, cu*y-su*x
        rho = hypot(radial, z)
        if abs(lateral) >= c or rho == 0:
            return -100., None
        circle = sqrt(c*c-lateral*lateral)
        lo, hi = max(wrist_lo, abs(rho-circle)), min(wrist_hi, rho+circle)
        if hi < lo:
            return -100., None
        radius = lo+blend*(hi-lo)
        parallel = (rho*rho+radius*radius-circle*circle)/(2*rho)
        transverse = bend*sqrt(max(0, radius*radius-parallel*parallel))
        wx = (radial*parallel-z*transverse)/rho
        wz = (z*parallel+radial*transverse)/rho
        ce = max(-1., min(1., (radius*radius-a*a-b*b)/(2*a*b)))
        q3 = elbow*acos(ce)
        q2 = atan2(-wz, wx)-atan2(b*sin(q3), a+b*ce)
        shoulder = abs((degrees(q2)+180)%360-180)
        cf, sf = cos(q2+q3), sin(q2+q3)
        dx, dy, dz = (radial-wx)/c, lateral/c, (z-wz)/c
        local_x, local_z = cf*dx-sf*dz, sf*dx+cf*dz
        principal = 165-abs(degrees(atan2(dy, local_x)))
        flipped_yaw = 165-abs(degrees(atan2(-dy, -local_x)))
        flipped_pitch = 165-abs(degrees(atan2(-local_z, -hypot(local_x, dy))))
        clearance = min(170-shoulder, max(principal, min(flipped_yaw, flipped_pitch)))
        return clearance, (cu*dx-su*dy, su*dx+cu*dy, dz)

    candidates = []
    for bend in (-1, 1):
        for elbow in (-1, 1):
            search = differential_evolution(lambda value: -geometry(value, bend, elbow)[0],
                                            [(-yaw, yaw), (0, 1)], popsize=28, tol=1e-10,
                                            rng=502053, polish=True)
            candidates.append(geometry(search.x, bend, elbow))
    for _, direction in sorted(candidates, key=lambda item: item[0], reverse=True):
        if direction is not None:
            for scale in (10**12, 10**9):
                yield [round(component*scale) for component in direction]
