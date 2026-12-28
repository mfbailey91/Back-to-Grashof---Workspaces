"""Export deterministic source-only evidence for Work 04.1 and 04.2."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any, TypeAlias

import numpy as np
from scipy.spatial.transform import Rotation

from grashof_workspace.pointing_families.limited_b import (
    DirectionDecision as BDirectionDecision,
)
from grashof_workspace.pointing_families.limited_b import (
    base_arc_ranges,
    classify_pitch_sphere,
)
from grashof_workspace.pointing_families.limited_b import direction as direction_b
from grashof_workspace.pointing_families.limited_b import (
    unrestricted_profile as unrestricted_b,
)
from grashof_workspace.pointing_families.limited_c import LimitedCDirection
from grashof_workspace.pointing_families.limited_c import direction as direction_c
from grashof_workspace.pointing_families.limits import (
    AngleDomain,
    LiftedInterval,
    LiftedIntervalSet,
    LimitProfile,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)
from grashof_workspace.pointing_families.source import fk

REVIEWED_HEAD = "c48dfd9ef38c2e7bb345f313b107a472b17e2d2a"
Angles5: TypeAlias = tuple[float, float, float, float, float]
Vector3: TypeAlias = tuple[float, float, float]
Lengths: TypeAlias = tuple[float, float, float]


def jsonable(value: object) -> Any:
    if dataclasses.is_dataclass(value):
        if isinstance(value, type):
            raise TypeError("dataclass types are not evidence values")
        return jsonable(dataclasses.asdict(value))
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


def revision_has_path(root: Path, path: str) -> bool:
    return (
        subprocess.run(
            ["git", "-C", str(root), "cat-file", "-e", f"{REVIEWED_HEAD}:{path}"],
            check=False,
            capture_output=True,
        ).returncode
        == 0
    )


def interval(lower: float, upper: float) -> LiftedIntervalSet:
    return LiftedIntervalSet.one(lower, upper)


def b_profile(
    name: str,
    domains: tuple[AngleDomain, AngleDomain, AngleDomain, AngleDomain, AngleDomain],
    *,
    signs: tuple[int, int, int, int, int] = (1, 1, 1, 1, 1),
    zeros: Angles5 = (0.0, 0.0, 0.0, 0.0, 0.0),
) -> LimitProfile:
    return LimitProfile(
        name,
        "B",
        tuple(
            PhysicalJointLimit(
                f"q{index}",
                index,
                domain,
                calibration_sign=sign,
                calibration_zero=zero,
            )
            for index, (domain, sign, zero) in enumerate(
                zip(domains, signs, zeros, strict=True), start=1
            )
        ),
    )


def c_profile(name: str, terminal: PhysicalJointLimit) -> LimitProfile:
    return LimitProfile(
        name,
        "C",
        tuple(
            terminal
            if index == 5
            else PhysicalJointLimit(f"q{index}", index, Unrestricted())
            for index in range(1, 6)
        ),
    )


def terminal(
    domain: AngleDomain, *, sign: int = 1, zero: float = 0.0
) -> PhysicalJointLimit:
    return PhysicalJointLimit(
        "q5", 5, domain, calibration_sign=sign, calibration_zero=zero
    )


def independent_pose(
    family: str, lengths: Lengths, angles: Angles5
) -> tuple[np.ndarray, np.ndarray]:
    """Literal fixed-pin POE independent of the architecture registry."""

    if family == "B":
        axes, slots = "zzyzy", (0, 1, 1, 2, 2)
    elif family == "C":
        axes, slots = "zyzyy", (0, 0, 1, 1, 2)
    else:
        raise ValueError("independent verifier supports only B and C")
    offsets = np.cumsum([0.0, *lengths])
    transform = np.eye(4)
    for name, slot, angle in zip(axes, slots, angles, strict=True):
        axis = np.array((0.0, 1.0, 0.0) if name == "y" else (0.0, 0.0, 1.0))
        point = np.array((offsets[slot], 0.0, 0.0))
        rotation = Rotation.from_rotvec(angle * axis).as_matrix()
        screw = np.eye(4)
        screw[:3, :3] = rotation
        screw[:3, 3] = point - rotation @ point
        transform = transform @ screw
    home = np.array((sum(lengths), 0.0, 0.0, 1.0))
    return (transform @ home)[:3], transform[:3, 0]


def residuals(
    family: str,
    lengths: Lengths,
    angles: Angles5,
    target: Vector3 | np.ndarray,
    requested: Vector3 | np.ndarray,
) -> dict[str, float]:
    point = np.asarray(target, dtype=np.float64)
    heading = np.asarray(requested, dtype=np.float64)
    production = fk(family, lengths, angles)
    independent_position, independent_direction = independent_pose(family, lengths, angles)
    values = {
        "production_position": float(np.linalg.norm(production.position - point)),
        "production_direction": float(np.linalg.norm(production.direction - heading)),
        "independent_position": float(np.linalg.norm(independent_position - point)),
        "independent_direction": float(np.linalg.norm(independent_direction - heading)),
        "production_independent_position": float(
            np.linalg.norm(production.position - independent_position)
        ),
        "production_independent_direction": float(
            np.linalg.norm(production.direction - independent_direction)
        ),
    }
    if max(values.values()) > 2e-9 * max(*lengths, 1.0):
        raise AssertionError(f"{family} witness failed independent FK verification")
    return values


def checked_b(
    case_id: str,
    result: BDirectionDecision,
    lengths: Lengths,
    target: Vector3 | np.ndarray,
    requested: Vector3 | np.ndarray,
    profile: LimitProfile,
    *,
    expected_branch_ids: frozenset[str] | None = None,
) -> dict[str, object]:
    witnesses = []
    accepted_branch_ids: list[str] = []
    branch_ids = [branch.branch_id for branch in result.branches]
    if len(branch_ids) != len(set(branch_ids)):
        raise AssertionError("B branch identities must be unique")
    for branch in result.branches:
        if not branch.accepted:
            continue
        if branch.source_angles is None:
            raise AssertionError("accepted B branch must retain source angles")
        if not profile.admits_literal(branch.source_angles):
            raise AssertionError("accepted B branch violates a literal physical stop")
        accepted_branch_ids.append(branch.branch_id)
        witnesses.append(
            {
                "branch_id": branch.branch_id,
                "residuals": residuals(
                    "B", lengths, branch.source_angles, target, requested
                ),
            }
        )
    if result.decision == "YES" and not witnesses:
        raise AssertionError("B YES requires an independently verified witness")
    if expected_branch_ids is not None:
        observed = frozenset(branch_ids)
        accepted = frozenset(accepted_branch_ids)
        if observed != expected_branch_ids or accepted != expected_branch_ids:
            raise AssertionError(
                "B named branch-completeness control lost an expected admitted branch"
            )
    return {
        "id": case_id,
        "family": "B",
        "status": result.decision,
        "profile_id": profile.name,
        "profile_digest": profile.digest,
        "lengths": list(lengths),
        "target": jsonable(target),
        "requested_direction": jsonable(requested),
        "result": jsonable(result),
        "independent_fk": witnesses,
    }


def checked_c(
    case_id: str,
    result: LimitedCDirection,
    lengths: Lengths,
    target: Vector3,
    requested: Vector3,
    profile: LimitProfile,
) -> dict[str, object]:
    witnesses = [
        {
            "parameter": candidate.parameter,
            "residuals": residuals(
                "C", lengths, candidate.source_q, target, requested
            ),
        }
        for candidate in result.candidates
    ]
    if result.decision == "YES" and not witnesses:
        raise AssertionError("C YES requires an independently verified witness")
    return {
        "id": case_id,
        "family": "C",
        "status": result.decision,
        "profile_id": profile.name,
        "profile_digest": profile.digest,
        "lengths": list(lengths),
        "target": list(target),
        "requested_direction": list(requested),
        "result": jsonable(result),
        "independent_fk": witnesses,
    }


def build_evidence(root: Path) -> tuple[dict[str, object], ...]:
    degrees = math.radians
    lengths_b = (0.5, 1.0, 0.2)
    target_b = (0.8, 0.0, 0.0)
    ten_joint = PhysicalJointLimit("q3", 3, interval(degrees(-10), degrees(10)))
    equality_angle = math.asin(0.2)
    equality_joint = PhysicalJointLimit(
        "q3", 3, interval(-equality_angle, equality_angle)
    )
    twelve_joint = PhysicalJointLimit("q3", 3, interval(degrees(-12), degrees(12)))
    disconnected_joint = PhysicalJointLimit(
        "q3",
        3,
        LiftedIntervalSet(
            (
                LiftedInterval(degrees(-35), degrees(-25)),
                LiftedInterval(degrees(25), degrees(35)),
            )
        ),
    )
    pitch_cases = {
        "b-pitch-10-deg": classify_pitch_sphere(lengths_b, target_b, ten_joint),
        "b-pitch-equality": classify_pitch_sphere(
            lengths_b, target_b, equality_joint
        ),
        "b-pitch-12-deg": classify_pitch_sphere(lengths_b, target_b, twelve_joint),
        "b-pitch-disconnected-gap": classify_pitch_sphere(
            (0.5, 2.0, 0.1), (1.5, 0.0, 0.0), disconnected_joint
        ),
    }
    expected_pitch = ("PARTIAL", "FULL", "FULL", "NONE")
    if tuple(value.kind for value in pitch_cases.values()) != expected_pitch:
        raise AssertionError("B pitch reference controls changed")
    seam_range = base_arc_ranges(
        lengths_b,
        (0.8, 0.0, 0.0),
        interval(degrees(350), degrees(370)),
    )
    if len(seam_range) != 1 or seam_range[0].minimizing_angles != (math.tau,):
        raise AssertionError("B lifted base seam control changed")
    reference: dict[str, object] = {
        "category": "reference_calculations",
        "cases": [
            {"id": name, "result": jsonable(result)}
            for name, result in pitch_cases.items()
        ]
        + [{"id": "b-base-lifted-seam", "result": jsonable(seam_range)}],
        "claim_boundary": (
            "These are exact one-stop height images and connected base-arc extrema. "
            "They do not certify arbitrary simultaneous B/C stops."
        ),
    }

    profiles: list[LimitProfile] = []
    estimates: list[dict[str, object]] = []

    regular_lengths = (0.7, 1.1, 0.25)
    regular_source: Angles5 = (-0.7, 0.4, 0.9, -1.0, 0.6)
    regular_pose = fk("B", regular_lengths, regular_source)
    free_b = unrestricted_b(name="b-free")
    profiles.append(free_b)
    estimates.append(
        checked_b(
            "b-free-eight-branch",
            direction_b(
                regular_lengths,
                regular_pose.position,
                regular_pose.direction,
                free_b,
            ),
            regular_lengths,
            regular_pose.position,
            regular_pose.direction,
            free_b,
            expected_branch_ids=frozenset(
                f"base{base:+d}-shoulder{shoulder:+d}-wrist{wrist:+d}"
                for base in (1, -1)
                for shoulder in (1, -1)
                for wrist in (1, -1)
            ),
        )
    )

    rejected_source: Angles5 = (math.pi / 2, 0.2, 0.35, -0.4, 0.5)
    rejected_lengths = (1.0, 0.8, 0.3)
    rejected_pose = fk("B", rejected_lengths, rejected_source)
    wrong_base = b_profile(
        "b-wrong-base-arc",
        (
            LockedAngle(0.0),
            Unrestricted(),
            Unrestricted(),
            Unrestricted(),
            Unrestricted(),
        ),
    )
    profiles.append(wrong_base)
    estimates.append(
        checked_b(
            "b-restricted-base-counterexample",
            direction_b(
                rejected_lengths,
                rejected_pose.position,
                rejected_pose.direction,
                wrong_base,
            ),
            rejected_lengths,
            rejected_pose.position,
            rejected_pose.direction,
            wrong_base,
        )
    )

    calibrated_lengths = (1.2, 0.75, 0.35)
    calibrated_source: Angles5 = (degrees(2), -0.7, 0.6, 0.4, -0.9)
    signs = (-1, 1, -1, 1, -1)
    zeros: Angles5 = (degrees(360), -0.1, 0.5, -0.3, 0.7)
    physical: Angles5 = tuple(
        zero + sign * angle
        for zero, sign, angle in zip(zeros, signs, calibrated_source, strict=True)
    )  # type: ignore[assignment]
    calibrated_domains: tuple[
        AngleDomain, AngleDomain, AngleDomain, AngleDomain, AngleDomain
    ] = (
        interval(physical[0] - 0.03, physical[0] + 0.03),
        interval(physical[1] - 0.03, physical[1] + 0.03),
        interval(physical[2] - 0.03, physical[2] + 0.03),
        interval(physical[3] - 0.03, physical[3] + 0.03),
        interval(physical[4] - 0.03, physical[4] + 0.03),
    )
    calibrated_profile = b_profile(
        "b-calibrated-lifted-seam",
        calibrated_domains,
        signs=signs,
        zeros=zeros,
    )
    profiles.append(calibrated_profile)
    calibrated_pose = fk("B", calibrated_lengths, calibrated_source)
    for scale in (0.01, 100.0):
        scaled_b_lengths: Lengths = (
            scale * calibrated_lengths[0],
            scale * calibrated_lengths[1],
            scale * calibrated_lengths[2],
        )
        scaled_b_target = scale * calibrated_pose.position
        estimates.append(
            checked_b(
                f"b-calibrated-scale-{scale:g}",
                direction_b(
                    scaled_b_lengths,
                    scaled_b_target,
                    calibrated_pose.direction,
                    calibrated_profile,
                ),
                scaled_b_lengths,
                scaled_b_target,
                calibrated_pose.direction,
                calibrated_profile,
            )
        )

    c_lengths: Lengths = (1.0, 1.0, 0.5)
    c_target: Vector3 = (0.0, 0.0, -1.5)
    c_down: Vector3 = (0.0, 0.0, -1.0)
    c_up: Vector3 = (0.0, 0.0, 1.0)
    negative_terminal = terminal(interval(degrees(-65), degrees(-55)))
    positive_terminal = terminal(interval(degrees(55), degrees(65)))
    negative_profile = c_profile("c-negative-hinge", negative_terminal)
    positive_profile = c_profile("c-positive-hinge", positive_terminal)
    profiles.extend((negative_profile, positive_profile))
    estimates.append(
        checked_c(
            "c-positive-dimensional-negative-sign",
            direction_c(c_lengths, c_target, c_down, negative_terminal),
            c_lengths,
            c_target,
            c_down,
            negative_profile,
        )
    )
    estimates.append(
        checked_c(
            "c-positive-dimensional-positive-sign",
            direction_c(c_lengths, c_target, c_down, positive_terminal),
            c_lengths,
            c_target,
            c_down,
            positive_profile,
        )
    )
    estimates.append(
        checked_c(
            "c-axis-outer-contact-exclusion",
            direction_c(c_lengths, c_target, c_up, negative_terminal),
            c_lengths,
            c_target,
            c_up,
            negative_profile,
        )
    )

    coupled_lengths = (3.0, 4.0, 1.0)
    coupled_target = (5.0, 1.0, 0.0)
    coupled_direction = (0.0, 1.0, 0.0)
    coupled_no_terminal = terminal(LockedAngle(math.pi / 3))
    coupled_yes_terminal = terminal(LockedAngle(math.pi / 2))
    coupled_no_profile = c_profile("c-coupled-no", coupled_no_terminal)
    coupled_yes_profile = c_profile("c-coupled-yes", coupled_yes_terminal)
    profiles.extend((coupled_no_profile, coupled_yes_profile))
    estimates.append(
        checked_c(
            "c-same-root-coupling-counterexample",
            direction_c(
                coupled_lengths,
                coupled_target,
                coupled_direction,
                coupled_no_terminal,
            ),
            coupled_lengths,
            coupled_target,
            coupled_direction,
            coupled_no_profile,
        )
    )
    estimates.append(
        checked_c(
            "c-same-root-coupling-admitted",
            direction_c(
                coupled_lengths,
                coupled_target,
                coupled_direction,
                coupled_yes_terminal,
            ),
            coupled_lengths,
            coupled_target,
            coupled_direction,
            coupled_yes_profile,
        )
    )

    seam_terminal = terminal(interval(degrees(295), degrees(305)))
    seam_profile = c_profile("c-lifted-seam", seam_terminal)
    profiles.append(seam_profile)
    estimates.append(
        checked_c(
            "c-lifted-seam-contact",
            direction_c(c_lengths, c_target, c_down, seam_terminal),
            c_lengths,
            c_target,
            c_down,
            seam_profile,
        )
    )

    calibrated_terminal = terminal(
        interval(degrees(55), degrees(65)), sign=-1, zero=0.0
    )
    calibrated_c_profile = c_profile("c-calibrated-sign", calibrated_terminal)
    profiles.append(calibrated_c_profile)
    estimates.append(
        checked_c(
            "c-calibrated-sign",
            direction_c(c_lengths, c_target, c_down, calibrated_terminal),
            c_lengths,
            c_target,
            c_down,
            calibrated_c_profile,
        )
    )

    near_terminal = terminal(LockedAngle(0.0))
    near_profile = c_profile("c-near-zero-unknown", near_terminal)
    profiles.append(near_profile)
    estimates.append(
        checked_c(
            "c-near-zero-unknown",
            direction_c(
                c_lengths,
                (1e-16, 0.0, -1.5),
                c_down,
                near_terminal,
            ),
            c_lengths,
            (1e-16, 0.0, -1.5),
            c_down,
            near_profile,
        )
    )

    free_terminal = terminal(Unrestricted())
    free_c_profile = c_profile("c-free-zero-tool", free_terminal)
    profiles.append(free_c_profile)
    estimates.append(
        checked_c(
            "c-free-zero-tool-limit",
            direction_c(
                (1.0, 1.0, 0.0),
                (1.0, 0.0, 0.0),
                (0.0, 1.0, 0.0),
                free_terminal,
            ),
            (1.0, 1.0, 0.0),
            (1.0, 0.0, 0.0),
            (0.0, 1.0, 0.0),
            free_c_profile,
        )
    )

    scale_terminal = terminal(LockedAngle(-math.pi / 3))
    scale_profile = c_profile("c-scale-contact", scale_terminal)
    profiles.append(scale_profile)
    for scale in (1e-4, 1e4):
        scaled_c_lengths: Lengths = (
            scale * c_lengths[0],
            scale * c_lengths[1],
            scale * c_lengths[2],
        )
        scaled_c_target: Vector3 = (0.0, 0.0, -1.5 * scale)
        estimates.append(
            checked_c(
                f"c-scale-{scale:g}",
                direction_c(
                    scaled_c_lengths,
                    scaled_c_target,
                    c_down,
                    scale_terminal,
                ),
                scaled_c_lengths,
                scaled_c_target,
                c_down,
                scale_profile,
            )
        )

    status_by_id = {case["id"]: case["status"] for case in estimates}
    required = {
        "b-free-eight-branch": "YES",
        "b-restricted-base-counterexample": "NO",
        "c-positive-dimensional-negative-sign": "YES",
        "c-positive-dimensional-positive-sign": "YES",
        "c-axis-outer-contact-exclusion": "NO",
        "c-same-root-coupling-counterexample": "NO",
        "c-same-root-coupling-admitted": "YES",
        "c-near-zero-unknown": "UNKNOWN",
        "c-free-zero-tool-limit": "YES",
    }
    if any(status_by_id.get(case_id) != status for case_id, status in required.items()):
        raise AssertionError("Work 04 numerical control status changed")

    numerical: dict[str, object] = {
        "category": "new_numerical_estimates",
        "cases": estimates,
        "claim_boundary": (
            "Regular B branches and constructive C candidates are pointwise. General "
            "C numerical roots remain witness-only; absence of a witness is UNKNOWN."
        ),
    }
    measured: dict[str, object] = {
        "category": "measured_returns",
        "status": "NOT_RUN",
        "returns": [],
        "reason": "No physical continuation or D/F/G comparison campaign was run.",
        "claim_boundary": "No trace, component, contact-event, or path claim is made.",
    }
    baseline: dict[str, object] = {
        "reviewed_head": REVIEWED_HEAD,
        "limited_b_api_present": revision_has_path(
            root, "src/grashof_workspace/pointing_families/limited_b.py"
        ),
        "limited_c_api_present": revision_has_path(
            root, "src/grashof_workspace/pointing_families/limited_c.py"
        ),
        "distinguishing_tests": [
            "tests/test_pointing_limits_b.py::test_pitch_slab_recovers_ten_equality_and_twelve_degree_controls",
            "tests/test_pointing_limits_c.py::test_same_root_filter_exposes_the_g_h_coupling_counterexample",
        ],
        "old_behavior": "reviewed tree had ideal B/C predicates but no physical-limit APIs",
        "claim_boundary": "API absence is a baseline discriminator, not a physical exclusion.",
    }
    if baseline["limited_b_api_present"] or baseline["limited_c_api_present"]:
        raise AssertionError("reviewed baseline unexpectedly contains Work 04 APIs")

    unique_profiles = {profile.digest: profile for profile in profiles}
    profile_manifest: dict[str, object] = {
        "schema": "pointing_program_04_profile_manifest_v1",
        "profiles": [
            {
                "id": profile.name,
                "digest": profile.digest,
                "payload": profile.to_json_dict(),
            }
            for profile in unique_profiles.values()
        ],
        "units": {"length": "common", "angle": "rad"},
        "solver_versions": {"B": "limited_b_v1", "C": "limited_c_v1"},
        "collision_model": "omitted",
    }
    return baseline, reference, measured, numerical, profile_manifest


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

    baseline, reference, measured, numerical, profiles = build_evidence(root)
    categories = {
        "baseline_old_behavior": "data/baseline-old-behavior.json",
        "reference_calculations": "data/reference-calculations.json",
        "measured_returns": "data/measured-returns.json",
        "new_numerical_estimates": "data/new-numerical-estimates.json",
        "profiles": "data/profiles.json",
    }
    for name, value in (
        ("baseline_old_behavior", baseline),
        ("reference_calculations", reference),
        ("measured_returns", measured),
        ("new_numerical_estimates", numerical),
        ("profiles", profiles),
    ):
        write_json(output / categories[name], value)

    commands = (
        "PYTHONPATH=src python -B scripts/run_pointing_work04.py <fresh-output>\n"
        "PYTHONPATH=src python -B -m pytest -p no:cacheprovider -o addopts= -q "
        "tests/test_pointing_limits.py tests/test_pointing_families_b_atlas.py "
        "tests/test_pointing_families_c_sections.py tests/test_pointing_limits_b.py "
        "tests/test_pointing_limits_c.py tests/test_pointing_families_source.py "
        "tests/test_pointing_work04_exporter.py\n"
        "python -B -m ruff check --no-cache src/grashof_workspace/pointing_families/limited_b.py "
        "src/grashof_workspace/pointing_families/limited_c.py scripts/run_pointing_work04.py\n"
        "MYPY_CACHE_DIR=<outside-repository> python -B -m mypy --strict "
        "src/grashof_workspace/pointing_families/limits.py "
        "src/grashof_workspace/pointing_families/b_atlas.py "
        "src/grashof_workspace/pointing_families/limited_b.py "
        "src/grashof_workspace/pointing_families/limited_c.py scripts/run_pointing_work04.py\n"
    )
    (output / "reproducible-commands.log").write_text(commands, encoding="utf-8")
    gates = (
        "gate\tstatus\tdetail\n"
        "work04_1_limited_b\tPASS\tpitch slab, base arc, and regular eight-branch inverse\n"
        "work04_2_limited_c\tPASS\tsame-root hinge filter and named singular strata\n"
        "independent_fk\tPASS\tevery exported YES checked by production and fixed-pin POE\n"
        "work04_3_pointing_lab\tSKIP\tno profile-aware cache/UI integration in source release\n"
        "work04_4_dfg_comparisons\tSKIP\tdistinct comparison campaign not run\n"
        "physical_motion\tSKIP\tmeasured returns NOT_RUN\n"
    )
    (output / "gates.tsv").write_text(gates, encoding="utf-8")

    source_paths = (
        "src/grashof_workspace/pointing_families/limits.py",
        "src/grashof_workspace/pointing_families/source.py",
        "src/grashof_workspace/pointing_families/b_atlas.py",
        "src/grashof_workspace/pointing_families/limited_b.py",
        "src/grashof_workspace/pointing_families/limited_c.py",
        "scripts/run_pointing_work04.py",
    )
    manifest = {
        "schema": "pointing_program_04_source_release_manifest_v1",
        "reviewed_head": REVIEWED_HEAD,
        "producer_head": git(root, "rev-parse", "HEAD"),
        "branch": git(root, "branch", "--show-current"),
        "categories": categories,
        "implemented_steps": ["04.1", "04.2"],
        "skipped_steps": {
            "04.3": "Pointing Lab unchanged; no profile-aware cache contract yet",
            "04.4": "D/F/G comparison study not run",
        },
        "smallest_unresolved": {
            "B": "axial wrist whose representative free q1 fails downstream stops",
            "B_evidence_needed": "complete coupled interval solve over the free-q1 set",
            "C": "regular non-special compatibility roots with no admitted witness",
            "C_evidence_needed": "validated enclosures for every g root and outward h bounds at those roots",
        },
        "source_sha256": {path: sha256(root / path) for path in source_paths},
        "history_actions": {"commit": False, "merge": False, "push": False},
        "global_certificate_claimed": False,
    }
    write_json(output / "manifest.json", manifest)

    checksum_paths = sorted(
        path for path in output.rglob("*") if path.is_file() and path.name != "SHA256SUMS"
    )
    checksums = "".join(
        f"{sha256(path)}  {path.relative_to(output).as_posix()}\n" for path in checksum_paths
    )
    (output / "SHA256SUMS").write_text(checksums, encoding="utf-8")
    print(f"pointing_program_04_source_release_v1 {len(checksum_paths)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
