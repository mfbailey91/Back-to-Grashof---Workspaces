"""Independently derive closed radial layer boundaries from calibrated URU physics."""
from fractions import Fraction as Q
from math import isfinite, isqrt

from ..uru_02f._predicate_math import Interval, root, trig
from ..uru_02f5d.balanced import describe


LAYERS = ("R0", "F0", "RL", "FL")


def inner_radius(a, b, travel):
    if travel in {0, 180}:
        return Interval.point(a + b if travel == 0 else abs(a - b))
    chord_squared = (Interval.point(Q(1, 4)) if travel == 120
                     else trig(travel / 2, True)[0].square())
    radius_squared = Interval.point((a - b)**2) + chord_squared.scale(4*a*b)
    if radius_squared.lo == radius_squared.hi:
        exact = radius_squared.lo
        value = Q(isqrt(exact.numerator), isqrt(exact.denominator))
        if value**2 == exact:
            return Interval.point(value)
    return root(radius_squared)


def prefer_upper(first, second):
    return Interval(max(first.lo, second.lo), max(first.hi, second.hi))


def prefer_lower(first, second):
    return Interval(min(first.lo, second.lo), min(first.hi, second.hi))


def dimension(lo, hi):
    if lo.lo == lo.hi == hi.lo == hi.hi:
        return "point" if lo.lo == 0 else "sphere"
    if lo.hi >= hi.lo:
        raise ValueError("uncertain radial component dimension")
    return "solid"


def shell_layers(abc, travel=180):
    a,b,c = map(Q, abc)
    travel = Q(travel)
    if min(a,b) <= 0 or c < 0 or not 0 <= travel <= 180:
        raise ValueError("invalid radial shell calibration")
    h, m = a+b, inner_radius(a,b,travel)
    delta = Interval.point(c)
    reach = [(prefer_upper(m-delta, Interval.point(max(0, c-h))), Interval.point(h+c))]
    full = []
    maximum = Interval.point(h-c)
    if h >= c:
        for lo, hi in ((Interval.point(0), prefer_lower(delta-m, maximum)), (delta+m, maximum)):
            if lo.lo > hi.hi:
                continue
            if lo.hi > hi.lo:
                raise ValueError("unresolved radial endpoint order")
            if full and full[-1][1] == lo:
                full[-1] = (full[-1][0], hi)
            else:
                full.append((lo, hi))
    return reach, full


def expected(row):
    cohort = row["cohort"]
    pair = shell_layers(row["abc"])
    result = dict(zip(LAYERS[:2], pair, strict=True))
    if cohort == "original":
        return result
    scope = describe(row["stops"], row["abc"])
    if scope is None:
        raise ValueError(f"{cohort}: unsupported calibrated radial profile")
    if cohort == "sweep" and (scope["kind"] != "radial" or Q(row["elbow_deg"]) != scope["elbow"]):
        raise ValueError("sweep elbow record conflicts with physical stops")
    if scope["kind"] == "radial":
        result.update(zip(LAYERS[2:], shell_layers(row["abc"], scope["elbow"]), strict=True))
    elif cohort == "balanced" and scope["kind"] == "rear-polar":
        result.update(RL=None, FL=None)
    else:
        raise ValueError(f"{cohort}: unavailable closed radial authority")
    return result


def check_endpoint(raw, derived, scale, context):
    if not isinstance(raw, dict) or set(raw) != {"value", "rational", "expression", "bounds"}:
        raise ValueError(f"{context}: malformed radial endpoint")
    if not isinstance(raw["bounds"], list) or len(raw["bounds"]) != 2 or not isinstance(raw["expression"], str):
        raise ValueError(f"{context}: malformed endpoint enclosure")
    lo, hi = map(Q, raw["bounds"])
    if hi < lo or hi-lo > scale / 2**50 or hi < derived.lo or lo > derived.hi:
        raise ValueError(f"{context}: endpoint enclosure disagrees with wrist-center shell")
    if lo == hi:
        if raw["rational"] is None or Q(raw["rational"]) != lo or derived.lo != lo or derived.hi != hi:
            raise ValueError(f"{context}: unsupported exact endpoint")
    elif raw["rational"] is not None or derived.lo == derived.hi:
        raise ValueError(f"{context}: endpoint exactness disagrees")
    value = raw["value"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value != float((lo+hi)/2):
        raise ValueError(f"{context}: numerical endpoint disagrees with its enclosure")


def check_radial(row):
    derived = expected(row)
    incoming = row.get("radial")
    if row["cohort"] == "original":
        if incoming is not None:
            raise ValueError("original profiles do not accept imported radial layers")
        return {layer: [{"lo": str(lo.lo), "hi": str(hi.lo)} for lo, hi in intervals]
                for layer, intervals in derived.items()}
    if not isinstance(incoming, dict) or set(incoming) != set(derived):
        raise ValueError("radial layer inventory differs from the physical profile")
    scale = max(Q(1), sum(map(Q, row["abc"])))
    for layer, reference in derived.items():
        submitted = incoming[layer]
        if reference is None:
            if submitted is not None:
                raise ValueError(f"{layer}: unexpected radial authority")
            continue
        if not isinstance(submitted, list) or len(submitted) != len(reference):
            raise ValueError(f"{layer}: radial component count disagrees with physical bounds")
        for component, (lo, hi) in zip(submitted, reference, strict=True):
            if not isinstance(component, dict) or set(component) != {"lo", "hi", "kind"}:
                raise ValueError(f"{layer}: radial membership must encode exactly one closed interval")
            if component["kind"] != dimension(lo, hi):
                raise ValueError(f"{layer}: radial component dimension disagrees")
            check_endpoint(component["lo"], lo, scale, layer)
            check_endpoint(component["hi"], hi, scale, layer)
    return incoming
