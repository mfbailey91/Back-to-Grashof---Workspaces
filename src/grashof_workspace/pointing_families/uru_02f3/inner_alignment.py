"""Exact positive inner-shell contacts for the pointwise 02F.3A solver."""

from __future__ import annotations

import math
from fractions import Fraction
from itertools import product

from ..uru_02e.lifts import Branch, branch_lift
from ..uru_02f._predicate_math import Interval
from ..uru_02f.request import digest, encoded
from ..uru_02f.solver import witness_record
from ..uru_02f1.request import calibrated_components, physical_input
from ..uru_02f1.strict_math import cardinal_direction
from ..uru_02f1.verify import rotation_product, verify_pose
from ..uru_02f2.engine import (
    Engine,
    position_input,
)
from ..uru_02f2.engine import (
    reopen_position as reopen_legacy_position,
)
from ..uru_02f2.extension import _axis_rows, _disposition, _named_display_lift
from .rays import parse_ray, sqrt_value

SCHEMA = "uru.02f3a.inner-alignment.v1"
RECEIPT = "uru.02f3a.inner-position.v1"
SOLVER = "02F3A-inner.1"
TOLERANCE = 1e-10
HEADING_RULE = "uru.02f3a.inner-ray.v1"
CONTACT = "exact-inner-alignment"


def inner_geometry(q):
    """Return the exact positive inner radius and signed link alignment."""
    lengths = q.query.exact_lengths
    longest = max(lengths)
    radius = 2 * longest - sum(lengths)
    if (
        min(lengths) <= 0
        or radius <= 0
        or radius * radius != sum(v * v for v in q.query.exact_target)
    ):
        return None
    signs = tuple(1 if length == longest else -1 for length in lengths)
    return radius, signs


def _representations(target, geometry):
    radius, signs = geometry
    x, y, z = (signs[0] * v / radius for v in target)
    radial = sqrt_value(x * x + y * y)
    elbow = (Interval.point(signs[0] * signs[1]), Interval.point(0))
    wrist_alignment = signs[1] * signs[2]
    for sheet, wrist_yaw in product((1,) if x == y == 0 else (1, -1), (1, -1)):
        yaw = (
            None
            if x == y == 0
            else (Interval.point(sheet * x), Interval.point(sheet * y))
        )
        shoulder = (radial.scale(sheet), Interval.point(-z))
        pitch = wrist_yaw * wrist_alignment
        yield (
            (sheet, wrist_yaw, pitch),
            (
                yaw,
                shoulder,
                elbow,
                (Interval.point(wrist_yaw), Interval.point(0)),
                (Interval.point(pitch), Interval.point(0)),
            ),
        )


def _phase(q, geometry):
    radius, signs = geometry
    return [str(signs[2] * value / radius) for value in q.query.exact_target]


def inner_alignment(q):
    """Prove exact stop membership for each coupled source representation."""
    geometry = inner_geometry(q)
    if geometry is None:
        return None
    radius, signs = geometry
    degrees = q.physical_profile.record["units"] == "degrees"
    domains = tuple(calibrated_components(q))
    branches = [
        {
            "source_sheet": sheet,
            "wrist_yaw_cosine": yaw,
            "wrist_pitch_cosine": pitch,
            "axes": [
                _axis_rows(ray, domain, degrees)
                for ray, domain in zip(rays, domains, strict=True)
            ],
        }
        for (sheet, yaw, pitch), rays in _representations(
            q.query.exact_target, geometry
        )
    ]
    return {
        "schema": SCHEMA,
        "physical_id": q.identity,
        "radius": str(radius),
        "link_signs": list(signs),
        "required_direction": _phase(q, geometry),
        "status": _disposition(branches),
        "branches": branches,
    }


def verify_inner_alignment(q, certificate):
    """Reconstruct inner equality, all branch axes, and the source component votes."""
    try:
        geometry = inner_geometry(q)
        keys = {
            "schema",
            "physical_id",
            "radius",
            "link_signs",
            "required_direction",
            "status",
            "branches",
        }
        if (
            geometry is None
            or certificate.keys() != keys
            or certificate["schema"] != SCHEMA
        ):
            return False
        radius, signs = geometry
        if (
            certificate["physical_id"] != q.identity
            or certificate["radius"] != str(radius)
            or encoded(certificate["link_signs"]) != encoded(list(signs))
            or certificate["required_direction"] != _phase(q, geometry)
        ):
            return False
        domains = tuple(calibrated_components(q))
        degrees = q.physical_profile.record["units"] == "degrees"
        for ((sheet, yaw, pitch), rays), row in zip(
            _representations(q.query.exact_target, geometry),
            certificate["branches"],
            strict=True,
        ):
            if row.keys() != {
                "source_sheet",
                "wrist_yaw_cosine",
                "wrist_pitch_cosine",
                "axes",
            } or encoded(
                (
                    row["source_sheet"],
                    row["wrist_yaw_cosine"],
                    row["wrist_pitch_cosine"],
                )
            ) != encoded((sheet, yaw, pitch)):
                return False
            for ray, domain, actual in zip(rays, domains, row["axes"], strict=True):
                if encoded(actual) != encoded(_axis_rows(ray, domain, degrees)):
                    return False
        return certificate["status"] == _disposition(certificate["branches"])
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False


def _display_angles(target, geometry, key):
    radius, signs = geometry
    sheet, wrist_yaw, pitch = key
    x, y, z = (float(signs[0] * v / radius) for v in target)
    return (
        math.atan2(sheet * y, sheet * x),
        math.atan2(-z, sheet * math.hypot(x, y)),
        math.pi if signs[0] != signs[1] else 0.0,
        math.pi if wrist_yaw < 0 else 0.0,
        math.pi if pitch < 0 else 0.0,
    )


def _admitted(q, certificate):
    geometry = inner_geometry(q)
    for (key, rays), row in zip(
        _representations(q.query.exact_target, geometry),
        certificate["branches"],
        strict=True,
    ):
        if all(item["admitted"] is True for item in row["axes"]):
            yield (
                rays,
                row["axes"],
                _display_angles(q.query.exact_target, geometry, key),
            )


def _components_match(witness, axes):
    return all(
        axis["components"] is None
        or any(
            row["component"] == component and row["admitted"] is True
            for row in axis["components"]
        )
        for component, axis in zip(witness["components"], axes, strict=True)
    )


def verify_inner_pose(q, witness, certificate):
    """Check rendering evidence independently. Tolerance here cannot prove a branch."""
    try:
        verify_pose(q, witness)
    except (KeyError, TypeError, ValueError):
        return False
    free = (1,) if q.query.exact_target[:2] == (0, 0) else ()
    if witness["contact"] != CONTACT or tuple(witness["free"]) != free:
        return False
    direction = tuple(float(Fraction(v)) for v in certificate["required_direction"])
    _, separately = rotation_product(q.query.lengths, tuple(witness["source"]))
    if (
        max(math.dist(direction, witness["heading"]), math.dist(direction, separately))
        > TOLERANCE
    ):
        return False
    for rays, axes, phases in _admitted(q, certificate):
        if _components_match(witness, axes) and all(
            ray is None or abs(math.remainder(angle - phase, math.tau)) <= TOLERANCE
            for ray, angle, phase in zip(rays, witness["source"], phases, strict=True)
        ):
            return True
    return False


def inner_witnesses(q, certificate):
    """Lift a verified admitted branch for display without using a tolerant IK hit."""
    if not verify_inner_alignment(q, certificate) or certificate["status"] != "YES":
        return ()
    domains = tuple(calibrated_components(q))
    degrees = q.physical_profile.record["units"] == "degrees"
    answers = {}
    for rays, axes, phases in _admitted(q, certificate):
        free = (1,) if rays[0] is None else ()
        branch = Branch(phases, 0, 1 if phases[4] == 0.0 else -1, free, CONTACT)
        sources = [row.source for row in branch_lift(q.query, q.profile, branch)]
        if degrees:
            closed = []
            for ray, joint, domain, axis, angle in zip(
                rays, q.profile.joints, domains, axes, phases, strict=True
            ):
                named = cardinal_direction(ray) if ray is not None else None
                if ray is None or named is not None:
                    lifted = _named_display_lift(joint, named, domain, axis)
                else:
                    value = joint.select_lift(angle)
                    lifted = value.source_angle if value is not None else None
                closed.append(lifted)
            if all(v is not None for v in closed):
                sources.append(tuple(closed))
        for source in sources:
            witness = witness_record(q, source, contact=branch.contact, free=free)
            if witness is not None and verify_inner_pose(q, witness, certificate):
                answers[witness["witness_id"]] = witness
    return tuple(answers.values())


def exact_inner_heading(q, exact_ray):
    """Translate an exact inner-position certificate into a direction claim."""
    alignment = inner_alignment(q)
    if alignment is None:
        return None
    permitted, _, _ = parse_ray(alignment["required_direction"])
    if exact_ray != permitted:
        kind, reason = "EXCLUDED", "exact-inner-alignment-requires-single-tool-ray"
    else:
        kind, reason = (
            {"YES": "COVERED", "NO": "EXCLUDED", "OPEN": "OPEN"}[alignment["status"]],
            "exact-inner-alignment",
        )
    return {
        "kind": kind,
        "rule": HEADING_RULE,
        "branches": [],
        "reason": reason,
        "required_ray": permitted,
        "inner_alignment": alignment,
    }


def _present(q, source, prior, proof, witness):
    status = proof["status"]
    if prior["strict_status"] == "CONFLICT" or {prior["strict_status"], status} == {
        "YES",
        "NO",
    }:
        status = "CONFLICT"
    rationale = {
        "YES": "Closed inner alignment admits a simultaneous configuration.",
        "NO": "Every inner alignment representation violates a physical stop.",
        "OPEN": "Exact inner alignment applies and a calibrated boundary remains unresolved.",
        "CONFLICT": "Independent strict position evidence disagrees with the inner alignment proof.",
    }
    if status != "YES":
        witness = None
    packet = {
        "schema": RECEIPT,
        "engine": SOLVER,
        "request": {"physical_id": q.identity, "authored": source},
        "alignment": proof,
        "parent_position": prior,
    }
    receipt = {**packet, "sha256": digest(packet)}
    identity = digest((SOLVER, prior["calculation_id"], receipt["sha256"]))
    ids = {
        **prior["identities"],
        "solver": SOLVER,
        "proof_suite": SCHEMA,
        "position_calculation_id": identity,
    }
    body = {
        **prior,
        "status": status,
        "strict_status": status,
        "method": CONTACT,
        "coverage": "OPEN",
        "heading": None,
        "full_pointing": None,
        "pose_status": "VERIFIED_NUMERIC" if witness else "NONE",
        "source_stage": "02F3A-inner",
        "reason": rationale[status],
        "witness": witness,
        "calculation_id": identity,
        "engine": SOLVER,
        "receipt": receipt,
        "identities": ids,
        "receipt_json": encoded(receipt).decode("utf-8"),
    }
    del body["evidence_hash"], body["direction_evidence_hash"]
    seal = digest(body)
    return {
        **body,
        "evidence_hash": seal,
        "direction_evidence_hash": digest(
            (seal, body["heading"], body["full_pointing"])
        ),
    }


class BoundaryEngine:
    """Keep the inherited engine untouched outside the exact positive inner boundary."""

    def __init__(self, *, cache=True):
        self.legacy = Engine(cache=cache)

    def point(self, row, *, binary64=False):
        source = position_input(row, binary64=binary64)
        q = physical_input(source)
        proof = inner_alignment(q)
        prior = self.legacy.point(source)
        if proof is None:
            return prior
        if not verify_inner_alignment(q, proof):
            raise ValueError("inner alignment proof did not reopen")
        witnesses = inner_witnesses(q, proof)
        return _present(q, source, prior, proof, next(iter(witnesses), None))


def reopen_position(row, record):
    """Require the inner packet exactly at applicable contacts and reopen its legacy baseline."""
    source = position_input(row)
    q = physical_input(source)
    if inner_geometry(q) is None:
        return reopen_legacy_position(source, record)
    receipt = record["receipt"]
    if receipt.get("schema") != RECEIPT:
        raise ValueError("missing required inner alignment proof")
    proof = receipt["alignment"]
    if not verify_inner_alignment(q, proof):
        raise ValueError("invalid inner alignment proof")
    prior = reopen_legacy_position(source, receipt["parent_position"])
    witness = record["witness"]
    if witness is not None and (
        proof["status"] != "YES" or not verify_inner_pose(q, witness, proof)
    ):
        raise ValueError("inner alignment display evidence did not reopen")
    reopened = _present(q, source, prior, proof, witness)
    if encoded(reopened) != encoded(record):
        raise ValueError("inner position receipt or displayed evidence changed")
    return reopened
