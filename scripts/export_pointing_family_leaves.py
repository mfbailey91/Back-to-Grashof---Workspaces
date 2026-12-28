"""Run the six fixed PL-ABCD leaf controls and export exact saved poses for the lab."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import resource
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families.leaves import (
    POSITION_TOLERANCE,
    ROTATION_TOLERANCE,
    FixedPositionParent,
)
from grashof_workspace.pointing_families.source import fk, query, task_jacobian
from grashof_workspace.spatial_experiments.decomposition_certificate import DecompositionCertificate
from grashof_workspace.spatial_fourbar_solver.assembly import physical_state
from grashof_workspace.spatial_fourbar_solver.constraints import IndependentBodyProblem
from grashof_workspace.spatial_fourbar_solver.continuation import (
    SeedStatus,
    SF4ContinuationSettings,
    physical_state_distance,
    trace_component,
)

# Each numerical job starts from this independently checked position witness.
# The labels refer to the independent all-assembly oracles, not trace coverage.
CASES = {
    "B-full": (
        (0.5, 1.0, 0.2),
        (0.8, 0.0, 0.0),
        (
            1.7512207219888725,
            -2.3579483116773026,
            0.17017125067319724,
            1.601995087686962,
            -1.0282526442263193,
        ),
    ),
    "B-partial": (
        (0.5, 1.0, 0.2),
        (1.4, 0.0, 0.0),
        (
            0.8134850220416106,
            -1.2642109455590282,
            0.09649229200635533,
            0.9072549148451038,
            -0.5637447758374249,
        ),
    ),
    "C-full": (
        (1.0, 1.0, 0.5),
        (0.05, 0.0, 0.0),
        (
            1.1343209236067748,
            0.9787084867754191,
            0.0458211858495878,
            2.651317037710204,
            -4.437860257646958,
        ),
    ),
    "C-partial": (
        (1.0, 1.0, 0.5),
        (1.99 - 0.5 * 112 / 113, 0.5 * 15 / 113, 0.0),
        (
            0.14578302416835662,
            1.1490362720771943,
            0.3696802700429107,
            -2.0969272530395493,
            0.6931152556209177,
        ),
    ),
    "D-full": (
        (1.0, 1.0, 0.5),
        (1.2, 0.0, 0.0),
        (
            -0.5400159582269621,
            2.430350592753035,
            2.4721785996200136,
            -2.04374280725329,
            2.495708349188313,
        ),
    ),
    "D-partial": (
        (1.0, 1.0, 0.5),
        (1.7, 0.0, 0.0),
        (
            -0.6528562908005042,
            2.259409530760989,
            2.26414336422555,
            -1.7257284660974737,
            1.6161927760429007,
        ),
    ),
}
SETTINGS = SF4ContinuationSettings(maximum_steps_per_ray=192)
WALL_LIMIT_S = 90
RSS_LIMIT_KIB = 512 * 1024
SOURCE_FILES = (
    "src/grashof_workspace/pointing_families/source.py",
    "src/grashof_workspace/pointing_families/leaves.py",
    "src/grashof_workspace/spatial_fourbar_solver/continuation.py",
    "src/grashof_workspace/spatial_fourbar_solver/constraints.py",
    "src/grashof_workspace/spatial_fourbar_solver/registry.py",
    "scripts/export_pointing_family_leaves.py",
)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def source_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def finite_section_metrics(samples):
    phase = np.array([sample["beta"] for sample in samples])
    residues = np.sort(np.mod(phase, math.tau))
    max_gap = float(np.max(np.diff(np.append(residues, residues[0] + math.tau))))
    return {
        "sample_count": len(samples),
        "unwrapped_beta_min": float(np.min(phase)),
        "unwrapped_beta_max": float(np.max(phase)),
        "observed_angle_span_rad": float(np.ptp(phase)),
        "largest_circular_sample_gap_rad": max_gap,
        "coverage_authority": "observed samples on this ray only",
    }


def source_diagnostics(child, point, q):
    """Independently compare analytic source constraint tangent and child lift."""
    pose = fk(child.parent.family, child.parent.lengths, q)
    task = task_jacobian(pose)
    lam = child.seed_virtual.lam
    normal = np.array((-math.sin(lam), math.cos(lam), 0.0))
    source_jacobian = np.vstack((task[:3] / child.parent.scale, normal @ task[3:]))
    x, dx = np.array(point.lifted_coordinates), np.array(point.tangent)
    step = 1e-6
    derivative = (
        child.physical_coordinates(x + step * dx, q) - child.physical_coordinates(x - step * dx, q)
    ) / (2 * step)
    source_rank_values = np.linalg.svd(source_jacobian, compute_uv=False)
    derivative_norm = float(np.linalg.norm(derivative))
    tangent_error = (
        None
        if derivative_norm < 1e-8 or source_rank_values[-1] < 1e-8
        else float(np.linalg.norm(source_jacobian @ derivative / derivative_norm))
    )
    return {
        "source_position_sigma_min": float(child.parent.position_singular_values(q)[-1]),
        "source_section_sigma_min": float(source_rank_values[-1]),
        "source_tangent_constraint_error": tangent_error,
    }


def run_case(case_id):
    family, expected_class = case_id.split("-")
    lengths, target, seed = CASES[case_id]
    parent = FixedPositionParent(family, lengths, target)
    child = parent.freeze(seed)
    normalized = query(family, lengths, target)
    loop = child.problem
    independent = IndependentBodyProblem(child.geometry)
    trace = trace_component(loop, independent, np.zeros(7), SETTINGS)
    result = {
        "id": case_id,
        "family": family,
        "pointing_exact_class": expected_class.upper(),
        "lengths": lengths,
        "target": target,
        "lambda": child.seed_virtual.lam,
        "seed_physical_coordinates": seed,
        "seed_virtual": asdict(child.seed_virtual),
        "geometry": child.geometry.to_json_dict(),
        "geometry_sha256": child.geometry.geometry_sha256,
        "query": asdict(normalized),
        "seed": asdict(trace.seed),
        "rays": [],
        "settings": asdict(SETTINGS),
        "samples": [],
        "reconstruction_status": "UNMEASURED_COLLECTIVE_SECTION_IMAGE",
        "leaf_family_coverage": "EXACT_SET_RELATION_ONLY",
        "evidence_method": "NUMERICAL_RESOLUTION",
    }
    if trace.seed.status is not SeedStatus.ACCEPTED:
        result["status"] = "REJECTED_SEED"
        return result
    state_id = physical_state(child.geometry, np.zeros(7)).state_sha256
    for ray in trace.rays:
        samples = []
        previous_q = seed
        for point in ray.points:
            q = child.physical_coordinates(point.lifted_coordinates, previous_q)
            previous_q = q
            virtual = child.virtual_coordinates(point.lifted_coordinates)
            audit = child.audit_lift(point.coordinates, q)
            if (
                audit.normalized_position_error > POSITION_TOLERANCE
                or audit.pointing_error > ROTATION_TOLERANCE
                or audit.rotation_matrix_error > 2 * ROTATION_TOLERANCE
            ):
                raise ValueError(f"Child point failed independent source lift audit: {audit}")
            samples.append(
                {
                    "q": [float(angle) for angle in q],
                    "beta": virtual.beta,
                    "alpha": virtual.alpha,
                    "residual": max(
                        point.fast_residual_norm,
                        audit.normalized_position_error,
                        audit.rotation_matrix_error,
                    ),
                    "s": point.arclength,
                    "sigma": point.smallest_singular_value,
                    "coordinates": list(point.lifted_coordinates),
                    "source_lift": asdict(audit),
                    "source_diagnostics": source_diagnostics(child, point, q),
                    "independent_body_audit": asdict(point.independent_audit),
                }
            )
        last_point = ray.points[-1]
        return_residual = (
            physical_state_distance(loop, np.zeros(7), np.array(last_point.coordinates)).maximum
            if ray.returned
            else None
        )
        winding = None
        if ray.returned:
            winding = round((samples[-1]["beta"] - samples[0]["beta"]) / math.tau)
        result["rays"].append(
            {
                "direction": ray.direction,
                "termination": ray.termination.value,
                "returned": ray.returned,
                "accepted_arclength": ray.accepted_arclength,
                "winding_beta": winding,
                "return_residual": return_residual,
                "section": finite_section_metrics(samples),
                "events": [asdict(event) for event in ray.events],
                "rejections": [asdict(rejection) for rejection in ray.rejections],
                "samples": samples,
            }
        )
    chosen = max(result["rays"], key=lambda ray: (ray["returned"], len(ray["samples"])))
    display = chosen["samples"]
    max_samples = 181
    if len(display) > max_samples:
        indices = np.linspace(0, len(display) - 1, max_samples).round().astype(int)
        display = [display[index] for index in indices]
    has_motion = len(display) > 1 and chosen["accepted_arclength"] > 0.0
    result["status"] = (
        "RETURNED_PHYSICAL"
        if chosen["returned"]
        else ("VERIFIED_OPEN_TRACE" if has_motion else "UNRESOLVED_NO_MOTION")
    )
    result["samples"] = (
        [
            {key: sample[key] for key in ("q", "beta", "alpha", "s", "residual", "sigma")}
            for sample in display
        ]
        if has_motion
        else []
    )
    result["section"] = chosen["section"]
    result["return_residual"] = chosen["return_residual"]
    result["winding_beta"] = chosen["winding_beta"]
    result["component"] = state_id
    result["component_return_status"] = result["status"]
    result["designated_axis_coverage"] = (
        ("RETURNED_NONZERO_WINDING" if chosen["winding_beta"] else "MEASURED_SPAN_ONLY")
        if has_motion
        else "UNKNOWN"
    )
    measured_points = [sample for ray in result["rays"] for sample in ray["samples"]]
    max_position = max(
        point["source_lift"]["normalized_position_error"] for point in measured_points
    )
    position_singular = min(
        point["source_diagnostics"]["source_position_sigma_min"] for point in measured_points
    )
    section_singular = min(
        point["source_diagnostics"]["source_section_sigma_min"] for point in measured_points
    )
    tangent_errors = [
        point["source_diagnostics"]["source_tangent_constraint_error"]
        for point in measured_points
        if point["source_diagnostics"]["source_tangent_constraint_error"] is not None
    ]
    closed_status = "LOCAL_ONLY" if has_motion else "UNRESOLVED"
    result["decomposition_certificate"] = DecompositionCertificate(
        source_chain_id=f"pl-abcd-{family}",
        fixed_position_problem_id=case_id,
        source_component_id=state_id,
        source_mobility=2,
        joint_kind_sequence=tuple(child.geometry.family.value),
        joint_role_sequence=(
            "U_v",
            *(f"{letter}_phys" for letter in child.geometry.family.value[1:]),
        ),
        cyclic_origin_role="U_v",
        designated_task_joint_role="U_v:beta",
        reduction_operations=(
            "exact_position_fix",
            "physical_axis_aggregation",
            "freeze_lambda",
            "independent_body_local_loop_continuation",
        ),
        reduced_topology=child.geometry.family.value,
        coordinate_map="source q and fixed-lambda virtual coordinates to body-local SF4 deltas",
        inverse_or_reconstruction_map="SF4 deltas to q, with D shoulder XYZ to physical ZYZ",
        task_map="d = Rz(lambda) Ry(beta) ez, beta = seed_beta - tool_b",
        rank_and_nullity_checks={
            "seed_child_rank": 6,
            "seed_child_nullity": 1,
            "min_source_position_sigma": position_singular,
            "min_source_section_sigma": section_singular,
        },
        coordinate_regrouping_residuals={
            "max_tool_rotation_matrix_error": max(
                point["source_lift"]["rotation_matrix_error"] for point in measured_points
            ),
        },
        closure_residuals={
            "max_child_and_lift_residual": max(point["residual"] for point in measured_points)
        },
        tangent_subspace_error=max(tangent_errors, default=None),
        trajectory_position_error_m=None,
        trajectory_pointing_error=max(
            point["source_lift"]["pointing_error"] for point in measured_points
        ),
        trajectory_joint_map_error_rad=None,
        component_correspondence="single seeded child trace; no independent source component census",
        joint_limit_correspondence="full periodic physical rotations, no mechanical limits",
        axis_aggregation_status="EXACT_GLOBAL",
        closed_mechanism_status=closed_status,
        status=closed_status,
        failure_or_scope_reason="Source-lifted verified motion scope only; mathematical section "
        "set relation and numerical component authority are separate.",
        candidates=(),
        aggregated=None,
        evidence={
            "max_normalized_position_error": max_position,
            "explicit_source_lift_present": True,
            "component_return_status": result["component_return_status"],
            "standalone_sf4_accepted_for_reconstruction": False,
        },
    ).to_json_dict()
    return result


def peak_rss_kib():
    maximum = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return maximum // 1024 if sys.platform == "darwin" else maximum


def rss_guard(stop):
    while not stop.wait(0.08):
        if peak_rss_kib() > RSS_LIMIT_KIB:
            os._exit(73)


def worker_case(case_id, path):
    stop = threading.Event()
    with_rss_limit = threading.Thread(target=rss_guard, args=(stop,), daemon=True)
    with_rss_limit.start()
    try:
        result = run_case(case_id)
        result["peak_rss_kib"] = peak_rss_kib()
        if result["peak_rss_kib"] > RSS_LIMIT_KIB:
            sys.exit(73)
        pending = path.with_suffix(".pending")
        write_json(pending, result)
        pending.rename(path)
    finally:
        stop.set()
        with_rss_limit.join()


def bounded_worker(script, case_id, path):
    start = time.monotonic()
    try:
        worker = subprocess.run(
            (sys.executable, str(script), "--case", case_id, "--worker", str(path)),
            capture_output=True,
            text=True,
            timeout=WALL_LIMIT_S,
            check=False,
        )
        code = worker.returncode
        failure = ("rss_limit" if code == 73 else worker.stderr[-3000:]) if code else None
    except subprocess.TimeoutExpired:
        code, failure = None, "wall_time_limit"
    return {
        "id": case_id,
        "kind": "fixed_source_leaf_bidirectional_continuation",
        "seed_physical_coordinates": CASES[case_id][2],
        "runtime_s": time.monotonic() - start,
        "return_code": code,
        "failure_reason": failure,
    }


def adopt_worker(path, old_root, ledger):
    old = json.loads((old_root / "ledger.json").read_text())
    source = dict(old["source_sha256"])
    current = dict(ledger["source_sha256"])
    source.pop("scripts/export_pointing_family_leaves.py")
    current.pop("scripts/export_pointing_family_leaves.py")
    if source != current or old["settings"] != ledger["settings"] or old["jobs"]:
        raise ValueError("Orphaned worker lacks matching source and policy identity")
    original = old_root / "B-full.json"
    if not original.is_file():
        raise ValueError("Expected a complete B-full worker result to adopt")
    case = json.loads(original.read_text())
    if (
        case["id"] != "B-full"
        or case["seed_physical_coordinates"] != list(CASES["B-full"][2])
        or case["status"] != "RETURNED_PHYSICAL"
        or not case["samples"]
    ):
        raise ValueError("B-full recovery requires its original completed worker result")
    shutil.copyfile(original, path)
    return {
        "id": case["id"],
        "kind": "fixed_source_leaf_bidirectional_continuation",
        "seed_physical_coordinates": CASES["B-full"][2],
        "runtime_s": None,
        "elapsed_from_launch_to_artifact_s": (
            original.stat().st_mtime_ns - (old_root / "ledger.json").stat().st_mtime_ns
        )
        / 1e9,
        "peak_rss_kib": None,
        "return_code": 0,
        "failure_reason": None,
        "record_source": "verbatim completed original worker artifact",
        "supervisor_incident": "Initial sandboxed external RSS monitor was denied after the "
        "worker completed. This case is accounted once and was not rerun.",
        "original_supervisor_sha256": old["source_sha256"][
            "scripts/export_pointing_family_leaves.py"
        ],
    }


def export(out, root, adopt):
    out.mkdir(parents=True)
    script = Path(__file__).resolve()
    baseline = subprocess.run(
        ("git", "rev-parse", "HEAD"), cwd=root, capture_output=True, text=True, check=True
    ).stdout.strip()
    ledger = {
        "schema_version": "pl_abcd_leaf_ledger_v1",
        "program": "PL-ABCD",
        "git_head": baseline,
        "source_sha256": {file: source_sha(root / file) for file in SOURCE_FILES},
        "maximum_attempts": len(CASES),
        "wall_budget_s_per_case": WALL_LIMIT_S,
        "rss_limit_kib": RSS_LIMIT_KIB,
        "settings": asdict(SETTINGS),
        "jobs": [],
    }
    export_fields = (
        "id",
        "lengths",
        "target",
        "lambda",
        "samples",
        "status",
        "geometry_sha256",
        "component",
        "section",
        "return_residual",
        "winding_beta",
        "evidence_method",
        "reconstruction_status",
        "leaf_family_coverage",
        "designated_axis_coverage",
        "component_return_status",
    )
    cases = {family: [] for family in "BCD"}
    write_json(out / "ledger.json", ledger)
    for case_id in CASES:
        path = out / f"{case_id}.json"
        job = (
            adopt_worker(path, adopt, ledger)
            if adopt and case_id == "B-full"
            else bounded_worker(script, case_id, path)
        )
        job["disposition"] = "UNRESOLVED_FAILED_ATTEMPT"
        if job["return_code"] == 0 and path.is_file():
            case = json.loads(path.read_text())
            job["disposition"] = case["status"]
            job["geometry_sha256"] = case["geometry_sha256"]
            job["output_sha256"] = source_sha(path)
            job["peak_rss_kib"] = case.get("peak_rss_kib")
            if case["samples"]:
                cases[case["family"]].append({field: case[field] for field in export_fields})
        ledger["jobs"].append(job)
        write_json(out / "ledger.json", ledger)
    evidence = json.dumps(cases, separators=(",", ":"), allow_nan=False)
    (out / "families_evidence.js").write_text(
        "// Generated by scripts/export_pointing_family_leaves.py.\n"
        f"globalThis.PointingFamiliesEvidence = {evidence};\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New output directory. Existing evidence is kept.")
    parser.add_argument("--case", choices=CASES, help=argparse.SUPPRESS)
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--adopt-b-full", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker and args.case:
        worker_case(args.case, args.worker)
    elif args.out:
        export(args.out, Path(__file__).resolve().parents[1], args.adopt_b_full)
    else:
        parser.error("--out is required for the campaign")


if __name__ == "__main__":
    main()
