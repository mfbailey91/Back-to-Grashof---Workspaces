"""Independent proof reader for the coupled fixed-tip and whole-region claims."""
from __future__ import annotations

from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, trig, root
from ..uru_02f1.strict_math import ExactStops
from ..uru_02f5a.geometry import reopened
from .fixed_tip_wire import domain_body, point_body


def _read_family(q):
    # Independently reconstruct authored stops, with the physical calibration
    # required to be the standard single centred lift.
    stops=ExactStops.read(q)
    if not stops.angle_degrees:
        return None
    record=q.physical_profile.record
    if any(sign!=1 or Q(offset["value"])!=0
           for sign,offset in zip(record["signs"],record["offsets"],strict=True)):
        return None
    yaw,shoulder,elbows,u,v=stops.source
    for pair,expected in zip((yaw,shoulder,u,v),(13,170,165,165),strict=True):
        if pair is None or len(pair)!=1 or pair[0][0]!=-expected or pair[0][1]!=expected:
            return None
    if elbows is None or len(elbows)!=2:
        return None
    (n0,n1),(l,h)=elbows
    if (l,h) not in ((100,140),(120,175)) or (n0,n1)!=(-h,-l):
        return None
    dims=q.query.exact_lengths
    if any(length<=0 for length in dims):
        return None
    scale=(dims[0]+dims[1])/2
    return tuple(length/scale for length in dims),(int(l),int(h)),scale


def _divide(a,b):
    if b.lo<=0:
        raise ValueError("division requires a positive denominator")
    return a*I(1/b.hi,1/b.lo)


@lru_cache(maxsize=32)
def _radials(a,b,band):
    # Half-angle chord form, independent of the producer's cosine-law form.
    # The 120 degree endpoint has exact chord square 3/4.
    def squared(e):
        chord=I.point(Q(3,4)) if e==120 else trig(Q(e,2),True)[1].square()
        return I.point((a+b)**2)-chord.scale(4*a*b)
    return root(squared(band[1])),root(squared(band[0]))


def _near_far(s,b,a,correspondence):
    # Dot products at d=w/|w| and d=-w/|w|, respectively. For all
    # interior radii, the bound derived from convexity follows from these.
    return _divide(s.square()+I.point(b*b-a*a),s.scale(2*b)).scale(correspondence)


def _trigonometry():
    # Compare with positive 10 degrees, using cos170=-cos10 and sin170=sin10.
    co,si=trig(Q(10),True)
    s=trig(Q(15),True)[1]
    return co,si,I.point(1)-s.square()


def _tip_readback(q):
    family=_read_family(q)
    if family is None:
        return None
    (a,b,c),band,scale=family
    x,y,z=(v/scale for v in q.query.exact_target)
    r2=x*x+y*y+z*z
    h2=x*x+y*y
    if h2<=c*c or x==0:
        return None
    h,r=root(I.point(h2)),root(I.point(r2))
    sr,cr=trig(Q(13),True)[1],trig(Q(13),True)[0]
    m,M=_radials(a,b,band)
    near,far=r-I.point(c),r+I.point(c)
    if (sr.scale(abs(x))-cr.scale(abs(y))).lo<c or near.lo<m.hi or far.hi>M.lo:
        return None
    if near.lo<=0:
        return None
    co,si,cap=_trigonometry()
    upper_projection=-h*co+si.scale(abs(z))
    # Compare the cosine of the extremal upper-arm chord angle directly
    # with the cosine of the available joint arc on the appropriate sheet.
    if x>0:
        if r.lo+a<=b+c:
            return None
        chord=I.point(r2+a*a-(b+c)**2)
        slack=_divide(chord-upper_projection.scale(2*a),r.scale(2*a))
    else:
        if abs(b-c)<=max(abs(r.lo-a),abs(r.hi-a)):
            return None
        chord=I.point(r2+a*a-(b-c)**2)
        slack=_divide(-chord-upper_projection.scale(2*a),r.scale(2*a))
    n_dot=_near_far(near,b,a,1)
    f_dot=_near_far(far,b,a,-1)
    if min(slack.lo,(n_dot+cap).lo,(f_dot+cap).lo)<0:
        return None
    return family,1 if x>0 else -1,r2,h2


def verify(q,packet):
    """Check proof identity and derive all inequalities without the producer."""
    try:
        data=_tip_readback(q)
        if data is None or not reopened(packet):
            return False
        (lengths,band,scale),side,r2,h2=data
        return {k:v for k,v in packet.items() if k!="sha256"}==point_body(q,lengths,band,scale,side,r2,h2)
    except (ArithmeticError,AttributeError,IndexError,KeyError,TypeError,ValueError):
        return False


def _domain_readback(q):
    family=_read_family(q)
    if family is None:
        return None
    (a,b,c),band,_=family
    co,si,cap=_trigonometry()
    s=trig(Q(13),True)[1]
    m,M=_radials(a,b,band)
    h0=_divide(I.point(c),s)
    H=M-I.point(c)
    if (H-h0).lo<=0 or h0.lo<=max(c,m.hi+c,a) or h0.lo+a<=b+c:
        return None
    # The entire negative-sheet interval r-a lies in the positive half-line.
    if b-c<=H.hi-a or co.lo<=0 or si.lo<=0:
        return None
    positive_distance=h0+co.scale(a)
    if positive_distance.lo<=b+c:
        return None
    z_max=root(I.point(H.hi*H.hi-h0.lo*h0.lo))
    # Maximise the support function over h>=h0, |z|<=z_max.
    projection_upper=-h0.lo*co.lo+z_max.hi*si.hi
    if (b-c)**2<=H.hi*H.hi+a*a+2*a*projection_upper:
        return None
    near=h0-I.point(c)
    if near.lo<=0:
        return None
    # Near condition after multiplication by positive 2bs is increasing
    # in s. The analogous far polynomial is concave; bound both endpoints
    # over the enlarged radial interval, independent of the producer.
    if (cap.scale(2*b*near.lo)).lo+near.lo**2+b*b-a*a<=0:
        return None
    for far in (h0.lo+c,H.hi+c):
        if (_near_far(I.point(far),b,a,-1)+cap).lo<=0:
            return None
    return family


def verify_domain(q,packet):
    """Check both set inclusions and all symbolic contacts on both sheets."""
    try:
        family=_domain_readback(q)
        if family is None or not reopened(packet):
            return False
        lengths,band,scale=family
        return {k:v for k,v in packet.items() if k!="sha256"}==domain_body(q,lengths,band,scale)
    except (ArithmeticError,AttributeError,IndexError,KeyError,TypeError,ValueError):
        return False

