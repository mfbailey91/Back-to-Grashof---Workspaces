"""Replay saved seed-section events without taking continuation steps."""

from __future__ import annotations

import json
import math
from bisect import bisect_left
from pathlib import Path

import numpy as np

from grashof_workspace.parameter_atlas import uuru_pilot, uuru_reference
from grashof_workspace.spatial_experiments.implicit_manifold import wrapped_delta
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
)
from grashof_workspace.spatial_fourbar_solver.continuation import (
    EventKind,
    _audit_passes,
    _independent_audit,
    _localize_seed_section,
    physical_state_distance,
)
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry


def _events(evidence):
    geometry = SpatialFourBarGeometry.from_json_dict(
        evidence["case"]["geometry"]["standalone"]["geometry"]
    )
    fast = FastLoopProblem(geometry)
    independent = IndependentBodyProblem(geometry)
    trace = uuru_reference._trace_from_json(evidence["trace"])
    settings = trace.settings
    seed = np.asarray(trace.seed.coordinates)
    tangent = np.asarray(trace.seed_tangent)
    axis = next(axis for axis in geometry.designated_axes if axis.axis.value == "a")
    index = geometry.coordinate_names.index(axis.coordinate_name)
    periodic = fast.periodic_coordinates

    def section(coordinates):
        return float(tangent @ wrapped_delta(np.asarray(coordinates), seed, periodic))

    for ray in trace.rays:
        arclengths = [point.arclength for point in ray.points]
        for event in ray.events:
            if event.kind not in (EventKind.PHYSICAL_RETURN, EventKind.NEAR_RETURN_REJECTED):
                continue
            # An accepted event retains the unlocalized step before the localized point.
            # Both have the same arclength. The first sample at that arclength is the guess.
            right = bisect_left(arclengths, event.arclength)
            if right == 0 or right >= len(arclengths) or arclengths[right] != event.arclength:
                raise ValueError("Saved event has no matching continuation bracket")
            left, guess = ray.points[right - 1 : right + 1]
            candidate = np.asarray(event.coordinates)
            replay = _localize_seed_section(
                fast, np.asarray(guess.coordinates), seed, tangent, settings
            )
            body_audit = _independent_audit(independent, candidate)
            distance = physical_state_distance(fast, seed, candidate)
            fast_norm = float(np.linalg.norm(fast.residual(candidate)))
            section_norm = abs(section(candidate))
            candidate_lift = guess.lifted_coordinates + wrapped_delta(
                candidate, np.asarray(guess.coordinates), periodic
            )
            signed_turns = (
                axis.sign
                * (candidate_lift[index] - ray.points[0].lifted_coordinates[index])
                / math.tau
            )
            yield {
                "direction": ray.direction,
                "event_kind": event.kind.value,
                "termination": ray.termination.value,
                "event_arclength": event.arclength,
                "bracket_arclength": [left.arclength, guess.arclength],
                "bracket_section": [section(left.coordinates), section(guess.coordinates)],
                "section_residual": section_norm,
                "fast_residual": fast_norm,
                "augmented_residual": math.hypot(fast_norm, section_norm),
                "fast_tolerance": settings.corrector_residual_tolerance,
                "section_localization_tolerance": settings.section_localization_tolerance,
                "independent_audit_passed": _audit_passes(body_audit, settings),
                "independent_translation_error": body_audit.maximum_normalized_translation_error,
                "independent_angular_error": body_audit.maximum_angular_constraint_error,
                "physical_distance": distance.maximum,
                "u_cross_distance": distance.maximum_u_cross_rotation_rad,
                "physical_return_tolerance": settings.physical_return_tolerance,
                "tangent_dot": float(dict(event.details)["tangent_dot"]),
                "signed_a_turns": float(signed_turns),
                "replay_fast_residual": float(np.linalg.norm(fast.residual(replay))),
                "replay_section_residual": abs(section(replay)),
                "replay_independent_audit_passed": _audit_passes(
                    _independent_audit(independent, replay), settings
                ),
                "replay_difference": float(
                    np.linalg.norm(wrapped_delta(replay, candidate, periodic))
                ),
            }


def main():
    repo = Path.cwd().resolve()
    report = uuru_reference.run(repo, launch=False, recorded=True)
    results = {
        "run_sha256": report["run_sha256"],
        "charged_new_jobs": 0,
        "controls": {},
    }
    for case_id, control in report["controls"].items():
        reference = report["identity"]["retained_attempts"][case_id]
        attempts = [{"divisor": 1, **reference}, *control["refinements"]]
        runs = []
        for attempt in attempts:
            path = repo / attempt["receipt"]
            if uuru_pilot._file_sha(path) != attempt["sha256"]:
                raise ValueError(f"Receipt changed during audit: {path}")
            evidence = json.loads(path.read_bytes())["payload"]["evidence"]
            runs.append(
                {
                    "divisor": attempt["divisor"],
                    "receipt_sha256": attempt["sha256"],
                    "events": list(_events(evidence)),
                }
            )
        results["controls"][case_id] = {"status": control["status"], "traces": runs}
    print(json.dumps(results, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
