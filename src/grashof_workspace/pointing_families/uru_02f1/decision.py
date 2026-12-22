"""Proof grades and one position adjudicator shared by point and bulk callers."""
from __future__ import annotations

from typing import Any

from ..uru_02f.request import digest

STAGES = ("rules", "rules_atlas", "combined")
SOURCE_LIMIT = {"rules": 0, "contact": 1, "F2": 1, "angular-bound": 1, "02E": 2, "02C": 2}


def evidence(calc: dict[str, Any], method: str, source: str, grade: str, value: str,
             proof: dict[str, Any] | None = None, pose: dict[str, Any] | None = None) -> dict[str, Any]:
    vote = {"calculation_id": calc["id"], "request_id": calc["request_id"], "method": method,
            "source_stage": source, "grade": grade, "status": value, "proof": proof, "witness": pose}
    return {**vote, "id": digest(vote)}


def _score(vote):
    pose = vote["witness"]
    clearance = min((x for x in pose["stop_clearance"] if x is not None), default=7.) if pose else -1.
    return (vote["grade"] == "STRICT", pose is not None, clearance, vote["id"])


def adjudicate(votes: list[dict[str, Any]], stage: str, trace: list[dict[str, Any]]) -> dict[str, Any]:
    level = STAGES.index(stage)
    eligible = [v for v in votes if SOURCE_LIMIT[v["source_stage"]] <= level]
    yes = [v for v in eligible if v["grade"] == "STRICT" and v["status"] == "YES"]
    no = [v for v in eligible if v["grade"] == "STRICT" and v["status"] == "NO"]
    witnesses = [v for v in eligible if v["witness"] is not None]
    coverage = "OPEN"
    if yes and no:
        return {"status": "CONFLICT", "strict_status": "CONFLICT", "pose_status": "NONE",
                "coverage": coverage, "method": "conflicting_strict_proofs", "source_stage": None,
                "reason": "opposed independently checked proofs for the same physical request",
                "evidence": sorted(v["id"] for v in yes + no), "witness": None}
    if no:
        winner = min(no, key=lambda v: (SOURCE_LIMIT[v["source_stage"]], v["id"]))
        return {"status": "NO", "strict_status": "NO", "pose_status": "REJECTED" if witnesses else "NONE",
                "coverage": coverage, "method": winner["method"], "source_stage": winner["source_stage"],
                "reason": "complete independent exclusion", "evidence": [winner["id"]], "witness": None}
    if yes or witnesses:
        winner = max(yes or witnesses, key=_score)
        pose = winner["witness"]
        pose_evidence = winner["id"]
        if pose is None and witnesses:
            alternative = max(witnesses, key=_score)
            pose, pose_evidence = alternative["witness"], alternative["id"]
        return {"status": "YES", "strict_status": "YES" if yes else "OPEN",
                "pose_status": "VERIFIED_NUMERIC" if pose is not None else "NONE",
                "coverage": coverage, "method": winner["method"], "source_stage": winner["source_stage"],
                "reason": "verified analytic construction" if yes else "dual FK and physical stops",
                "evidence": list(dict.fromkeys([winner["id"], pose_evidence])), "witness": pose}
    relevant = [t["method"] for t in trace if SOURCE_LIMIT[t["stage"]] <= level]
    return {"status": "OPEN", "strict_status": "OPEN", "pose_status": "NONE", "coverage": coverage,
            "method": "unresolved", "source_stage": None,
            "reason": "no eligible proof or verified pose after " + (", ".join(relevant) or "no applicable rule"),
            "evidence": [], "witness": None}
