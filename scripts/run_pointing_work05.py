"""Export deterministic source-only evidence for Work 05."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import itertools
import json
import math
import os
import subprocess
import sys
from collections.abc import Mapping
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np

from grashof_workspace.parameter_atlas.planar import classify_planar
from grashof_workspace.pointing_families.c import direction as family_c_direction
from grashof_workspace.pointing_families.leaves import FixedPositionParent, virtual_pose
from grashof_workspace.pointing_families.planar_slice import (
    family_c_control_bound,
    marked_grashof_record,
    planar_lifts,
    section_task_jacobian,
    tilted_circle_wrist_interval,
)
from grashof_workspace.pointing_families.section_frame import FAMILY_B_EQUATOR_FRAME
from grashof_workspace.pointing_families.source import fk
from grashof_workspace.spatial_experiments.axis_geometry import AxisLine
from grashof_workspace.spatial_experiments.serial_chain import SerialRevoluteChain
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry

REVIEWED_HEAD = "c48dfd9ef38c2e7bb345f313b107a472b17e2d2a"
SCHEMA = "pointing_program_05_planar_source_release_v1"


def jsonable(value: object) -> Any:
    if dataclasses.is_dataclass(value):
        if isinstance(value, type):
            raise TypeError("dataclass types are not evidence values")
        return jsonable(dataclasses.asdict(value))
    if isinstance(value, Fraction):
        return {
            "numerator": value.numerator,
            "denominator": value.denominator,
            "decimal": float(value),
        }
    if isinstance(value, np.ndarray):
        return jsonable(value.tolist())
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [jsonable(item) for item in value]
    return value


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(jsonable(value), allow_nan=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def independent_source(
    family: str, lengths: tuple[float, float, float]
) -> SerialRevoluteChain:
    """Literal fixed-pin source, independent of the production registry."""

    a, b, c = lengths
    origin = (0.0, 0.0, 0.0)
    elbow = (a, 0.0, 0.0)
    wrist = (a + b, 0.0, 0.0)
    x_axis = (1.0, 0.0, 0.0)
    y_axis = (0.0, 1.0, 0.0)
    z_axis = (0.0, 0.0, 1.0)
    specifications = {
        "A": ((origin, z_axis), (origin, y_axis), (elbow, y_axis), (wrist, z_axis), (wrist, y_axis)),
        "B": ((origin, z_axis), (elbow, z_axis), (elbow, y_axis), (wrist, z_axis), (wrist, y_axis)),
        "C": ((origin, z_axis), (origin, y_axis), (elbow, z_axis), (elbow, y_axis), (wrist, y_axis)),
    }
    return SerialRevoluteChain(
        tuple(AxisLine(point, axis) for point, axis in specifications[family]),
        (a + b + c, 0.0, 0.0),
        x_axis,
        (x_axis, y_axis, z_axis),
    )


def baseline_discriminator() -> dict[str, object]:
    lengths = (1.0, 0.8, 0.3)
    theta = math.pi / 2.0
    q = (theta, 0.0, 0.0, 0.0, 0.0)
    state = fk("B", lengths, q)
    old_error: str | None = None
    try:
        virtual_pose(state.rotation, 0.0)
    except ValueError as error:
        old_error = str(error)
    if old_error is None:
        raise AssertionError("legacy world-meridian chart unexpectedly admitted B equator")
    framed = FAMILY_B_EQUATOR_FRAME.roundtrip(state.rotation)
    return {
        "reviewed_head": REVIEWED_HEAD,
        "distinguishing_test": (
            "tests/test_pointing_planar_slice.py::"
            "test_00_old_world_lambda_rejects_b_equator_but_oriented_frame_roundtrips"
        ),
        "old_behavior": {
            "chart": "world-meridian-lambda=0",
            "admitted": False,
            "error": old_error,
        },
        "proposed_result": {
            "frame_columns": FAMILY_B_EQUATOR_FRAME.matrix,
            "frame_digest": FAMILY_B_EQUATOR_FRAME.digest,
            "beta": framed.beta,
            "alpha": framed.alpha,
            "rotation_residual": float(np.linalg.norm(framed.tool_rotation - state.rotation)),
        },
        "claim_boundary": "This is a frame-chart discriminator, not a motion return.",
    }


def legacy_geometry(root: Path) -> list[dict[str, object]]:
    evidence = root / "results/pointing_families/leaves"
    ledger = json.loads((evidence / "ledger.json").read_text(encoding="utf-8"))
    rows: list[dict[str, object]] = []
    for job in ledger["jobs"]:
        case_id = str(job["id"])
        path = evidence / f"{case_id}.json"
        if sha256(path) != job["output_sha256"]:
            raise AssertionError(f"legacy leaf output hash changed: {case_id}")
        record = json.loads(path.read_text(encoding="utf-8"))
        saved = SpatialFourBarGeometry.from_json_dict(record["geometry"])
        if saved.geometry_sha256 != record["geometry_sha256"]:
            raise AssertionError(f"legacy serialized geometry changed: {case_id}")
        family = cast(Literal["B", "C", "D"], str(record["family"]))
        parent = FixedPositionParent(
            family,
            tuple(record["lengths"]),
            tuple(record["target"]),
        )
        child = parent.freeze(record["seed_physical_coordinates"], record["lambda"])
        if child.geometry.intrinsic_sha256 != saved.intrinsic_sha256:
            raise AssertionError(f"legacy source geometry changed: {case_id}")
        if child.geometry.geometry_sha256 != record["geometry_sha256"]:
            raise AssertionError(f"legacy full geometry identity changed: {case_id}")
        rows.append(
            {
                "id": case_id,
                "geometry_sha256": record["geometry_sha256"],
                "reconstructed_geometry_sha256": child.geometry.geometry_sha256,
                "output_sha256": job["output_sha256"],
                "status": "UNCHANGED",
            }
        )
    if len(rows) != 6:
        raise AssertionError("expected six legacy B/C/D leaf artifacts")
    return rows


def supplied_controls(root: Path) -> dict[str, object]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(root / "src")
    completed = subprocess.run(
        [sys.executable, "-B", str(root / "docs/pointing_program/verify_controls.py"), "--source"],
        cwd=root,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return json.loads(completed.stdout)  # type: ignore[no-any-return]


def marked_semantic_controls() -> dict[str, int]:
    """Exercise the public record fields, not a parallel short formula."""

    tested = 0
    marked_full = 0
    for lengths in itertools.product(range(1, 13), repeat=4):
        record = marked_grashof_record(*lengths)
        oracle_full = classify_planar(*lengths).terminal_coverage != "incomplete"
        if record.designated_full is not oracle_full:
            raise AssertionError(f"marked full-heading disagreement: {lengths}")
        if not oracle_full and record.inversion in {
            "TERMINAL_CRANK",
            "GROUND_DOUBLE_CRANK",
        }:
            raise AssertionError(f"partial design mislabeled as a crank: {lengths}")
        expected_winding = (
            1
            if record.designated_full
            and record.inner_margin > 0
            and record.outer_margin > 0
            else None
        )
        if record.planar_winding != expected_winding:
            raise AssertionError(f"unsupported analytical winding: {lengths}")
        tested += 1
        marked_full += int(record.designated_full)

    partial = marked_grashof_record(1.0, 0.8, 0.3, 2.0)
    if partial.inversion != "NON_GRASHOF_ROCKER" or partial.planar_winding is not None:
        raise AssertionError("partial-turn discriminator retained global crank semantics")
    local_lifts = 0
    for family in ("A", "B", "C"):
        lifts = planar_lifts(family, (1.0, 0.8, 0.3), (2.0, 0.0, 0.0), 0.0)
        local_lifts += len(lifts)
        if any(lift.planar_winding is not None for lift in lifts):
            raise AssertionError("a local regular lift claimed an unsupported circuit winding")
    return {"tested": tested, "marked_full": marked_full, "partial_local_lifts": local_lifts}


def reference_calculations(
    root: Path, supplied: Mapping[str, object], semantic_controls: Mapping[str, int]
) -> dict[str, object]:
    fixtures = (
        ("terminal-crank", (1.0, 0.8, 0.3, 0.7)),
        ("ground-double-crank", (1.0, 0.8, 0.7, 0.3)),
        ("other-shortest-a", (0.3, 0.8, 1.0, 0.7)),
        ("other-shortest-b", (0.8, 0.3, 1.0, 0.7)),
        ("shortest-tie", (0.5, 1.0, 1.0, 0.5)),
        ("inner-contact", (1.0, 0.8, 0.3, 0.5)),
        ("outer-contact", (1.0, 0.8, 0.3, 1.5)),
        ("unassemblable", (3.0, 0.2, 0.1, 0.1)),
        ("zero-ground", (1.0, 1.0, 0.5, 0.0)),
        ("zero-terminal", (1.0, 1.0, 0.0, 0.5)),
    )
    records = [
        {"id": name, "record": marked_grashof_record(*lengths)}
        for name, lengths in fixtures
    ]
    tilted = tilted_circle_wrist_interval((0.3, 0.0, 0.0), 0.3, (1.0, 0.0, 0.0))
    return {
        "category": "reference_calculations",
        "marked_records": records,
        "frame": {
            "schema": "pointing-section-frame-v1",
            "family_b_columns": FAMILY_B_EQUATOR_FRAME.matrix,
            "digest": FAMILY_B_EQUATOR_FRAME.digest,
            "orthogonality_error": float(
                np.linalg.norm(
                    FAMILY_B_EQUATOR_FRAME.matrix.T @ FAMILY_B_EQUATOR_FRAME.matrix
                    - np.eye(3)
                )
            ),
            "determinant": float(np.linalg.det(FAMILY_B_EQUATOR_FRAME.matrix)),
        },
        "planar_lift_contract": {
            "families": ["A", "B", "C"],
            "elbow_signs": [-1, 1],
            "held_source_coordinates": {
                "A": ["q1=lambda", "q4=0"],
                "B": ["q3=0", "q5=0"],
                "C": ["q1=lambda", "q3=0"],
            },
        },
        "counterexamples": {
            "a_tilted_plane_wrist_squared": jsonable(tilted),
            "a_missing_meridian_wrist_squared": Fraction(0),
            "b_off_plane_shoulder_distance_squared": Fraction(19, 16),
            "b_required_forearm_squared": Fraction(1),
            "c_exclusion_certified_lower_bound": family_c_control_bound(),
        },
        "legacy_geometry": legacy_geometry(root),
        "supplied_exhaustive_integer_controls": {
            "integer_quads": supplied["integer_quads"],
            "marked_full": supplied["marked_full"],
            "domain": "integer lengths 1..12 in all four ordered roles",
        },
        "actual_record_semantic_controls": dict(semantic_controls),
        "claim_boundary": (
            "The marked role theorem and explicit planar embeddings apply only to the "
            "declared axis restrictions. The finite integer enumeration is not a global "
            "certificate over continuous geometry."
        ),
    }


def measured_returns() -> dict[str, object]:
    return {
        "category": "measured_returns",
        "status": "NOT_RUN",
        "returns": [],
        "reason": "No Work05 continuation or yoke/offset reconstruction campaign was run.",
        "claim_boundary": (
            "Planar winding is analytical and is not a measured physical return. "
            "No component, signed lift, unvisited arc, or path-connectivity claim is made."
        ),
    }


def _lift_rows() -> tuple[list[dict[str, object]], float, float]:
    rows: list[dict[str, object]] = []
    maximum_position = 0.0
    maximum_direction = 0.0
    theta_values = (0.0, 0.63, math.pi / 2.0, -math.pi / 2.0, math.pi, -math.pi + 1e-12)
    for family in ("A", "B", "C"):
        lengths = (1.0, 0.8, 0.3)
        lam = 0.41 if family != "B" else 0.0
        radial = np.array((math.cos(lam), math.sin(lam), 0.0))
        target = 0.7 * radial
        independent = independent_source(family, lengths)
        for theta in theta_values:
            query_id = f"{family}-theta-{theta.hex()}"
            for lift in planar_lifts(family, lengths, target, theta, lam=lam):
                state = independent.evaluate(lift.q)
                independent_position = float(np.linalg.norm(state.p - target))
                independent_direction = float(np.linalg.norm(state.d - lift.direction))
                maximum_position = max(
                    maximum_position, lift.position_residual, independent_position
                )
                maximum_direction = max(
                    maximum_direction, lift.direction_residual, independent_direction
                )
                rows.append(
                    {
                        "id": f"{query_id}-elbow-{lift.elbow_sign:+d}",
                        "query_id": query_id,
                        "family": family,
                        "lengths": lengths,
                        "target": target,
                        "theta": theta,
                        "section_lambda": lam,
                        "elbow_sign": lift.elbow_sign,
                        "q": lift.q,
                        "direction": lift.direction,
                        "frame_digest": lift.frame_digest,
                        "virtual_beta": lift.virtual_beta,
                        "virtual_alpha": lift.virtual_alpha,
                        "planar_winding": lift.planar_winding,
                        "numerical_return": lift.numerical_return,
                        "production_position_residual": lift.position_residual,
                        "production_direction_residual": lift.direction_residual,
                        "locally_regular": lift.locally_regular,
                        "independent_position_residual": independent_position,
                        "independent_direction_residual": independent_direction,
                    }
                )
    if len(rows) != 36 or maximum_position > 5e-15 or maximum_direction > 5e-15:
        raise AssertionError("named planar-lift gate did not retain all verified branches")
    return rows, maximum_position, maximum_direction


def _contact_and_scale_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for family in ("A", "B", "C"):
        lam = 0.37 if family != "B" else 0.0
        radial = np.array((math.cos(lam), math.sin(lam), 0.0))
        for name, lengths, target, theta in (
            ("inner", (1.0, 0.8, 0.3), 0.5 * radial, 0.0),
            ("outer", (1.0, 0.8, 0.3), 1.5 * radial, math.pi),
            ("coincident", (1.0, 1.0, 0.5), 0.5 * radial, 0.0),
            ("zero-ground", (1.0, 1.0, 0.5), np.zeros(3), 0.81),
            ("zero-terminal", (1.0, 1.0, 0.0), 0.5 * radial, -1.17),
        ):
            lifts = planar_lifts(family, lengths, target, theta, lam=lam)
            rows.append(
                {
                    "id": f"{family}-{name}",
                    "contacts": [lift.contact for lift in lifts],
                    "elbow_signs": [lift.elbow_sign for lift in lifts],
                    "maximum_position_residual": max(
                        lift.position_residual for lift in lifts
                    ),
                    "maximum_direction_residual": max(
                        lift.direction_residual for lift in lifts
                    ),
                }
            )
        for scale in (1e-6, 1.0, 1e6):
            scaled_lengths = (scale, scale * 0.8, scale * 0.3)
            target = scale * 0.7 * radial
            lifts = planar_lifts(family, scaled_lengths, target, 0.72, lam=lam)
            rows.append(
                {
                    "id": f"{family}-scale-{scale.hex()}",
                    "scale": scale,
                    "normalized_position_residual": max(
                        lift.position_residual / scale for lift in lifts
                    ),
                    "maximum_direction_residual": max(
                        lift.direction_residual for lift in lifts
                    ),
                }
            )
    return rows


def _a_counterexample_witness() -> dict[str, object]:
    lengths = (1.0, 1.0, 0.5)
    direction = np.array((-112.0, 15.0, 0.0)) / 113.0
    target = np.array((1.99 - 56.0 / 113.0, 7.5 / 113.0, 0.0))
    wrist = target - 0.5 * direction
    proximal = math.acos(1.99 / 2.0)
    before_wrist = np.array(
        (
            math.cos(proximal) * direction[0] - math.sin(proximal) * direction[2],
            direction[1],
            math.sin(proximal) * direction[0] + math.cos(proximal) * direction[2],
        )
    )
    q4 = math.atan2(float(before_wrist[1]), float(before_wrist[0]))
    q5 = math.atan2(
        -float(before_wrist[2]), float(math.hypot(before_wrist[0], before_wrist[1]))
    )
    q = np.array((0.0, -proximal, 2.0 * proximal, q4, q5))
    production = fk("A", lengths, q)
    independent = independent_source("A", lengths).evaluate(q)
    return {
        "target": target,
        "direction": direction,
        "wrist": wrist,
        "q": q,
        "production_position_residual": float(np.linalg.norm(production.position - target)),
        "production_direction_residual": float(np.linalg.norm(production.direction - direction)),
        "independent_position_residual": float(np.linalg.norm(independent.p - target)),
        "independent_direction_residual": float(np.linalg.norm(independent.d - direction)),
    }


def numerical_estimates(supplied: Mapping[str, object]) -> dict[str, object]:
    lifts, maximum_position, maximum_direction = _lift_rows()
    rank_rows: list[dict[str, object]] = []
    for lift in planar_lifts(
        "A", (1.0, 1.0, 0.5), (0.25, 0.0, 0.0), math.pi / 3.0
    ):
        singular_values = np.linalg.svd(
            section_task_jacobian("A", (1.0, 1.0, 0.5), lift.q, (0.0, 1.0, 0.0)),
            compute_uv=False,
        )
        rank_rows.append(
            {
                "elbow_sign": lift.elbow_sign,
                "rank": int(np.sum(singular_values > 2e-12)),
                "singular_values": singular_values,
            }
        )
    c_target = np.array((1.99 - 56.0 / 113.0, 7.5 / 113.0, 0.0))
    c_direction = np.array((-112.0, 15.0, 0.0)) / 113.0
    c_result = family_c_direction((1.0, 1.0, 0.5), c_target, c_direction)
    if c_result.feasible is not False:
        raise AssertionError("Family C strict exclusion counterexample changed")
    source_controls = supplied["source"]
    return {
        "category": "new_numerical_estimates",
        "planar_lifts": lifts,
        "contacts_scales_and_limits": _contact_and_scale_rows(),
        "maximum_lift_position_residual": maximum_position,
        "maximum_lift_direction_residual": maximum_direction,
        "a_rank_loss": rank_rows,
        "c_counterexample": {
            "decision": "NO",
            "certified_strict_lower_bound": family_c_control_bound(),
            "a_witness": _a_counterexample_witness(),
        },
        "supplied_control_numerics": {
            "seven_R": supplied["seven_R"],
            "source": source_controls,
        },
        "claim_boundary": (
            "These are source-FK and independent fixed-pin residuals, rank estimates, "
            "and sampled control diagnostics. They are not measured physical returns or "
            "global spatial certificates."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    output = arguments.output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory is not empty: {output}")
    data = output / "data"
    data.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[1]

    supplied = supplied_controls(root)
    semantic_controls = marked_semantic_controls()
    categories = {
        "baseline_discriminator": "data/baseline-discriminator.json",
        "reference_calculations": "data/reference-calculations.json",
        "measured_returns": "data/measured-returns.json",
        "new_numerical_estimates": "data/new-numerical-estimates.json",
    }
    write_json(output / categories["baseline_discriminator"], baseline_discriminator())
    write_json(
        output / categories["reference_calculations"],
        reference_calculations(root, supplied, semantic_controls),
    )
    write_json(output / categories["measured_returns"], measured_returns())
    write_json(
        output / categories["new_numerical_estimates"], numerical_estimates(supplied)
    )

    commands = (
        "PYTHONPATH=src python -B docs/pointing_program/verify_controls.py --source\n"
        "PYTHONPATH=src python -B scripts/run_pointing_work05.py <fresh-output>\n"
        "PYTHONPATH=src python -B -m pytest -p no:cacheprovider -o addopts= -q "
        "tests/test_pointing_planar_slice.py tests/test_pointing_families_leaves.py "
        "tests/test_pointing_families_source.py tests/test_pointing_work05_exporter.py\n"
        "python -B -m ruff check --no-cache src/grashof_workspace/pointing_families/"
        "section_frame.py src/grashof_workspace/pointing_families/planar_slice.py "
        "src/grashof_workspace/pointing_families/leaves.py scripts/run_pointing_work05.py\n"
        "MYPY_CACHE_DIR=<outside-repository> python -B -m mypy --strict "
        "src/grashof_workspace/pointing_families/section_frame.py "
        "src/grashof_workspace/pointing_families/planar_slice.py "
        "src/grashof_workspace/pointing_families/leaves.py scripts/run_pointing_work05.py\n"
    )
    (output / "reproducible-commands.log").write_text(commands, encoding="utf-8")
    gates = (
        "gate\tstatus\tdetail\n"
        "work05_1_marked_role_records\tPASS\t"
        f"{semantic_controls['tested']} actual records; "
        f"{semantic_controls['marked_full']} full; zero contradictory crank/winding labels\n"
        "work05_2_oriented_frames_and_lifts\tPASS\tA/B/C both-sign lifts and frame-bound identity\n"
        "legacy_geometry_artifacts\tPASS\tsix saved B/C/D geometry and output hashes unchanged\n"
        "work05_3_parameter_plot_ui\tSKIP\tPointing Lab presentation unchanged\n"
        "work05_4_yoke_offset_experiment\tSKIP\tphysical continuation and reconstruction NOT_RUN\n"
        "work05_5_source_counterexamples\tPASS\tA tilted plane, B off-plane, A rank loss, C exclusion\n"
        "universal_length_only_criterion\tSKIP\texplicitly remains open\n"
    )
    (output / "gates.tsv").write_text(gates, encoding="utf-8")

    source_paths = (
        "src/grashof_workspace/pointing_families/source.py",
        "src/grashof_workspace/pointing_families/c.py",
        "src/grashof_workspace/pointing_families/section_frame.py",
        "src/grashof_workspace/pointing_families/planar_slice.py",
        "src/grashof_workspace/pointing_families/leaves.py",
        "src/grashof_workspace/spatial_experiments/axis_geometry.py",
        "src/grashof_workspace/spatial_experiments/serial_chain.py",
        "src/grashof_workspace/spatial_fourbar_solver/models.py",
        "docs/pointing_program/verify_controls.py",
        "scripts/run_pointing_work05.py",
    )
    manifest = {
        "schema": SCHEMA,
        "reviewed_head": REVIEWED_HEAD,
        "producer_head": git(root, "rev-parse", "HEAD"),
        "branch": git(root, "branch", "--show-current"),
        "categories": categories,
        "implemented_steps": ["05.1", "05.2", "05.5-source-exit-controls"],
        "skipped_steps": {
            "05.3": "parameter-plot UI not implemented",
            "05.4": "yoke/offset reconstruction and continuation not run",
        },
        "smallest_unresolved": {
            "case": "one reconstructed non-gauge yoke-clock or axis-offset variant",
            "evidence_needed": (
                "independently verified changed geometry plus continuation return, signed "
                "lift, rank-loss, unvisited-component, and unresolved-arc accounting"
            ),
        },
        "source_sha256": {path: sha256(root / path) for path in source_paths},
        "history_actions": {"commit": False, "merge": False, "push": False},
        "global_certificate_claimed": False,
        "universal_length_only_rule_claimed": False,
    }
    write_json(output / "manifest.json", manifest)

    checksum_paths = sorted(
        path for path in output.rglob("*") if path.is_file() and path.name != "SHA256SUMS"
    )
    checksums = "".join(
        f"{sha256(path)}  {path.relative_to(output).as_posix()}\n" for path in checksum_paths
    )
    (output / "SHA256SUMS").write_text(checksums, encoding="utf-8")
    print(f"{SCHEMA} {len(checksum_paths)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
