"""Outward batch readback for exactly registered Typical Cartesian centers."""
from fractions import Fraction as Q

import numpy as np

from ..uru_02f._predicate_math import trig
from ..uru_02f5d.balanced_verify import (
    Bound, NO, OPEN, YES, both, closed, constant, denominator_values, either, flip, from_enclosure, if_else, strict,
)
from .typical_verify import good_scope, read_point


def read_grid(profile,numerators,denominator):
    """Return two unsigned byte arrays. ASCII Y/N/O retain unknowns."""
    found = good_scope(profile)
    if found is None:
        raise ValueError("unsupported exact Typical geometry in directed grid reader")
    (a,b,c),_ = found
    points = np.asarray(numerators)
    if (type(denominator) is not int or not 1 <= denominator <= 2**30
            or points.ndim != 2 or points.shape[1] != 3
            or not np.issubdtype(points.dtype,np.signedinteger)
            or np.any(points < -(2**30)) or np.any(points > 2**30)):
        raise ValueError("invalid exact Typical lattice")
    points = points.astype(np.int64)
    xx,yy,zz = points.T
    norm_ticks = xx*xx+yy*yy+zz*zz
    x,y,z = (denominator_values(v,denominator) for v in (xx,np.abs(yy),np.abs(zz)))
    tool,b1,a1,H = map(constant,(c,b,a,a+b))
    two = constant(2)
    m2 = constant(a*a+b*b)-two.sqrt()*constant(a*b)
    m = m2.sqrt()
    C,s = map(from_enclosure,trig(Q(10),True))
    h2 = x.square()+y.square()
    r2 = h2+z.square()
    h,r = h2.sqrt(),r2.sqrt()
    c2 = tool.square()
    D2 = h2+(z-a1).square()
    D = D2.sqrt()
    rear = -(x*s+y*C)
    is_omitted = strict(rear)
    lateral = rear.nonnegative()
    rho = (r2-lateral.square()).sqrt()
    side_error = lateral.square()+(m-rho).nonnegative().square()+(rho-H).nonnegative().square()
    exact_rmax = np.where(norm_ticks<=(((a+b+c)*denominator)**2).__floor__(),YES,NO)
    straight_side = both(exact_rmax,closed(r+tool-m))
    tight_side = closed(c2-side_error)
    reach = either(both(flip(is_omitted),straight_side),both(is_omitted,tight_side))

    join_u = constant(b/2)*two.sqrt()
    join_v = a1-join_u
    reach = either(reach,both(closed(r2-m2),closed(b1.square()-D2)))
    reach = either(reach,closed(c2-(h-join_u).square()-(z-join_v).square()))
    reach = either(reach,closed(c2-h2-(m-z).nonnegative().square()-(z-H).nonnegative().square()))
    reach = either(reach,both(closed(m*z-join_v*r),closed(tool-(r-m).absolute())))
    reach = either(reach,both(closed(b1*(z-a1)+join_u*D),closed(tool-(D-b1).absolute())))

    edge_dot = (y*s-x*C).nonnegative()
    nonzero_dot = strict(edge_dot)
    # The explicit exterior side clearance has no subtraction of nearly
    # equal squared hypot values at the crossing of the yaw boundary.
    side_separation2 = if_else(nonzero_dot==YES,rear.square(),h2)
    side_separation2 = if_else(nonzero_dot==OPEN,
                              Bound(np.minimum(h2.lo,rear.square().lo),np.maximum(h2.hi,rear.square().hi)),
                              side_separation2)
    edge_room = b1-(edge_dot.square()+(z-a1).square()).sqrt()-(c2-side_separation2).sqrt()
    edge = either(flip(nonzero_dot),either(closed(side_separation2-c2),closed(edge_room)))
    in_gap = closed(b1-(h2+(z-a1).square()).sqrt()-tool)
    sector_ok = either(both(is_omitted,in_gap),both(flip(is_omitted),edge))
    exact_fmax = np.where(norm_ticks<=(((a+b-c)*denominator)**2).__floor__(),YES,NO)
    full = both(both(exact_fmax,closed(r2-(m+tool).square())),sector_ok)

    # Read rare exact equality or interval ambiguity through the independent
    # rational point path. Any remaining OPEN survives per predicate.
    for i in np.flatnonzero((reach==OPEN)|(full==OPEN)):
        rr,ff = read_point(profile,(Q(int(v),denominator) for v in points[i]))
        for values,status in ((reach,rr),(full,ff)):
            code = ord(status[0])
            if values[i] == OPEN:
                values[i] = code
            elif code != OPEN and values[i] != code:
                raise ValueError("Typical directed grid disagrees with independent rational readback")
    if np.any((full==YES)&(reach==NO)):
        raise ValueError("Typical grid violates full-pointing subset of reach")
    return reach,full
