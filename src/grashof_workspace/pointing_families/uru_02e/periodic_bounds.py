"""Verify physical source domains against the existing integer bound's actual enclosure."""

from fractions import Fraction
from functools import lru_cache
from math import factorial

from ..limited_a_bounds import (
    _COS2_HI,
    _ELBOW_MAX,
    _ELBOW_MIN,
    _PITCH_MAX,
    _PITCH_MIN,
    _TAN2_LO,
    _UNIT,
)
from ..limits import LiftedIntervalSet, LimitProfile, LockedAngle, PhysicalJointLimit
from .lifts import FIVE_STOPS

PI_LO=Fraction("3.14159265358979323846264338327950288")
PI_HI=Fraction("3.14159265358979323846264338327950289")
ANGLE_PAD=Fraction(1,10**14)


def _sin_partial(x: Fraction,last: int) -> Fraction:
    return sum(((-1)**k*x**(2*k+1)/factorial(2*k+1) for k in range(last+1)),Fraction(0))


def _cos_partial(x: Fraction,last: int) -> Fraction:
    return sum(((-1)**k*x**(2*k)/factorial(2*k) for k in range(last+1)),Fraction(0))


def _tan_upper(x: Fraction) -> Fraction:
    return _sin_partial(x,12)/_cos_partial(x,13)


def _tan_lower(x: Fraction) -> Fraction:
    return _sin_partial(x,13)/_cos_partial(x,12)


@lru_cache(maxsize=1)
def padding_proved() -> bool:
    """Bind the rational Taylor checks to the constants used by the old bound."""
    pitch_lower=_tan_upper(PI_HI*Fraction(135,360)+ANGLE_PAD/2)
    pitch_upper=_tan_upper(PI_HI/3+ANGLE_PAD/2)
    elbow_lower=_tan_lower(PI_LO/24-ANGLE_PAD/2)
    elbow_upper=_tan_upper(PI_HI*Fraction(145,360)+ANGLE_PAD/2)
    wrist=PI_LO/12-ANGLE_PAD
    return (
        ANGLE_PAD <= Fraction(1,_UNIT)
        and pitch_lower < Fraction(-_PITCH_MIN,_UNIT)
        and pitch_upper < Fraction(_PITCH_MAX,_UNIT)
        and elbow_lower > Fraction(_ELBOW_MIN,_UNIT)
        and elbow_upper < Fraction(_ELBOW_MAX,_UNIT)
        and _tan_lower(wrist)**2 > Fraction(_TAN2_LO,_UNIT)
        and _cos_partial(wrist,12)**2 < Fraction(_COS2_HI,_UNIT)
    )


def _physical_components(joint: PhysicalJointLimit) -> tuple[tuple[float,float],...]:
    domain=joint.domain
    if isinstance(domain,LockedAngle):
        return ((domain.value,domain.value),)
    if isinstance(domain,LiftedIntervalSet):
        return tuple((c.lower,c.upper) for c in domain.components)
    return ()


@lru_cache(maxsize=64)
def supports_integer_bound(profile: LimitProfile) -> bool:
    """Prove every literal source interval inside the old bound modulo turns.

    The interval includes the actual binary64 endpoints. This admits
    equivalent lifted stop placements without testing their profile names.
    """
    if profile.family!="A" or len(profile.joints)!=5 or not padding_proved():
        return False
    tau_mid=PI_LO+PI_HI
    for joint,(degree_lo,degree_hi) in zip(profile.joints,FIVE_STOPS,strict=True):
        physical=_physical_components(joint)
        if not physical:
            return False
        lower=max(Fraction(degree_lo,180)*pi for pi in (PI_LO,PI_HI))-ANGLE_PAD
        upper=min(Fraction(degree_hi,180)*pi for pi in (PI_LO,PI_HI))+ANGLE_PAD
        zero=Fraction(joint.calibration_zero)
        for plo,phi in physical:
            lo,hi=sorted(joint.calibration_sign*(Fraction(p)-zero) for p in (plo,phi))
            turns=round((lo+hi)/(2*tau_mid))
            t0,t1=sorted(2*turns*pi for pi in (PI_LO,PI_HI))
            if lo-t1<lower or hi-t0>upper:
                return False
    return True
