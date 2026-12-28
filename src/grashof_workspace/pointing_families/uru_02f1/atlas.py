"""Signed F2 pose search with replayable positive sites and bounded work."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from math import comb, prod, tau
from typing import Any

from ..limits import LiftedIntervalSet
from ..uru_02e.lifts import branch_lift, validate_profile
from ..uru_02f.arrangement import Stratum, _fast_branches, axis_events, groups, strata
from ..uru_02f.coordinates import Geometry
from ..uru_02f.cuts import build_cuts
from ..uru_02f.request import digest
from .endpoints import PreparedAtlas, prepare_atlas, prepared_key


@dataclass(frozen=True, slots=True)
class WorkLimits:
    cuts: int = 256
    graph_pairs: int = 8192
    events: int = 18_000
    strata: int = 18_000
    branches: int = 576_000
    lifts: int = 576_000
    coefficient_bits: int = 4096

    def validate(self) -> None:
        if any(type(v) is not int or v < 1 for v in asdict(self).values()):
            raise ValueError("atlas work limits require positive integers")


def site_record(row: Stratum, signs: tuple[int, ...], request_id: str, branch: str) -> dict[str, Any]:
    core = {"request_id": request_id, "stratum": row.id, "dimension": row.dim,
            "sample": [row.x.as_list(), row.s.as_list()], "walls": row.bounds,
            "signs": signs, "branch": branch, "kind": "numerical-signed-site"}
    return {**core, "id": digest(core)}


def _display(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    high = sorted(rows, key=lambda row: (
        -min((v for v in row["witness"]["stop_clearance"] if v is not None), default=tau),
        row["witness"]["witness_id"],
    ))
    representatives: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row in high:
        pose = row["witness"]
        family = tuple(row["site"]["signs"]), tuple(pose["free"]), tuple(pose["components"])
        representatives.setdefault(family, row)
    selected = list(representatives.values())[:24]
    chosen = {row["witness"]["witness_id"] for row in selected}
    return (selected + [row for row in high if row["witness"]["witness_id"] not in chosen])[:24]


def search_atlas(
    request: Any, *, max_strata: int = 18_000, limits: WorkLimits | None = None,
    prepared: PreparedAtlas | None = None, inventory: bool = False,
) -> dict[str, Any]:
    """Keep successful, numerically verified representatives from the signed chart.

    The working binary64 stop directions organize representatives. Neither
    exhaustion nor absence of a representative supplies an exclusion.
    """
    validate_profile(request.profile)
    request_id = request.identity
    limits = limits or WorkLimits(strata=max_strata)
    limits.validate()
    metrics: Counter[str] = Counter()
    witness_sites: dict[str, dict[str, Any]] = {}
    abandoned = "signed chart did not find a numerical pose"

    def finish() -> dict[str, Any]:
        retained = list(witness_sites.values())
        shown = _display(retained)
        first = shown[0] if shown else None
        return {"schema": "uru.02f1.signed-sites.v1", "request_id": request_id,
                "compiled_profile_id": request.profile.digest, "strict_status": "OPEN",
                "status": "YES" if first else "OPEN", "coverage": "OPEN", "reason": abandoned,
                "witness": first["witness"] if first else None, "site": first["site"] if first else None,
                "alternatives": shown, "observed_count": len(retained), "counts": dict(metrics),
                "inventory": retained if inventory else None, "limits": asdict(limits)}

    if prepared is None:
        try:
            prepared = prepare_atlas(request)
        except (ArithmeticError, ValueError) as exc:
            abandoned = f"source endpoint transport unavailable: {exc}"
            return finish()
    if prepared.key != prepared_key(request):
        raise ValueError("stale prepared endpoint chart")
    # The public machine runner supplies only immutable artifacts made by
    # prepare_atlas or independently reopened under the same mechanism key.
    # This branch consumes stored cut directions without trig recomputation.
    values = {(i, t): (c, s) for i, t, c, s in prepared.rows}
    expected_cuts = 18 + sum(2 if i in (2, 3) else 1 for i, _, _, _ in prepared.rows)
    metrics["endpoint_slots"] = len(values)
    metrics["attempted_cuts"] = expected_cuts
    if expected_cuts > limits.cuts:
        abandoned = "deterministic cut cap reached before allocation"
        return finish()
    g = Geometry.normalized(request.query)
    cuts = build_cuts(g, values)
    metrics["cuts"] = len(cuts)
    max_bits = max(max(abs(v.numerator).bit_length(), v.denominator.bit_length())
                   for cut in cuts for v in (cut.alpha, cut.beta, cut.gamma, cut.delta))
    metrics["coefficient_bits"] = max_bits
    if max_bits > limits.coefficient_bits:
        abandoned = "coefficient precision cap reached before event construction"
        return finish()
    grouped = groups(cuts)
    pairs = comb(len(grouped), 2)
    metrics["attempted_graph_pairs"] = pairs
    if pairs > limits.graph_pairs:
        abandoned = "deterministic graph-pair cap reached before allocation"
        return finish()
    events_bound = 2+2*(pairs+sum(not c.alpha for c in cuts))
    metrics["event_capacity_bound"] = events_bound
    if events_bound > limits.events:
        abandoned = "deterministic event capacity cap reached before allocation"
        return finish()
    events = axis_events(g, cuts, grouped)
    metrics["graph_pairs"] = pairs
    metrics["events"] = len(events)
    try:
        for row in strata(g, events, grouped):
            if metrics["strata"] >= limits.strata:
                abandoned = "declared stratum budget exhausted"
                break
            metrics["strata"] += 1
            metrics[f"dim{row.dim}"] += 1
            for branch in _fast_branches(g, row.x, row.s):
                if metrics["branches"] >= limits.branches:
                    abandoned = "declared signed branch budget exhausted"
                    return finish()
                metrics["branches"] += 1
                if any(i not in branch.free and not joint.lift_ranges(value)
                       for i, (joint, value) in enumerate(zip(request.profile.joints, branch.angles, strict=True), 1)):
                    continue
                domains = [request.profile.joints[i-1].source_domain() for i in branch.free]
                lifts = prod(len(v.components) for v in domains if isinstance(v, LiftedIntervalSet))
                if metrics["lifts"]+lifts > limits.lifts:
                    abandoned = "declared physical lift budget exhausted"
                    return finish()
                metrics["lifts"] += lifts
                for w in branch_lift(request.query, request.profile, branch):
                    if w.witness_id not in witness_sites:
                        witness_sites[w.witness_id] = {"witness": w.as_dict(),
                            "site": site_record(row, branch.signs, request_id, branch.label)}
            if witness_sites and not inventory:
                abandoned = "stopped at first chart site with an admitted numerical pose"
                break
    except ArithmeticError as exc:
        abandoned = f"unclassified chart arithmetic: {exc}"
    if witness_sites and inventory and abandoned == "signed chart did not find a numerical pose":
        abandoned = "full numerical inventory of this chart; exact global coverage remains OPEN"
    return finish()
