"""Pointwise full-pointing grid rows and reusable theorem applications."""

from __future__ import annotations

from collections import Counter

from ..uru_02f.request import digest, encoded
from ..uru_02f3.full import full_pointing, verify_full
from ..uru_02f3.inner_alignment import reopen_position
from ..uru_02f3.nominal import nominal_profile, verify_nominal_profile
from . import spatial
from .grid import ideal_flags
from .history import HistoricalPosition

ROW = "uru.02f4.center.v1"
NOMINAL = "uru.02f4.global-nominal.v1"
FULL_STATES = ("FULL", "NO", "OPEN", "UNCOMPUTED", "CONFLICT")


def _seal(body):
    return {**body, "sha256": digest(body)}


def nominal_scope(q):
    profile = nominal_profile(q)
    if profile is None or not verify_nominal_profile(q, profile):
        return None
    return _seal(
        {
            "schema": NOMINAL,
            "lengths": q.coordinates["lengths"],
            "profile_id": q.physical_profile.key,
            "profile": profile,
        }
    )


def verify_nominal_scope(q, packet):
    body = {key: value for key, value in packet.items() if key != "sha256"}
    return (
        body.keys() == {"schema", "lengths", "profile_id", "profile"}
        and body["schema"] == NOMINAL
        and digest(body) == packet.get("sha256")
        and encoded(body["lengths"]) == encoded(q.coordinates["lengths"])
        and q.physical_profile.key == body["profile_id"]
        and verify_nominal_profile(q, body["profile"])
    )


def _status(value):
    if value == "YES":
        return "FULL"
    if value in FULL_STATES:
        return value
    raise ValueError("unrecognized full-pointing verdict")


def _position(status, strict, method, source, evidence_id=None, pose=None):
    return {
        "status": status,
        "strict_status": strict,
        "method": method,
        "source": source,
        "evidence_id": evidence_id,
        "pose_status": pose,
    }


def _full(status, method, reason, proof, blocked_ray=None):
    canonical = _status(status)
    return {
        "status": canonical,
        "method": method,
        "reason": reason,
        "evidence_id": proof,
        "blocked_ray": blocked_ray,
        "open_cause": reason
        if canonical in {"OPEN", "UNCOMPUTED", "CONFLICT"}
        else None,
    }


class Evaluator:
    """Evaluate one physical lattice. Execution order is immaterial."""

    def __init__(
        self, lattice, *, fallback=True, allow_nominal=True, allow_spatial=True
    ):
        self.lattice = lattice
        geometry = lattice.metadata()
        policy = {
            "fallback": fallback,
            "nominal": allow_nominal,
            "spatial": allow_spatial,
        }
        self.grid = {
            **geometry,
            "geometry_id": geometry["id"],
            "classification_policy": policy,
            "id": digest((geometry["id"], policy, spatial.SCHEMA, NOMINAL, ROW)),
        }
        self.fallback = fallback
        self.sp = spatial.prepare(lattice.template) if allow_spatial else None
        self.nominal = nominal_scope(lattice.template) if allow_nominal else None
        self.global_proof = None
        if self.nominal is not None:
            self.global_proof = {
                "status": "PROVED_EMPTY",
                "method": "nominal-profile-obstruction",
                "reason": "A narrow base yaw sector, one elbow sign and two wrist half-turn gaps obstruct any tip.",
                "proof": self.nominal,
            }
        elif self.sp is not None:
            theorem = spatial.profile_theorem(lattice.template)
            if theorem is not None and not spatial.verify_profile_theorem(
                lattice.template, theorem
            ):
                raise ValueError("global radial/yaw theorem did not reopen")
            if theorem is not None and theorem["empty"] is not None:
                empty = theorem["empty"]
                self.global_proof = {
                    "status": "PROVED_EMPTY" if empty else "PROVED_NONEMPTY",
                    "method": theorem["method"],
                    "reason": (
                        "No target can satisfy the elbow shell and yaw disk together."
                        if empty
                        else "The closed elbow shell and signed yaw wedge overlap, with checked shoulder and wrist constructions."
                    ),
                    "proof": theorem,
                }

    def _inherited_position(self, q, archive, corrected, index, sidecars):
        original = None
        if archive is not None:
            if not isinstance(archive, HistoricalPosition):
                raise ValueError("position archive metadata was not reopened")
            original = archive.fields(index, q.identity, self.grid["source_grid_id"])
        if corrected is None:
            return original, None
        checked = reopen_position(self.lattice.physical(index), corrected)
        if checked["request_id"] != q.identity:
            raise ValueError("different inherited position refinement")
        proof = self._sidecar(sidecars, "position", checked)
        return _position(
            checked["status"],
            checked["strict_status"],
            checked["method"],
            "checked-position",
            proof,
            checked["pose_status"],
        ), original

    @staticmethod
    def _sidecar(sidecars, kind, packet):
        content = {"kind": kind, "proof": packet}
        identity = digest(content)
        sidecars[identity] = content
        return identity

    def _theorem(self, q, ideal, position, sidecars, *, checked_position):
        if ideal["full"] == "NO":
            proof = digest(("ideal-wrist-center-image", q.identity))
            return _full(
                "NO",
                "ideal-impossibility",
                "The ideal arm cannot reach some requisite wrist center.",
                proof,
            )
        if (
            checked_position
            and position["strict_status"] == "NO"
        ):
            return _full(
                "NO",
                "position-exclusion",
                "A reopened strict position proof rules out every tool ray.",
                position["evidence_id"],
            )
        if self.nominal is not None:
            proof = digest((NOMINAL, self.nominal["sha256"], q.identity))
            return _full(
                "NO", "nominal-profile-obstruction", self.global_proof["reason"], proof
            )
        if self.sp is not None:
            proof = spatial.evaluate(q)
            if not spatial.verify(q, proof):
                raise ValueError("spatial verdict did not reopen")
            if proof["status"] != "OPEN" or not self.fallback:
                return _full(
                    proof["status"],
                    proof["method"],
                    proof["reason"],
                    proof["sha256"],
                    proof["missing_ray"],
                )
        if not self.fallback:
            return _full(
                "UNCOMPUTED",
                "pointwise-not-scheduled",
                "A pointwise calculation is required for this profile.",
                None,
            )
        proof = full_pointing(q, self.lattice.policy)
        if not verify_full(q, proof):
            raise ValueError("pointwise full-pointing packet did not reopen")
        reference = self._sidecar(sidecars, "full", proof)
        return _full(
            proof["strict_status"],
            proof["method"],
            proof["reason"],
            reference,
            proof["missing_ray"],
        )

    def verify_row(self, row, *, archive=None, corrected=None):
        try:
            expected, references = self.row(
                row["index"], archive=archive, corrected=corrected
            )
            return encoded(row) == encoded(expected), references
        except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
            return False, {}

    def row(self, index, *, archive=None, corrected=None):
        q = self.lattice.query(index)
        ideal = ideal_flags(q.query.exact_lengths, q.query.exact_target)
        sidecars = {}
        position, archived = self._inherited_position(
            q, archive, corrected, index, sidecars
        )
        full = self._theorem(q, ideal, position, sidecars, checked_position=corrected is not None)
        theoretical = None
        if ideal["position"] == "NO":
            theoretical = _position(
                "NO",
                "NO",
                "ideal-position-exclusion",
                "exact-ideal",
                full["evidence_id"],
            )
        elif full["status"] == "FULL":
            theoretical = _position(
                "YES",
                "YES",
                "implied-by-full-construction",
                "verified-full",
                full["evidence_id"],
            )
        if theoretical:
            if position is not None and {
                position["strict_status"],
                theoretical["strict_status"],
            } == {"YES", "NO"}:
                if archive is not None and corrected is None:
                    archive.reopen_override(self.lattice, index)
                archived = position
                position = _position(
                    "CONFLICT", "CONFLICT", "position-claims-disagree", "quarantined"
                )
                if full["status"] == "FULL":
                    full = _full(
                        "CONFLICT",
                        "contradictory-position-claim",
                        "Position excludes a proved sphere.",
                        full["evidence_id"],
                    )
            elif position is None or position["strict_status"] in {
                "OPEN",
                "UNCOMPUTED",
            }:
                archived = position
                position = theoretical
        if position is None:
            position = _position(
                "UNCOMPUTED", "UNCOMPUTED", "position-not-scheduled", "not-evaluated"
            )
        body = {
            "schema": ROW,
            "index": index,
            "p": self.lattice.coordinate(index),
            "request_id": q.identity,
            "ideal": ideal,
            "limited_position": position,
            "full": full,
            "proof_ref": full["evidence_id"],
        }
        if archived is not None:
            body["archived_position"] = archived
        return body, sidecars


def compare(reference, candidate):
    """Count certified tightening loss and changes in unresolved evidence separately."""
    if encoded(reference["p"]) != encoded(candidate["p"]):
        raise ValueError("workspace comparison substituted the center")
    before, after = reference["full"]["status"], candidate["full"]["status"]
    if before == "NO" and after == "FULL":
        return "conflict"
    if before == "FULL" and after == "NO":
        position = candidate["limited_position"]
        if position["strict_status"] == "NO":
            return "full-and-position-lost"
        if position["status"] == "YES":
            return "full-lost-position-retained"
        return "full-lost-position-unresolved"
    if "CONFLICT" in (before, after):
        return "conflict"
    if before == after:
        return "unchanged"
    if before in {"OPEN", "UNCOMPUTED"} and after in {"FULL", "NO"}:
        return "resolved"
    return "unresolved-change"


def summary(rows):
    result = {
        "full": Counter(),
        "position": Counter(),
        "by_ideal_full": {},
        "methods": Counter(),
    }
    for row in rows:
        full, ideal = row["full"]["status"], row["ideal"]["full"]
        result["full"][full] += 1
        result["by_ideal_full"].setdefault(ideal, Counter())[full] += 1
        result["position"][row["limited_position"]["status"]] += 1
        result["methods"][row["full"]["method"]] += 1
    return result
