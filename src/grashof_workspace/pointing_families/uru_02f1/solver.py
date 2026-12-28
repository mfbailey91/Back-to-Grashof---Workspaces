"""One graded execution path for point, bulk and exported inspections."""
from __future__ import annotations

from typing import Any

from ..uru_02f import predicates as old
from ..uru_02f.request import Request, digest
from ..uru_02f.solver import _chart_witness, _direct_witness, shell, witness_record
from .cache import MechanismCache, Prepared
from .decision import STAGES, adjudicate, evidence
from .exclusion import context, verify_no
from .request import Policy, wrap
from .verify import INHERITED_NO, verify_pose, verify_vote


def _pose(q, source, witness=None):
    options = {} if witness is None else {"free": witness.free, "contact": witness.contact,
                                         "incident": witness.incident_assemblies}
    record = witness_record(q, tuple(source), **options)
    if record is not None:
        try:
            verify_pose(q, record)
        except ValueError:
            return None
    return record


def rule_candidates(q: Request, prepared: Prepared, options: Policy):
    p = context(q, prepared)
    names = (
        ("zero-terminal-proximal", old.zero_terminal),
        ("yaw-elbow", old.yaw_elbow),
        ("fixed-wrist-pitch", old.fixed_wrist_pitch),
        ("base-wrist-ellipse", old.base_wrist),
        ("symmetric-pitch", old.symmetric_pitch),
        ("coupled-elbow-pitch", old.coupled_elbow_pitch),
        ("first-three-distance", old.first_three_distance),
        ("five-stop-boxes", lambda ctx: old._box_result(ctx, options.box_budget, True)),
    )
    for method, run in names:
        if method == "zero-terminal-proximal" and p.c:
            continue
        result = run(p)
        if result.decision == "NO":
            if method in INHERITED_NO and verify_no(q, prepared, method, result.certificate):
                yield method, "NO", result.certificate, None
            else:
                yield method, "UNCHECKED", None, None
        elif result.decision == "YES" and result.witness is not None:
            pose = _pose(q, result.witness.source, result.witness)
            yield method, "YES" if pose else "REJECTED", None, pose
        else:
            yield method, "ABSTAIN", None, None


def decide(q: Request, *, policy: Policy | None = None, bulk: bool = False,
           authored: dict[str, Any] | None = None, cache: MechanismCache | None = None,
           atlas_cache: dict[str, Any] | None = None) -> dict[str, Any]:
    """Bulk selects the same policy and record as a point calculation."""
    settings = policy if policy is not None else Policy()
    original = wrap(q, authored)
    calc = settings.record(q)
    prepared = cache.for_request(q) if cache is not None else Prepared.build(q)
    trace, votes = [], []

    def add(method, stage, status, proof=None, pose=None):
        trace.append({"method": method, "stage": stage, "outcome": status})
        if status in {"YES", "NO"}:
            vote = evidence(calc, method, stage, "STRICT" if proof is not None and stage != "F2" else "NUMERIC",
                            status, proof, pose)
            if vote["grade"] == "STRICT" and (method not in INHERITED_NO or stage != "rules"):
                verify_vote(q, prepared, calc, vote)
            if vote["id"] not in {v["id"] for v in votes}:
                votes.append(vote)

    ideal = shell(q)
    if ideal is not None:
        add(ideal.method, "rules", ideal.status, ideal.certificate)
    else:
        from .guards import exact_guards

        for guard in exact_guards(q):
            pose = _pose(q, guard.witness.source, guard.witness) if guard.witness is not None else None
            add(guard.method, "rules", guard.status, guard.certificate, pose)
    if settings.challenge or not votes:
        for method, outcome, proof, pose in rule_candidates(q, prepared, settings):
            add(method, "rules", outcome, proof, pose)
            if not settings.challenge and outcome in {"YES", "NO"}:
                break

    rules = adjudicate(votes, "rules", trace)
    if ideal is None and (rules["strict_status"] == "OPEN" or settings.force_atlas or settings.challenge):
        from .contact import forced_contact

        contact = forced_contact(q)
        if contact is not None:
            pose = _pose(q, contact.witness.source, contact.witness) if contact.witness is not None else None
            add(contact.method, "contact", contact.status, contact.certificate, pose)
        else:
            add("lateral-contact", "contact", "ABSTAIN")

        if settings.force_atlas or settings.challenge or adjudicate(votes, "rules_atlas", trace)["status"] == "OPEN":
            from .atlas import search_atlas

            options: dict[str, Any] = {"max_strata": settings.atlas_strata}
            if atlas_cache is not None:
                if prepared.key not in atlas_cache:
                    from .endpoints import prepare_atlas

                    atlas_cache[prepared.key] = prepare_atlas(q)
                options["prepared"] = atlas_cache[prepared.key]
            chart = search_atlas(q, **options)
            if chart["status"] == "YES":
                try:
                    native = chart["witness"]
                    pose = witness_record(q, tuple(native["source"]), contact=native["contact"],
                                          free=tuple(native["free"]), incident=native["incident_assemblies"])
                    candidate = evidence(calc, "signed-atlas", "F2", "NUMERIC", "YES", chart, pose)
                    verify_vote(q, prepared, calc, candidate)
                except ValueError:
                    add("signed-atlas", "F2", "REJECTED")
                else:
                    add("signed-atlas", "F2", "YES", chart, pose)
            else:
                add("signed-atlas", "F2", "OPEN")

    if adjudicate(votes, "rules_atlas", trace)["status"] == "OPEN":
        from .angular_boxes import angular_box_rule

        bound = angular_box_rule(q, prepared, max_boxes=settings.angular_boxes, max_depth=settings.angular_depth)
        if bound is not None:
            add("signed-angular-boxes", "angular-bound", "NO", bound)
        else:
            add("signed-angular-boxes", "angular-bound", "OPEN")

    if settings.assisted and adjudicate(votes, "rules_atlas", trace)["status"] == "OPEN":
        for stage, method, find in (("02E", "02E_signed_yaw_assistance", lambda: _chart_witness(q, settings.yaw_budget)),
                                    ("02C", "02C_constructive_assistance", lambda: _direct_witness(q))):
            candidate = find()
            pose = None if candidate is None else candidate.witness
            if pose is not None:
                try:
                    verify_pose(q, pose)
                except ValueError:
                    pose = None
            add(method, stage, "YES" if pose is not None else "OPEN", pose=pose)
            if pose is not None:
                break

    lanes = {stage: adjudicate(votes, stage, trace) for stage in STAGES}
    body = {"schema": "uru.02f1.receipt.v1", "request": original, "calculation": calc,
            "trace": trace, "evidence": votes, "lanes": lanes}
    return {**body, "sha256": digest(body)}
