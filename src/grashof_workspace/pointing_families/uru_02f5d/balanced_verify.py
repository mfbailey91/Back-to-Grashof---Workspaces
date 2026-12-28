"""Directed center reader for the equal-proximal-link comparison cohorts."""
from dataclasses import dataclass
from fractions import Fraction
from math import lcm

import numpy as np

from ..uru_02f._predicate_math import trig
from .balanced import describe


Q=Fraction
YES=ord("Y")
NO=ord("N")
OPEN=ord("O")


def outward(value,direction):
    return np.nextafter(value,direction)


@dataclass(frozen=True,slots=True)
class Bound:
    lo: object
    hi: object

    def __add__(self,other):
        return Bound(outward(self.lo+other.lo,-np.inf),outward(self.hi+other.hi,np.inf))

    def __neg__(self):
        return Bound(-self.hi,-self.lo)

    def __sub__(self,other):
        return self+-other

    def __mul__(self,other):
        a,b,c,d=(self.lo*other.lo,self.lo*other.hi,self.hi*other.lo,self.hi*other.hi)
        return Bound(outward(np.minimum(np.minimum(a,b),np.minimum(c,d)),-np.inf),
                     outward(np.maximum(np.maximum(a,b),np.maximum(c,d)),np.inf))

    def square(self):
        lo=np.where((self.lo<=0)&(self.hi>=0),0,np.minimum(self.lo*self.lo,self.hi*self.hi))
        hi=np.maximum(self.lo*self.lo,self.hi*self.hi)
        return Bound(np.maximum(0,outward(lo,-np.inf)),outward(hi,np.inf))

    def sqrt(self):
        return Bound(np.maximum(0,outward(np.sqrt(np.maximum(0,self.lo)),-np.inf)),
                     outward(np.sqrt(np.maximum(0,self.hi)),np.inf))

    def nonnegative(self):
        return Bound(np.maximum(0,self.lo),np.maximum(0,self.hi))

    def absolute(self):
        return Bound(np.where((self.lo<=0)&(self.hi>=0),0,np.minimum(np.abs(self.lo),np.abs(self.hi))),
                     np.maximum(np.abs(self.lo),np.abs(self.hi)))

    def divided_positive(self,other):
        safe=np.where(other.lo>0,other.lo,1)
        return self*Bound(outward(1/np.where(other.hi>0,other.hi,1),-np.inf),outward(1/safe,np.inf))


def constant(value):
    value=Q(value)
    approximation=float(value)
    represented=Q(approximation)
    return Bound(outward(approximation,-np.inf) if represented>value else approximation,
                 outward(approximation,np.inf) if represented<value else approximation)


def from_enclosure(interval):
    return Bound(constant(interval.lo).lo,constant(interval.hi).hi)


def if_else(condition,a,b):
    return Bound(np.where(condition,a.lo,b.lo),np.where(condition,a.hi,b.hi))


def join(a,b):
    return Bound(np.minimum(a.lo,b.lo),np.maximum(a.hi,b.hi))


def both(a,b):
    return np.where((a==NO)|(b==NO),NO,np.where((a==YES)&(b==YES),YES,OPEN)).astype(np.uint8)


def either(a,b):
    return np.where((a==YES)|(b==YES),YES,np.where((a==NO)&(b==NO),NO,OPEN)).astype(np.uint8)


def closed(nonnegative):
    return np.where(nonnegative.lo>=0,YES,np.where(nonnegative.hi<0,NO,OPEN)).astype(np.uint8)


def strict(positive):
    return np.where(positive.lo>0,YES,np.where(positive.hi<=0,NO,OPEN)).astype(np.uint8)


def flip(a):
    return np.where(a==YES,NO,np.where(a==NO,YES,OPEN)).astype(np.uint8)


def denominator_values(ticks,n):
    converted=np.asarray(ticks,dtype=np.float64)/n
    return Bound(np.where(ticks==0,0,outward(converted,-np.inf)),
                 np.where(ticks==0,0,outward(converted,np.inf)))


def read_lattice(xs,ys,zs,n,c,shoulder):
    """Classify direct reach and full pointing, with exact rational contacts.

    Inputs are in units of one proximal link. For decisive nonradial cases
    all numerical operations are outward and equality is retained.
    """
    xs,ys,zs=np.broadcast_arrays(np.asarray(xs,dtype=np.int64),np.asarray(ys,dtype=np.int64),np.asarray(zs,dtype=np.int64))
    if type(n) is not int or not 1<=n<=10**6 or max(abs(a).max(initial=0) for a in (xs,ys,zs))>10**7:
        raise ValueError("comparison grid exceeds admitted exact lattice arithmetic")
    c=Q(c)
    if not 0<c<=Q(1,5) or shoulder not in (90,180):
        raise ValueError("unrecognized balanced shoulder stop or tool")
    zero,one,two=map(constant,(0,1,2))
    tool=constant(c)
    x=denominator_values(xs,n)
    y=denominator_values(np.abs(ys),n)
    z=denominator_values(np.abs(zs),n)
    h2=x.square()+y.square()
    wrist_m2=two-two.sqrt()
    m=wrist_m2.sqrt()
    tick2=xs*xs+ys*ys+zs*zs
    r2=h2+z.square()
    r=r2.sqrt()
    min_r=closed(r+tool-m)
    max_r=np.where(tick2<=(((2+c)*n)**2).__floor__(),YES,NO).astype(np.uint8)
    min_f=closed(r-tool-m)
    max_f=np.where(tick2<=(((2-c)*n)**2).__floor__(),YES,NO).astype(np.uint8)
    radial_r=both(min_r,max_r)
    radial_f=both(min_f,max_f)
    if shoulder==180:
        return radial_r,radial_f

    rear_cos,rear_sin=map(from_enclosure,trig(Q(10),True))
    # Direct admitted plane versus reverse sheet inside the open rear gap.
    signed_in=-(x*rear_sin+y*rear_cos)
    in_gap=strict(signed_in)
    # Reconstruct the closest closed-gap ray using horizontal inner products.
    ray_dot=(y*rear_sin-x*rear_cos).nonnegative()
    radius_in=h2.sqrt()
    k=if_else(in_gap==YES,radius_in,if_else(in_gap==NO,ray_dot,join(ray_dot,radius_in)))
    k=if_else((xs==0)&(ys==0),zero,k)
    distance2=if_else(in_gap==YES,zero,(h2-ray_dot.square()).nonnegative())
    distance=distance2.sqrt()
    intrusion_len=(tool.square()-distance2).sqrt()
    orbit_center=(k.square()+(z-one).square()).sqrt()
    # If the horizontal projection is in the rear gap, the polar shell
    # contact uses a purely rational sum of squares. Retain its equality.
    polar2=xs*xs+ys*ys+(np.abs(zs)-n)**2
    inside_cap_integer=np.where(polar2<=(((1-c)*n)**2).__floor__(),YES,NO).astype(np.uint8)
    cap_f=if_else(in_gap==YES,Bound(np.where(inside_cap_integer==YES,1,-1),
                                   np.where(inside_cap_integer==YES,1,-1)),one-orbit_center-intrusion_len)
    reached_apex=np.where(k.hi<=0,YES,NO).astype(np.uint8)
    gap_legal=either(either(closed(distance2-tool.square()),closed(cap_f)),reached_apex)
    full=both(radial_f,gap_legal)

    # Project to a legal edge plane. Use an admissible radius on the whole
    # interval, including both shell endpoints.
    edge_rad=(r2-signed_in.square()).sqrt()
    edge_inner=(m-edge_rad).nonnegative()
    edge_outer=(edge_rad-two).nonnegative()
    edge2=signed_in.square()+edge_inner.square()+edge_outer.square()
    close_edge=closed(tool.square()-edge2)

    # Exact meridian projection onto the clipped polar disk. Distances to the
    # two circles are tested only if the respective projection is eligible.
    h=h2.sqrt()
    length_polar=(h2+(z-one).square()).sqrt()
    p_eligible=both(closed(one-length_polar),closed(r-m))
    r_eligible=both(strict(r),closed(two*m*z-wrist_m2*r))
    circle_projection=(z-one).divided_positive(length_polar)
    polar_eligible=both(strict(length_polar),closed(two*(one+circle_projection)-wrist_m2))
    # Contact of distance c with the outer polar boundary is an exact rational
    # squared comparison. The inward sign covers a point lying inside the cap.
    polar_contact_upper = (((1+c)*n)**2).__floor__()
    polar_contact_lower = (((1-c)*n)**2).__ceil__()
    close_polar=np.where((polar2>=polar_contact_lower)&(polar2<=polar_contact_upper),YES,NO).astype(np.uint8)
    from_polar=both(polar_eligible,close_polar)
    from_radial=both(r_eligible,closed(tool-(r-m).absolute()))

    # Junction of both circles has v=m²/2 and u=1/sqrt(2).
    jx=constant(Q(1,2)).sqrt()
    jz=wrist_m2*constant(Q(1,2))
    join_dist=(h-jx).square()+(z-jz).square()
    from_junction=closed(tool.square()-join_dist)
    axis_dist=h2+(m-z).nonnegative().square()+(z-two).nonnegative().square()
    from_axis=closed(tool.square()-axis_dist)
    closest_known=either(p_eligible,either(from_polar,either(from_radial,either(from_junction,from_axis))))
    reach=both(radial_r,either(flip(in_gap),either(close_edge,closest_known)))
    return reach,full


def read_point(abc,stops,tip):
    model=describe(stops,abc)
    if model is None or model["elbow"]!=135 or model["a"]!=model["b"]:
        return None
    if model["kind"]=="rear-polar":
        shoulder=90
    elif model["kind"]=="radial" and 0<model["c"]/model["a"]<=Q(1,5):
        shoulder=180
    else:
        return None
    scaled=tuple(Q(v)/model["a"] for v in tip)
    d=lcm(*(q.denominator for q in scaled))
    if d>10**6:
        return None
    p=[int(v*d) for v in scaled]
    return tuple(chr(int(v)) for v in read_lattice(*p,d,model["c"]/model["a"],shoulder))
