"""Independent numerical area from piecewise meridian chord lengths."""
from math import cos, hypot, radians, sin, sqrt
import warnings

import numpy as np
from scipy.integrate import IntegrationWarning, quad

from ..uru_02g2.surface_checks import typical_area, typical_reference

C, S = cos(radians(10)), sin(radians(10))


def roots(poly, low, high):
    """Candidates only. Physical clipping is checked by the meridian predicate."""
    coeffs = np.trim_zeros(poly, trim="b")
    n = len(coeffs)
    if n <= 1:
        return []
    if n == 2:
        value = -coeffs[0]/coeffs[1]
        return [value] if low < value < high else []
    if n == 3:
        c, b, a = coeffs
        discriminant = b*b-4*a*c
        if discriminant < 0:
            return []
        t = -.5*(b+np.copysign(sqrt(discriminant), b))
        values = (t/a, c/t) if t else (-b/(2*a),)
        return [value for value in values if low < value < high]
    return [r.real for r in np.roots(coeffs[::-1]) if abs(r.imag)<=2e-10 and low<r.real<high]


def meridian_grade(x, y, z, a, b, c, inner2, outer2):
    hz = abs(z)-a
    rr = x*x+y*y+z*z
    if not inner2 <= rr <= outer2:
        return False
    d = S*x+C*abs(y)
    h = -C*x+S*abs(y)
    if h <= 0 or d >= c:
        return True
    if d <= 0:
        return x*x+y*y+hz*hz <= (b-c)**2
    return hypot(h, hz)+sqrt(max(0., c*c-d*d)) <= b


def slice_intervals(x, model, intercept, slope):
    """Independent meridian intervals in y on one fixed-x plane chord."""
    a, b, c, inner, outer = model
    z0 = intercept[0]+intercept[1]*x
    # x and z before a fixed-y slice; R² is a quadratic in y.
    rr = np.array([x*x+z0*z0, 2*z0*slope, 1+slope*slope])
    radial = rr.copy()
    radial[0] -= outer*outer
    bound = roots(radial, -outer-1, outer+1)
    if len(bound) != 2:
        return []
    lo, hi = sorted(bound)
    knots = [lo, hi]
    if lo < 0 < hi:
        knots.append(0.)
    if slope and lo < -z0/slope < hi:
        knots.append(-z0/slope)
    sorted_knots = sorted(set(knots))
    intervals = []
    for start, end in zip(sorted_knots, sorted_knots[1:]):
        mid = (start+end)*.5
        sy, sz = (-1 if mid<0 else 1), (-1 if z0+slope*mid<0 else 1)
        hh = np.array([-C*x, sy*S])
        dd = np.array([S*x, sy*C])
        vv = np.array([sz*z0-a, sz*slope])
        rho2 = np.convolve(hh,hh)+np.convolve(vv,vv)
        dist2 = np.convolve(dd,dd)
        rear = rr-np.array([2*a*sz*z0-a*a+(b-c)**2, 2*a*sz*slope, 0.])
        radial_inner = rr-np.array([inner*inner,0.,0.])
        torus_base = rho2+dist2+np.array([b*b-c*c,0.,0.])
        torus = np.convolve(torus_base,torus_base)-np.pad(4*b*b*rho2,(0,2))
        boundaries = (rear, radial_inner, hh, dd, dd-np.array([c,0]), torus)
        ticks = [start, end, *(r for poly in boundaries for r in roots(poly,start,end))]
        ticks.sort()
        for low, high in zip(ticks, ticks[1:]):
            if high-low <= 2e-12:
                continue
            y = (low+high)*.5
            if meridian_grade(x,y,z0+slope*y,a,b,c,inner*inner,outer*outer):
                intervals.append((low, high))
    return intervals


def width(x, model, intercept, slope):
    return sum(high-low for low, high in slice_intervals(x, model, intercept, slope))


def integrated_area(physical, plane):
    """Estimate an axial or oblique area. Vertical planes stay explicitly unscored."""
    reference = typical_reference(physical)
    if reference is None or not plane.normal[2]:
        return {"status": "UNSCORED", "reason": "no vertical-slice area reference"}
    a,b,c,inner,outer = reference
    a,b,c,inner,outer = float(a),float(b),float(c),float((inner.lo+inner.hi)/2),float(outer)
    n = np.asarray(plane.normal, dtype=float)
    offset = float(plane.offset)
    nn = float(n@n)
    cut2 = outer*outer-offset*offset/nn
    rigid = {"scope": "numeric analytical slice-length quadrature with independent meridian events"}
    if cut2<=0:
        return {**rigid,"status":"MEASURED","area_model2":0.,"estimated_error_model2":0.}
    midpoint = n[0]*offset/nn
    span = sqrt(cut2*(1-n[0]*n[0]/nn))
    lo, hi = midpoint-span, midpoint+span
    intercept = (offset/n[2],-n[0]/n[2])
    slope = -n[1]/n[2]
    jacobian = sqrt(nn)/abs(n[2])
    strides = {0.,-b*C+c,-b*C-c,*np.linspace(lo,hi,13)[1:-1]}
    if not n[0] and not n[1]:
        height = abs(intercept[0])
        for rad2 in (inner*inner-height*height, (b-c)**2-(height-a)**2):
            if rad2>0:
                strides.update((-sqrt(rad2),sqrt(rad2)))
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always", IntegrationWarning)
        area,error = quad(width,lo,hi,args=((a,b,c,inner,outer),intercept,slope),epsabs=2e-7,limit=220,
                          points=sorted(x for x in strides if lo<x<hi))
    area,error=jacobian*area,jacobian*error
    if not n[0] and not n[1]:
        other = typical_area(reference, intercept[0])
        error=max(error,abs(other-area))
        rigid["independent_polar_check_model2"] = other
    if messages:
        rigid["quadrature_warning"] = str(messages[0].message)
    floor=sum(map(float, reference[:3]))**2*1e-8
    status="MEASURED" if error<=.002*max(area,floor) else "UNSCORED"
    return {**rigid,"status":status,"area_model2":area,"estimated_error_model2":error}
