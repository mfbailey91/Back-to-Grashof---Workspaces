"""Physical-coordinate admission for SF4 seeds, witnesses and traced lifts.

An initial periodic coordinate may have an equivalent representative inside a
declared limit. Once continuation starts, its lifted coordinates must stay in
that interval: a new representative must not jump across a physical stop.
Unrestricted coordinates keep the existing solver conventions.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

from .models import SpatialFourBarGeometry


class PhysicalDomainError(ValueError):
    """A candidate cannot be accepted in the declared physical joint domain."""


def physical_domain_violations(
    geometry: SpatialFourBarGeometry,
    coordinates: Iterable[float],
    *,
    tolerance: float = 0.0,
) -> tuple[str, ...]:
    """Check literal lifted coordinates; never wrap or choose another turn."""

    if not math.isfinite(tolerance) or tolerance < 0.0:
        raise ValueError("physical-domain tolerance must be finite and nonnegative")
    values = tuple(float(value) for value in coordinates)
    specs = tuple(spec for joint in geometry.joints for spec in joint.coordinates)
    if len(values) != len(specs) or not all(math.isfinite(value) for value in values):
        return ("physical coordinates must contain seven finite values",)
    return tuple(
        f"{spec.name}={value:.17g} lies outside [{limit.lower:.17g}, {limit.upper:.17g}]"
        for spec, value in zip(specs, values, strict=True)
        if (limit := spec.physical_limit) is not None
        and (value < limit.lower - tolerance or value > limit.upper + tolerance)
    )


def select_admissible_seed_lift(
    geometry: SpatialFourBarGeometry,
    coordinates: Iterable[float],
    *,
    tolerance: float = 0.0,
) -> tuple[float, ...] | None:
    """Choose admissible periodic seed representatives, preserving explicit lifts.

    Nonperiodic coordinates are never shifted. For a limited periodic coordinate,
    preserve an already admissible supplied lift; otherwise choose the nearest
    equivalent 2*pi lift in the closed interval. This is seed/witness admission,
    not a continuation rule or a complete constrained assembly search.
    """

    if not math.isfinite(tolerance) or tolerance < 0.0:
        raise ValueError("physical-domain tolerance must be finite and nonnegative")
    values = list(float(value) for value in coordinates)
    specs = tuple(spec for joint in geometry.joints for spec in joint.coordinates)
    if len(values) != len(specs) or not all(math.isfinite(value) for value in values):
        return None
    for index, (spec, value) in enumerate(zip(specs, values, strict=True)):
        limit = spec.physical_limit
        if limit is None or limit.lower - tolerance <= value <= limit.upper + tolerance:
            continue
        if not spec.periodic:
            return None
        # SF4 joint rotations and the shared continuation engine use radians
        # with a 2*pi period. A different declared period cannot justify a lift.
        if not math.isclose(spec.period, math.tau, rel_tol=0.0, abs_tol=1e-12):
            return None
        first = math.ceil((limit.lower - tolerance - value) / math.tau)
        last = math.floor((limit.upper + tolerance - value) / math.tau)
        if first > last:
            return None
        turns = max(first, min(0, last))
        values[index] = value + turns * math.tau
    if physical_domain_violations(geometry, values, tolerance=tolerance):
        return None
    return tuple(values)


def declared_domain_bounds(
    geometry: SpatialFourBarGeometry,
) -> tuple[tuple[float, float], ...]:
    """Bounds for a discovery ledger, retaining supplied physical intervals."""

    return tuple(
        (-math.pi, math.pi)
        if spec.physical_limit is None
        else (spec.physical_limit.lower, spec.physical_limit.upper)
        for joint in geometry.joints
        for spec in joint.coordinates
    )
