"""Audit saved PA-04 samples and compare paths without taking continuation steps."""

from __future__ import annotations

import json
from itertools import pairwise
from pathlib import Path

import numpy as np

from grashof_workspace.parameter_atlas import uuru_pa04 as experiment
from grashof_workspace.parameter_atlas import uuru_pa04_run as run
from grashof_workspace.parameter_atlas import uuru_warm_start as warm
from grashof_workspace.spatial_experiments.implicit_manifold import wrapped_delta
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
)
from grashof_workspace.spatial_fourbar_solver.continuation import (
    SF4ContinuationSettings,
    _audit_passes,
    _independent_audit,
    physical_state_distance,
)
from grashof_workspace.spatial_fourbar_solver.source_uuru import lift_fixed_lambda_coordinates


def verify_samples(evidence):
    if not evidence or "trace" not in evidence:
        return None
    row = evidence["case"]
    target = warm.Case.from_capsule(row["case_id"], row["geometry"])
    problem = FastLoopProblem(target.geometry)
    independent = IndependentBodyProblem(target.geometry)
    settings = SF4ContinuationSettings(**evidence["trace"]["settings"])
    errors = np.zeros(4)
    count = 0
    for ray, samples in zip(evidence["trace"]["rays"], evidence["output_samples"], strict=True):
        for point, saved in zip(ray["points"], samples, strict=True):
            q = np.asarray(point["coordinates"])
            fast = float(np.linalg.norm(problem.residual(q)))
            body = _independent_audit(independent, q)
            assert fast <= settings.corrector_residual_tolerance
            assert _audit_passes(body, settings)
            x = lift_fixed_lambda_coordinates(
                target.query.source_coordinates, point["lifted_coordinates"]
            )
            world = target.source.independent_chain.evaluate(target.source.physical_q(x))
            rotation = target.source.virtual_R(x)
            position = float(np.linalg.norm(world.p - target.source.p_star))
            orientation = float(np.linalg.norm(target.source.residual(x)[3:]))
            pointing = float(np.linalg.norm(world.d - rotation @ target.query.tool_direction_local))
            assert np.linalg.norm(x - saved["source_x"]) <= 1e-12
            assert np.linalg.norm(world.d - saved["pointing_world"]) <= 1e-12
            assert (
                max(
                    abs(position - saved["position_residual_m"]),
                    abs(orientation - saved["orientation_residual_rad"]),
                    abs(pointing - saved["pointing_residual_norm"]),
                )
                <= 1e-12
            )
            assert (
                max(position / target.geometry.reference_length, orientation, pointing)
                <= warm.SOURCE_TOLERANCE
            )
            errors = np.maximum(errors, [fast, position, orientation, pointing])
            count += 1
    assert count == evidence["source_verification"]["sample_count"]
    return dict(
        zip(
            ("samples", "max_fast", "max_position_m", "max_orientation_rad", "max_pointing_norm"),
            [count, *errors.tolist()],
            strict=True,
        )
    )


def points(evidence):
    return [
        np.asarray([item["coordinates"] for item in ray["points"]])
        for ray in evidence["trace"]["rays"]
        if ray["points"]
    ]


def nearest_distances(samples, reference):
    # Work on the periodic angle chart in bounded chunks. These distances
    # describe sample proximity only and do not qualify component identity.
    minima = []
    for batch in np.array_split(samples, max(1, len(samples) // 48)):
        delta = batch[:, None, :] - reference[None, :, :]
        wrapped = np.arctan2(np.sin(delta), np.cos(delta))
        minima.extend(np.linalg.norm(wrapped, axis=2).min(axis=1).tolist())
    return {"maximum": max(minima), "median": float(np.median(minima)), "minimum": min(minima)}


def _load(path):
    return json.loads(path.read_bytes())


def anchor_bracket_census(target, candidate, direct):
    """Evaluate saved points and segments using the frozen gate, with no Newton updates."""
    problem = FastLoopProblem(target.geometry)
    periodic = problem.periodic_coordinates
    settings = SF4ContinuationSettings(**candidate["trace"]["settings"])
    canonical = np.asarray(direct["trace"]["seed_tangent"])
    anchor = np.asarray(target.witness)
    dispositions = []
    for ray in candidate["trace"]["rays"]:
        ray_points = ray["points"]
        if not ray_points:
            continue
        states = [
            physical_state_distance(problem, anchor, point["coordinates"]) for point in ray_points
        ]
        nearest = min(range(len(states)), key=lambda i: states[i].maximum)
        distance = states[nearest]
        local_brackets = []
        for i, (a, b) in enumerate(pairwise(ray_points)):
            if b["arclength"] <= a["arclength"]:
                continue
            left, right = np.asarray(a["lifted_coordinates"]), np.asarray(b["lifted_coordinates"])
            anchor_lift = left - wrapped_delta(np.asarray(a["coordinates"]), anchor, periodic)
            right_local = wrapped_delta(np.asarray(b["coordinates"]), anchor, periodic)
            if (
                np.linalg.norm(right - anchor_lift - right_local)
                > settings.section_localization_tolerance
            ):
                continue
            crossing = experiment._local_crossing(
                anchor_lift,
                left,
                right,
                canonical,
                settings.section_localization_tolerance,
                settings.maximum_step,
            )
            if crossing is not None:
                local_brackets.append(i)
        dispositions.append(
            {
                "direction": ray["direction"],
                "closest_saved_sample_index": nearest,
                "closest_saved_sample_arclength": ray_points[nearest]["arclength"],
                "normalized_translation": distance.maximum_normalized_translation,
                "rotation_rad": distance.maximum_rotation_rad,
                "u_cross_rotation_rad": distance.maximum_u_cross_rotation_rad,
                "maximum_physical_gap": distance.maximum,
                "bracket_left_indices": local_brackets,
            }
        )
    return dispositions


def audit(repo):
    destination = repo / run.DESTINATION
    result = run.execute(repo, destination, launch=False)
    identity, protocol, state = run._load_run(repo, destination, live=False)
    receipts = run._read_attempts(identity, protocol["schedule"], state, destination)
    assert result["historical_jobs"] == 18
    evidence_by_case = {}
    checks = {}
    for slot, record in receipts.items():
        row = protocol["schedule"][int(slot) - 1]
        directory = destination / slot
        if (directory / "worker-input.json").is_file():
            assert _load(directory / "worker-input.json") == row
        evidence = record.get("evidence", {})
        final = evidence.get("final_evidence")
        if final and record["status"] == "returned_numerical":
            assert record["expected_producer"] == record["observed_producer"]
            assert record["observed_producer"] == _load(directory / run.frozen.OBSERVATION)
            assert record["evidence"] == _load(directory / "worker-result.json")
            assert 0 < record["wall_seconds"] <= 120 and record["rss_samples"] > 0
            assert record["peak_sampled_rss_kib"] <= record["sampled_rss_cap_kib"] <= 4 * 1024**2
        candidate_file = directory / "candidate-evidence.json"
        candidate = _load(candidate_file) if candidate_file.exists() else None
        checks[slot] = {
            "disposition": record["status"],
            "final": verify_samples(final),
            "provisional": verify_samples(candidate),
        }
        entry = evidence_by_case.setdefault(row["case_id"], {})
        entry[row["method"]] = {"final": final, "candidate": candidate}
    diagnostics = {}
    for case, entry in evidence_by_case.items():
        candidate = entry.get("assisted", {}).get("candidate")
        direct = entry.get("direct", {}).get("final")
        if not candidate or not direct or not points(candidate) or not points(direct):
            continue
        target = warm.Case.from_capsule(case, candidate["case"]["geometry"])
        problem = FastLoopProblem(target.geometry)
        c, d = np.concatenate(points(candidate)), np.concatenate(points(direct))
        nearest = min(c, key=lambda q: np.linalg.norm(np.arctan2(np.sin(q), np.cos(q))))
        diagnostics[case] = {
            "candidate_to_direct_chart_distance_rad": nearest_distances(c, d),
            "direct_to_candidate_chart_distance_rad": nearest_distances(d, c),
            "closest_candidate_sample_physical_distance_to_anchor": physical_state_distance(
                problem, target.witness, nearest
            ).maximum,
            "saved_ray_anchor_bracket_census": anchor_bracket_census(target, candidate, direct),
        }
    return {
        "run_sha256": result["run_sha256"],
        "charges": result["cumulative_jobs"],
        "new_continuation_jobs_in_this_audit": 0,
        "receipt_checks": checks,
        "posthoc_path_proximity": diagnostics,
    }


if __name__ == "__main__":
    print(json.dumps(audit(Path.cwd().resolve()), indent=2, sort_keys=True, allow_nan=False))
