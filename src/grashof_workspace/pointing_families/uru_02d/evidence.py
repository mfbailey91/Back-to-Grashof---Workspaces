"""Point evidence for the frozen 02C reference and the 02D comparison."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, fields
from typing import Any

from grashof_workspace.pointing_families.limited_a_position import (
    _independent_position,
    position,
)
from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.source import fk

Vector = tuple[float, float, float]
Stops = tuple[tuple[float, float] | None, ...]
SOLVER = "uru-02c-direct-position-v3"


def canonical_json(value: object) -> str:
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class PointRequest:
    arm: str
    lengths: Vector
    stops_deg: Stops
    target: Vector
    direction: Vector = (0.0, 0.0, 1.0)
    provenance: str = "authored-decimal"
    direction_provenance: str = "authored-cardinal"
    expression: str | None = None
    requested_grid: int = 52
    effective_grid: int = 52
    heading_count: int = 126
    budget: int | None = None
    method: str = "A-point"
    solver: str = SOLVER
    frame: str = "base_xyz"
    units: str = "common_length_and_degrees"

    def __post_init__(self) -> None:
        if any(len(v) != 3 or not all(map(math.isfinite, v))
               for v in (self.lengths, self.target, self.direction)):
            raise ValueError("lengths, target and direction must be finite triples")
        if min(self.lengths[:2]) <= 0 or self.lengths[2] < 0:
            raise ValueError("require positive proximal lengths and nonnegative terminal length")
        if not math.isclose(math.hypot(*self.direction), 1.0, rel_tol=0, abs_tol=2e-12):
            raise ValueError("direction must be unit length")
        if len(self.stops_deg) != 5 or any(
            len(s) != 2 or not all(map(math.isfinite, s)) or s[0] > s[1]
            for s in self.stops_deg if s is not None
        ):
            raise ValueError("expected five free or closed lifted joint stops")
        if self.frame != "base_xyz" or self.units != "common_length_and_degrees":
            raise ValueError("unsupported frame or units")
        if min(self.requested_grid, self.effective_grid, self.heading_count) < 1:
            raise ValueError("positive grid and heading counts required")
        if self.budget is not None and self.budget < 0:
            raise ValueError("budget cannot be negative")

    def _payload(self) -> dict[str, Any]:
        effective: list[tuple[float, float] | None] = []
        for stop in self.stops_deg:
            if stop is None or stop[1] - stop[0] >= 360:
                effective.append(None)
            else:
                lower = stop[0] % 360.0
                effective.append((math.radians(lower),
                                  math.radians(lower + stop[1] - stop[0])))
        return {**asdict(self), "effective_stops_rad": effective,
                "schema": "uru-02d-point-v1"}

    @property
    def request_id(self) -> str:
        return hashlib.sha256(canonical_json(self._payload()).encode()).hexdigest()

    def record(self) -> dict[str, Any]:
        return {**self._payload(), "request_id": self.request_id}

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> PointRequest:
        payload = {field.name: record[field.name] for field in fields(cls)}
        for key in ("lengths", "target", "direction"):
            payload[key] = tuple(payload[key])
        payload["stops_deg"] = tuple(None if s is None else tuple(s)
                                     for s in payload["stops_deg"])
        query = cls(**payload)
        if canonical_json(query.record()) != canonical_json(record):
            raise ValueError("request identity or canonical fields changed")
        return query

    def profile(self) -> LimitProfile:
        return LimitProfile.from_degrees(name="02D physical stops", family="A",
                                         intervals=self.stops_deg)


@dataclass(frozen=True)
class PointingState:
    position: str
    pointing: str
    full_layer: str
    heading: str
    finite_mask: bool


def pointing_state(
    position_decision: str, heading: str, *, full_excluded: bool,
    coverage_proved: bool, finite_mask: bool,
) -> PointingState:
    """Apply claims already verified for the exact same physical request."""
    exclusion = full_excluded or heading == "NO"
    directly_reached = position_decision == "YES" or heading == "YES"
    conflict = ((position_decision == "NO" and (directly_reached or coverage_proved))
                or (coverage_proved and exclusion))
    if conflict or "CONFLICT" in (position_decision, heading):
        return PointingState("CONFLICT", "CONFLICT", "QUARANTINED", heading, finite_mask)
    if position_decision == "NO":
        return PointingState("NO", "NONE", "EXCLUDED", heading, finite_mask)
    if coverage_proved:
        return PointingState("YES", "FULL", "CONFIRMED", heading, finite_mask)
    if directly_reached:
        return PointingState("YES", "PARTIAL" if exclusion else "UNKNOWN",
                             "EXCLUDED" if exclusion else "POSSIBLE", heading, finite_mask)
    return PointingState("UNKNOWN", "UNKNOWN", "EXCLUDED" if exclusion else "OPEN",
                         heading, finite_mask)


def validate_witness(request: PointRequest, q_rad: tuple[float, ...]) -> dict[str, Any] | None:
    if len(q_rad) != 5 or not request.profile().admits_literal(q_rad):
        return None
    source = fk("A", request.lengths, q_rad)
    production = math.dist(source.position, request.target)
    independent = math.dist(_independent_position(request.lengths, q_rad), request.target)
    threshold = 1e-10 * sum(request.lengths)
    if not math.isfinite(production + independent) or max(production, independent) > threshold:
        return None
    return {
        "q_rad": q_rad, "q_deg": tuple(map(math.degrees, q_rad)),
        "production_residual": production, "independent_residual": independent,
        "tolerance": threshold, "tool_heading": source.direction.tolist(),
    }


def evaluate_position(request: PointRequest) -> dict[str, Any]:
    result = position(request.lengths, request.target, request.profile())
    witness = validate_witness(request, result.witness.source_angles) if result.witness else None
    decision: str = result.decision
    if decision == "YES" and witness is None:
        decision = "CONFLICT"
    elif decision == "NO" and not (result.exhaustive and result.proof_status == "PROVED"):
        decision = "UNKNOWN"
    return {
        "request_id": request.request_id, "decision": decision,
        "reason": result.unresolved_reason or result.method,
        "scope": "point-only", "witness": witness,
        "proof": asdict(result.refinement) if result.refinement else None,
        "exhaustive": result.exhaustive,
    }
