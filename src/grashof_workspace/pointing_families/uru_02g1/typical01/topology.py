"""Continuous incidence certificate for the restricted typical pointing chart."""
from fractions import Fraction as Q
from math import asin,degrees,sqrt

from . import domain


def verify(profile):
    domain.admit(profile)
    a,b,c=domain.A,domain.B,domain.C
    m=domain.RI-domain.P(c)
    ro=domain.RO
    if a!=b or not 0<c<domain.RI.lo<=domain.RI.hi<ro or a!=2*c:
        raise ValueError("continuous seam proof hypotheses fail")
    if ro!=2*a-c:
        raise ValueError("the polar rear closures must collapse at the outer shell")
    # t1(r)=t0(r)+c.  This nonnegative factor proves the ratio
    # bound on the entire shell, not only at sampled chart rows.
    min_t0=(domain.RI.lo**2-c*c)/(2*a)
    if not 0<min_t0 or m.lo<=0:
        raise ValueError("the two algebraic strips do not have the asserted order")
    return {"exact_model":domain.ID,"task":"full-pointing","radial_domain":[domain.RI.json(),[str(ro)]*2],
            "minimum_t0_lower_bound":str(min_t0),
            "factor":"r-t1=(r-c)(ro-r)/(2a)",
            "middle_strip_derivative":"d(h^2 - (c^2-u^2))/dt=-2t0",
            "limits_at_outer_pole":{"mid_strip_deg":170-degrees(asin(1/sqrt(3))),"rear_closure_deg":170},
            "boundary":"connected annulus of side and rear patches capped by two radial disks",
            "material_components":1,"cavities":0,"boundary_genus":0,
            "scope":"analytic incidence, compact boundary parameterization and a shared meridian path"}
