"""Bounded F/G leaf campaign plus the separate analytic G-REGULAR circuit."""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
from export_pointing_family_leaves import (
    RSS_LIMIT_KIB,
    WALL_LIMIT_S,
    finite_section_metrics,
    peak_rss_kib,
    rss_guard,
    source_diagnostics,
    source_sha,
    write_json,
)

from grashof_workspace.pointing_families.extended_leaves import (
    RANK_TOLERANCE,
    ExtendedFixedPositionParent,
    regular_g_leaf,
    regular_g_roll_coordinates,
)
from grashof_workspace.pointing_families.leaves import POSITION_TOLERANCE, ROTATION_TOLERANCE
from grashof_workspace.spatial_experiments.decomposition_certificate import DecompositionCertificate
from grashof_workspace.spatial_fourbar_solver.assembly import physical_state
from grashof_workspace.spatial_fourbar_solver.constraints import IndependentBodyProblem
from grashof_workspace.spatial_fourbar_solver.continuation import (
    SeedStatus,
    SF4ContinuationSettings,
    physical_state_distance,
    trace_component,
)

SETTINGS = SF4ContinuationSettings(maximum_steps_per_ray=192)
F_LENGTHS = (0.5, 1.0, 0.2)
CASES = {"F-full", "F-partial", "G-regular"}
BASELINE = "37f2cca"
LEGACY_LEDGER = Path("results/pointing_families/leaves/ledger.json")
SOURCE_FILES = (
    "src/grashof_workspace/pointing_families/source.py",
    "src/grashof_workspace/pointing_families/leaves.py",
    "src/grashof_workspace/pointing_families/extended_leaves.py",
    "src/grashof_workspace/spatial_fourbar_solver/continuation.py",
    "src/grashof_workspace/spatial_fourbar_solver/constraints.py",
    "src/grashof_workspace/spatial_fourbar_solver/registry.py",
    "scripts/export_pointing_family_leaves.py",
    "scripts/export_extended_pointing_leaves.py",
)
LAB_FIELDS = (
    "id", "lengths", "target", "lambda", "samples", "status", "geometry_sha256", "component",
    "section", "return_residual", "winding_beta", "winding_alpha", "evidence_method",
    "reconstruction_status", "leaf_family_coverage", "designated_axis_coverage",
    "component_return_status", "source_ranks", "section_role", "analytical_fixture", "analytic",
)


def f_seed(target, d):
    """Build a deterministic positive base-circle root independently of browser IK."""
    a, b, c = F_LENGTHS
    w = np.asarray(target) - c * d
    radial = math.hypot(w[0], w[1])
    root = (float(np.dot(w, w)) + a * a - b * b) / (2.0 * a * radial)
    q1 = math.atan2(w[1], w[0]) + math.acos(root)
    f = (w - a * np.array((math.cos(q1), math.sin(q1), 0.0))) / b
    m = np.cross(f, d)
    m /= np.linalg.norm(m)
    world = np.column_stack((f, m, np.cross(f, m)))
    c1, s1 = math.cos(q1), math.sin(q1)
    unbase = np.array(((c1, s1, 0.0), (-s1, c1, 0.0), (0.0, 0.0, 1.0)))
    shoulder = unbase @ world
    q2 = math.atan2(shoulder[1, 0], shoulder[0, 0])
    q3 = math.atan2(-shoulder[2, 0], math.hypot(shoulder[0, 0], shoulder[1, 0]))
    q4 = math.atan2(shoulder[2, 1], shoulder[2, 2])
    local_d = world.T @ d
    q5 = math.atan2(-local_d[2], local_d[0])
    return (q1, q2, q3, q4, q5)


def case_leaf(case_id):
    if case_id == "G-regular":
        return regular_g_leaf()
    if case_id == "F-full":
        target, direction = (0.8, 0.0, 0.0), np.array((0.2, 0.3, math.sqrt(0.87)))
    elif case_id == "F-partial":
        target, direction = (1.4, 0.0, 0.0), np.array((0.8, 0.36, 0.48))
    else:
        raise ValueError(f"Unknown leaf control: {case_id}")
    return ExtendedFixedPositionParent("F", F_LENGTHS, target).freeze(f_seed(target, direction))


def describe(child, case_id, *, method):
    parent = child.parent
    return {
        "id": case_id,
        "family": parent.family,
        "pointing_exact_class": "FULL" if case_id == "F-full" else "PARTIAL",
        "lengths": parent.lengths,
        "target": parent.target,
        "lambda": child.seed_virtual.lam,
        "seed_physical_coordinates": child.seed_q,
        "seed_virtual": asdict(child.seed_virtual),
        "geometry": child.geometry.to_json_dict(),
        "geometry_sha256": child.geometry.geometry_sha256,
        "reference_length": child.geometry.reference_length,
        "source_ranks": asdict(parent.ranks(child.seed_q, child.seed_virtual.lam)),
        "section_role": "U_v:beta for pointing; U_v:alpha for internal orientation",
        "reconstruction_status": "UNMEASURED_COLLECTIVE_SECTION_IMAGE",
        "leaf_family_coverage": "EXACT_SET_RELATION_ONLY",
        "evidence_method": method,
        "analytic": method == "ANALYTICAL_CLOSED_FORM",
        "analytical_fixture": "G-REGULAR" if parent.family == "G" else f"BF-{case_id.split('-')[1]}",
    }


def verify_lift(child, coords, q):
    audit = child.audit_lift(coords, q)
    if (
        audit.normalized_position_error > POSITION_TOLERANCE
        or audit.pointing_error > ROTATION_TOLERANCE
        or audit.rotation_matrix_error > 2 * ROTATION_TOLERANCE
    ):
        raise ValueError(f"Independent source lift failed: {audit}")
    return audit


def output_sample(child, coords, q, s, residual, sigma):
    audit = verify_lift(child, coords, q)
    virtual = child.virtual_coordinates(coords)
    return {
        "q": [float(value) for value in q],
        "beta": virtual.beta,
        "alpha": virtual.alpha,
        "residual": max(residual, audit.normalized_position_error, audit.rotation_matrix_error),
        "s": s,
        "sigma": sigma,
        "coordinates": [float(value) for value in coords],
        "source_lift": asdict(audit),
        "source_ranks": asdict(child.parent.ranks(q, virtual.lam)),
    }


def trace_ray_record(child, ray):
    samples = []
    hint = child.seed_q
    native_rank_stop = False
    for point in ray.points:
        coords = point.lifted_coordinates
        q = child.physical_coordinates(coords, hint)
        sample = output_sample(
            child, coords, q, point.arclength, point.fast_residual_norm, point.smallest_singular_value
        )
        ranks = sample["source_ranks"]
        if (
            ranks["position_rank"] < 3
            or ranks["fixed_section_rank"] < 4
            or ranks["physical_spherical_rank"] < 3
        ):
            native_rank_stop = True
            break
        sample["source_diagnostics"] = source_diagnostics(child, point, q)
        sample["independent_body_audit"] = asdict(point.independent_audit)
        samples.append(sample)
        hint = q
    returned = ray.returned and not native_rank_stop
    result = {
        "direction": ray.direction,
        "termination": "PHYSICAL_SOURCE_RANK_LOSS" if native_rank_stop else ray.termination.value,
        "kernel_termination": ray.termination.value,
        "returned": returned,
        "accepted_arclength": samples[-1]["s"] if samples else 0.0,
        "winding_beta": None,
        "winding_alpha": None,
        "return_residual": None,
        "section": finite_section_metrics(samples) if samples else None,
        "events": [asdict(event) for event in ray.events],
        "rejections": [asdict(rejection) for rejection in ray.rejections],
        "samples": samples,
    }
    if returned:
        for name in ("alpha", "beta"):
            result[f"winding_{name}"] = round((samples[-1][name] - samples[0][name]) / math.tau)
        result["return_residual"] = physical_state_distance(
            child.problem, np.zeros(7), np.array(ray.points[-1].coordinates)
        ).maximum
    return result


def light_samples(samples):
    return [
        {name: sample[name] for name in ("q", "beta", "alpha", "residual", "s", "sigma")}
        for sample in samples
    ]


def certificate(result, child, measured_points):
    status = "LOCAL_ONLY" if result["samples"] else "UNRESOLVED"
    def minimum(key):
        return min(sample["source_ranks"][key] for sample in measured_points)

    tangent_errors = [
        sample["source_diagnostics"]["source_tangent_constraint_error"]
        for sample in measured_points
        if sample["source_diagnostics"]["source_tangent_constraint_error"] is not None
    ]
    return DecompositionCertificate(
        source_chain_id=f"pl-abcdfg-{child.parent.family}",
        fixed_position_problem_id=result["id"],
        source_component_id=result["component"],
        source_mobility=2,
        joint_kind_sequence=tuple(child.geometry.family.value),
        joint_role_sequence=("U_v", *(f"{kind}_phys" for kind in child.geometry.family.value[1:])),
        cyclic_origin_role="U_v",
        designated_task_joint_role="U_v:beta",
        reduction_operations=(
            "exact_position_fix", "physical_axis_aggregation", "freeze_lambda",
            "downstream_seed_local_spherical_chart", "independent_body_local_loop_continuation",
        ),
        reduced_topology=child.geometry.family.value,
        coordinate_map="Frozen source q and virtual orientation to ordered seed-relative SF4 deltas",
        inverse_or_reconstruction_map=(
            f"SF4 XYZ spherical delta to physical {'ZYX' if child.parent.family == 'F' else 'ZYZ'}"
            " with previous source angles as lift hint"
        ),
        task_map="d = Rz(lambda) Ry(beta) ez, beta = seed_beta - tool_b",
        rank_and_nullity_checks={
            "seed_child_rank": 6,
            "seed_child_nullity": 1,
            "min_source_position_sigma": minimum("position_sigma_min"),
            "min_source_section_sigma": minimum("fixed_section_sigma_min"),
            "min_physical_spherical_sigma": minimum("physical_spherical_sigma_min"),
        },
        coordinate_regrouping_residuals={
            "max_rotation_matrix_error": max(
                sample["source_lift"]["rotation_matrix_error"] for sample in measured_points
            ),
        },
        closure_residuals={
            "max_child_and_lift_residual": max(sample["residual"] for sample in measured_points),
        },
        tangent_subspace_error=max(tangent_errors, default=None),
        trajectory_position_error_m=None,
        trajectory_pointing_error=max(
            sample["source_lift"]["pointing_error"] for sample in measured_points
        ),
        trajectory_joint_map_error_rad=None,
        component_correspondence="One seeded local physical component, no global census",
        joint_limit_correspondence="Unrestricted periodic source R coordinates",
        axis_aggregation_status="EXACT_GLOBAL",
        closed_mechanism_status=status,
        status=status,
        candidates=(),
        aggregated=None,
        failure_or_scope_reason=(
            "Only verified source-lifted numerical motion. Registry acceptance, all-component"
            " correspondence and numerical reconstruction authority remain separate."
        ),
        evidence={
            "explicit_source_lift_present": True,
            "component_return_status": result["component_return_status"],
            "standalone_sf4_accepted_for_reconstruction": False,
            "max_normalized_position_error": max(
                sample["source_lift"]["normalized_position_error"] for sample in measured_points
            ),
        },
    ).to_json_dict()


def run_case(case_id):
    child = case_leaf(case_id)
    result = describe(child, case_id, method="NUMERICAL_RESOLUTION")
    problem = child.problem
    trace = trace_component(problem, IndependentBodyProblem(child.geometry), np.zeros(7), SETTINGS)
    result.update(seed=asdict(trace.seed), settings=asdict(SETTINGS), samples=[], rays=[])
    if trace.seed.status is not SeedStatus.ACCEPTED:
        result["status"] = "REJECTED_SEED"
        return result
    result["rays"] = [trace_ray_record(child, ray) for ray in trace.rays]
    chosen = max(result["rays"], key=lambda ray: (ray["returned"], len(ray["samples"])))
    samples = chosen["samples"]
    has_motion = len(samples) > 1 and chosen["accepted_arclength"] > 0.0
    status = (
        "RETURNED_PHYSICAL" if chosen["returned"] else
        "VERIFIED_OPEN_TRACE" if has_motion else "UNRESOLVED_NO_MOTION"
    )
    coverage = "UNKNOWN"
    if has_motion:
        if chosen["winding_beta"]:
            coverage = "RETURNED_NONZERO_WINDING"
        elif chosen["section"]["observed_angle_span_rad"] <= 2 * ROTATION_TOLERANCE:
            coverage = "MEASURED_ZERO_POINTING_SPAN"
        else:
            coverage = "MEASURED_SPAN_ONLY"
    result.update(
        status=status,
        samples=light_samples(samples) if has_motion else [],
        section=chosen["section"],
        return_residual=chosen["return_residual"],
        winding_beta=chosen["winding_beta"],
        winding_alpha=chosen["winding_alpha"],
        component=physical_state(child.geometry, np.zeros(7)).state_sha256,
        component_return_status=status,
        designated_axis_coverage=coverage,
    )
    measured = [sample for ray in result["rays"] for sample in ray["samples"]]
    if measured:
        result["decomposition_certificate"] = certificate(result, child, measured)
    return result


def exact_g_circuit():
    child = regular_g_leaf()
    problem = child.problem
    result = describe(child, "G-analytic-roll", method="ANALYTICAL_CLOSED_FORM")
    full_samples = []
    hint = child.seed_q
    for s in np.linspace(0.0, math.tau, 129):
        x = regular_g_roll_coordinates(float(s))
        q = child.physical_coordinates(x, hint)
        hint = q
        sigma = np.linalg.svd(problem.jacobian(x), compute_uv=False)[-1]
        sample = output_sample(
            child, x, q, float(s), float(np.linalg.norm(problem.residual(x))), float(sigma),
        )
        if sigma < RANK_TOLERANCE or sample["source_ranks"]["physical_spherical_rank"] != 3:
            raise ValueError("Explicit G circuit failed regularity verification")
        full_samples.append(sample)
    result.update(
        status="ANALYTIC_REGULAR_ROLL_CIRCUIT",
        component_return_status="ANALYTIC_PERIODIC_RETURN",
        component=physical_state(child.geometry, np.zeros(7)).state_sha256,
        section=finite_section_metrics(full_samples),
        winding_beta=0,
        winding_alpha=1,
        designated_axis_coverage="EXACT_SINGLE_DIRECTION_ON_THIS_CIRCUIT",
        return_residual=physical_state_distance(
            problem, np.zeros(7), regular_g_roll_coordinates(math.tau)
        ).maximum,
        sampled_source_lift_checks=full_samples,
        samples=light_samples(full_samples),
        numeric_continuation_used=False,
    )
    result["section"]["coverage_authority"] = "analytic roll identity verified at source samples"
    return result


def worker(case_id, path):
    stop = threading.Event()
    guard = threading.Thread(target=rss_guard, args=(stop,), daemon=True)
    guard.start()
    try:
        cpu_start = time.process_time()
        result = run_case(case_id)
        result["cpu_runtime_s"] = time.process_time() - cpu_start
        result["peak_rss_kib"] = peak_rss_kib()
        if result["peak_rss_kib"] > RSS_LIMIT_KIB:
            sys.exit(73)
        temp = path.with_suffix(".pending")
        write_json(temp, result)
        temp.rename(path)
    finally:
        stop.set()
        guard.join()


def supervise(script, case_id, path):
    started = time.monotonic()
    try:
        result = subprocess.run(
            (sys.executable, str(script), "--worker", str(path), "--case", case_id),
            timeout=WALL_LIMIT_S,
            capture_output=True,
            text=True,
            check=False,
        )
        code = result.returncode
        reason = "RSS_CAP" if code == 73 else result.stderr[-3000:] if code else None
    except subprocess.TimeoutExpired:
        code, reason = None, "WALL_CAP"
    return {
        "supervisor_elapsed_s": time.monotonic() - started,
        "return_code": code,
        "failure_reason": reason,
    }


def lab_record(result):
    return {key: result[key] for key in LAB_FIELDS}


def export(out, root, selected):
    out.mkdir(parents=True)
    earlier = json.loads((root / LEGACY_LEDGER).read_bytes())
    carried = {
        family: sum(job["id"].startswith(f"{family}-") for job in earlier["jobs"])
        for family in "BCD"
    }
    source = {file: source_sha(root / file) for file in SOURCE_FILES}
    ledger = {
        "schema_version": "pl_abcdfg_leaf_ledger_v1",
        "program": "PL-ABCDFG",
        "input_branch_baseline": BASELINE,
        "working_head": subprocess.run(
            ("git", "rev-parse", "HEAD"), cwd=root, text=True, capture_output=True, check=True
        ).stdout.strip(),
        "source_sha256": source,
        "carried_ledger": str(LEGACY_LEDGER),
        "carried_ledger_sha256": source_sha(root / LEGACY_LEDGER),
        "carried_attempt_counts": carried,
        "campaign_total_attempt_cap": 60,
        "campaign_per_family_attempt_cap": 12,
        "allocated_new_attempts": len(selected),
        "wall_cap_s_per_attempt": WALL_LIMIT_S,
        "rss_cap_kib_per_attempt": RSS_LIMIT_KIB,
        "settings": asdict(SETTINGS),
        "jobs": [],
    }
    if sum(carried.values()) + len(selected) > ledger["campaign_total_attempt_cap"]:
        raise ValueError("Fresh runs would exceed the carried campaign total")
    write_json(out / "ledger.json", ledger)
    results = {"F": [], "G": []}
    script = Path(__file__).resolve()
    for case_id in selected:
        path = out / f"{case_id}.json"
        child = case_leaf(case_id)
        job = {
            "id": case_id,
            "attempt": 1,
            "geometry_sha256": child.geometry.geometry_sha256,
            "seed_physical_coordinates": child.seed_q,
            "disposition": "STARTED",
        }
        ledger["jobs"].append(job)
        write_json(out / "ledger.json", ledger)
        job.update(supervise(script, case_id, path))
        job["disposition"] = "UNRESOLVED_FAILED_ATTEMPT"
        if path.is_file() and job["return_code"] == 0:
            case = json.loads(path.read_bytes())
            if case["geometry_sha256"] != job["geometry_sha256"]:
                raise ValueError("Worker geometry does not match the nominated seed")
            job.update(
                disposition=case["status"], output_sha256=source_sha(path),
                peak_rss_kib=case["peak_rss_kib"], cpu_runtime_s=case["cpu_runtime_s"],
            )
            if case["samples"]:
                results[case["family"]].append(lab_record(case))
        write_json(out / "ledger.json", ledger)
    analyt = exact_g_circuit()
    write_json(out / "G-analytic-roll.json", analyt)
    ledger["analytic_artifact_sha256"] = source_sha(out / "G-analytic-roll.json")
    ledger["analytic_artifact_continuation_charge"] = 0
    write_json(out / "ledger.json", ledger)
    def js(value):
        return json.dumps(value, separators=(",", ":"), allow_nan=False)

    (out / "families_fg_evidence.js").write_text(
        "// Generated by scripts/export_extended_pointing_leaves.py\n"
        f"globalThis.PointingFamiliesExtendedEvidence = {js(results)};\n"
        f"globalThis.PointingFamiliesAnalyticEvidence = {js({'G': [lab_record(analyt)]})};\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--case", choices=sorted(CASES), action="append")
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    cases = sorted(CASES) if not args.case else args.case
    if len(cases) != len(set(cases)):
        parser.error("The proposed controls have one run each by default")
    if args.worker is not None and len(cases) == 1:
        worker(cases[0], args.worker)
    elif args.out is not None and args.worker is None:
        export(args.out, Path(__file__).resolve().parents[1], cases)
    else:
        parser.error("Choose a new output directory using --out")


if __name__ == "__main__":
    main()
