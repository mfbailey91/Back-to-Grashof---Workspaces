"""Descriptive nearest-sample distances between saved target candidate and direct cycles."""

import json
from pathlib import Path

import numpy as np

from grashof_workspace.parameter_atlas import uuru_pa04_run as run
from grashof_workspace.spatial_fourbar_solver.constraints import FastLoopProblem
from grashof_workspace.spatial_fourbar_solver.continuation import (
    _maximum_rotation_distance,
    _physical_samples_from_coordinates,
    physical_state_distance,
)
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry


def nearest_samples(problem, left, right):
    """Use the solver's composite metric with the observed states only."""
    a = _physical_samples_from_coordinates(problem, left)
    b = _physical_samples_from_coordinates(problem, right)
    distances, nearest = [], []
    for i in range(a.count):
        translation = (
            np.linalg.norm(b.translations - a.translations[i], axis=2).max(axis=1)
            / problem.geometry.reference_length
        )
        rotation = _maximum_rotation_distance(a.rotations[i], b.rotations)
        crosses = _maximum_rotation_distance(a.u_cross_rotations[i], b.u_cross_rotations)
        metric = np.maximum.reduce((translation, rotation, crosses))
        j = int(np.argmin(metric))
        distances.append(float(metric[j]))
        nearest.append(j)
    i = int(np.argmin(distances))
    j = nearest[i]
    check = physical_state_distance(problem, left[i], right[j])
    assert abs(check.maximum - distances[i]) <= 1e-12
    return {
        "from_samples": len(left),
        "to_samples": len(right),
        "minimum": distances[i],
        "median": float(np.median(distances)),
        "maximum": max(distances),
        "closest_pair": [i, j],
        "closest_pair_components": {
            "normalized_translation": check.maximum_normalized_translation,
            "rotation_rad": check.maximum_rotation_rad,
            "u_cross_rotation_rad": check.maximum_u_cross_rotation_rad,
        },
    }


def all_coordinates(evidence):
    return [point["coordinates"] for ray in evidence["trace"]["rays"] for point in ray["points"]]


def audit(repo):
    destination = repo / run.DESTINATION
    identity, protocol, state = run._load_run(repo, destination, live=False)
    attempts = run._read_attempts(identity, protocol["schedule"], state, destination)
    controls = {}
    for i, row in enumerate(protocol["schedule"], start=1):
        if row["method"] == "direct" and str(i) in attempts:
            controls.setdefault(row["case_id"], {})["direct"] = attempts[str(i)]["evidence"][
                "final_evidence"
            ]
        elif row["method"] == "assisted" and str(i) in attempts:
            candidate = destination / str(i) / "candidate-evidence.json"
            if candidate.name in attempts[str(i)].get("artifacts", {}):
                controls.setdefault(row["case_id"], {})["candidate"] = json.loads(
                    candidate.read_bytes()
                )
    output = {}
    for target, evidence in controls.items():
        if evidence.keys() != {"candidate", "direct"}:
            continue
        geometry = SpatialFourBarGeometry.from_json_dict(
            evidence["direct"]["case"]["geometry"]["standalone"]["geometry"]
        )
        problem = FastLoopProblem(geometry)
        candidate, direct = (
            all_coordinates(evidence[method]) for method in ("candidate", "direct")
        )
        output[target] = {
            "candidate_to_direct": nearest_samples(problem, candidate, direct),
            "direct_to_candidate": nearest_samples(problem, direct, candidate),
        }
    return {
        "run_sha256": state["run"],
        "new_charges": 0,
        "interpretation": "Discrete sample distances in the same target geometry",
        "controls": output,
    }


if __name__ == "__main__":
    print(json.dumps(audit(Path.cwd().resolve()), sort_keys=True, indent=2, allow_nan=False))
