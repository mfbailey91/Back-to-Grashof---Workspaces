"""Export deterministic Work 02.1--02.3 source evidence to a fresh directory."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from grashof_workspace.pointing_families.limited_a import SphereResult, classify
from grashof_workspace.pointing_families.limited_a_inverse import DirectionDecision, direction
from grashof_workspace.pointing_families.limits import (
    LiftedIntervalSet,
    LimitProfile,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)
from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_program import PointingLimitRecord

REVIEWED_HEAD = "c48dfd9ef38c2e7bb345f313b107a472b17e2d2a"
BASELINE_SNAPSHOT_FILES = (
    "HEAD",
    "branch",
    "status.txt",
    "tracked-through-work01a.diff",
    "tracked-through-work01a.stat",
    "untracked-files.txt",
    "work01a-release-hash.log",
)


def interval(lower: float, upper: float) -> LiftedIntervalSet:
    return LiftedIntervalSet.one(lower, upper)


def profile(name: str, domains: tuple[object, object, object, object, object]) -> LimitProfile:
    return LimitProfile(
        name,
        "A",
        tuple(
            PhysicalJointLimit(f"q{index}", index, domain)  # type: ignore[arg-type]
            for index, domain in enumerate(domains, start=1)
        ),
    )


def jsonable(value: object) -> Any:
    if dataclasses.is_dataclass(value):
        # ``is_dataclass`` also accepts dataclass *types*; exporter inputs are
        # instances, and the explicit guard keeps that contract visible.
        if isinstance(value, type):
            raise TypeError("dataclass types are not JSON evidence values")
        return jsonable(dataclasses.asdict(value))
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [jsonable(item) for item in value]
    return value


def support_for_sphere(result: SphereResult) -> dict[str, object]:
    if result.kind == "FULL":
        return {
            "kind": "containment",
            "inequality": "the closed wrist-radius interval and every projected bearing are contained",
        }
    if result.kind == "NONE":
        return {"kind": "global_exclusion", "inequality": result.method}
    if result.kind == "PARTIAL":
        if result.feasible_direction is None or result.excluded_direction is None:
            raise AssertionError("PARTIAL requires both named directions")
        return {
            "kind": "inclusion_and_exclusion",
            "inclusion_direction": list(result.feasible_direction),
            "exclusion_direction": list(result.excluded_direction),
        }
    return {
        "kind": "unresolved",
        "required_evidence": "both pointwise witnesses or a global exclusion/containment",
    }


def reference_case(case_id: str, query_id: str, result: SphereResult) -> dict[str, object]:
    return {
        "id": case_id,
        "query_id": query_id,
        "status": result.kind,
        "method": result.method,
        "support": support_for_sphere(result),
        "payload": jsonable(result),
    }


def numerical_case(case_id: str, query_id: str, result: DirectionDecision) -> dict[str, object]:
    if result.decision == "YES":
        if result.witness is None or result.witness.source_angles is None:
            raise AssertionError("YES requires a source witness")
        support: dict[str, object] = {
            "kind": "constructive_witness",
            "source_angles": list(result.witness.source_angles),
        }
    elif result.decision == "NO":
        support = {"kind": "global_exclusion", "inequality": result.exclusion or result.method}
    else:
        support = {
            "kind": "unresolved",
            "required_evidence": [item.required_evidence for item in result.degeneracies]
            or ["complete the unhandled singular search"],
        }
    return {
        "id": case_id,
        "query_id": query_id,
        "status": result.decision,
        "method": result.method,
        "support": support,
        "payload": jsonable(result),
    }


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, allow_nan=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def revision_has_path(root: Path, revision: str, path: str) -> bool:
    return (
        subprocess.run(
            ["git", "-C", str(root), "cat-file", "-e", f"{revision}:{path}"],
            check=False,
            capture_output=True,
        ).returncode
        == 0
    )


def baseline_discriminator(root: Path) -> dict[str, object]:
    """Reproduce the single-presenter failure that requires all branches."""

    degrees = math.radians
    selected = profile(
        "alternate-wrist",
        (
            Unrestricted(),
            Unrestricted(),
            Unrestricted(),
            interval(degrees(170), degrees(190)),
            interval(degrees(-130), degrees(-110)),
        ),
    )
    lengths = (1.0, 1.0, 0.25)
    target = (1.25, 0.0, 0.0)
    requested = (1.0, 0.0, 0.0)
    presenter = tuple(degrees(value) for value in (0, -60, 120, 0, -60))
    alternate = tuple(degrees(value) for value in (0, -60, 120, 180, -120))

    def residuals(angles: tuple[float, ...]) -> dict[str, float]:
        pose = fk("A", lengths, angles)
        return {
            "position": math.dist(tuple(float(value) for value in pose.position), target),
            "direction": math.dist(tuple(float(value) for value in pose.direction), requested),
        }

    return {
        "reviewed_head": REVIEWED_HEAD,
        "distinguishing_test": (
            "tests/test_pointing_limits_a.py::"
            "test_alternate_wrist_survives_when_presenter_branch_is_forbidden"
        ),
        "old_behavior": {
            "limited_all_branch_api_present": revision_has_path(
                root,
                REVIEWED_HEAD,
                "src/grashof_workspace/pointing_families/limited_a_inverse.py",
            ),
            "presented_source_angles_rad": list(presenter),
            "presented_source_angles_deg": [0, -60, 120, 0, -60],
            "admitted_by_profile": selected.admits_literal(presenter),
            "fk_residuals": residuals(presenter),
        },
        "proposed_result": {
            "alternate_source_angles_rad": list(alternate),
            "alternate_source_angles_deg": [0, -60, 120, 180, -120],
            "admitted_by_profile": selected.admits_literal(alternate),
            "fk_residuals": residuals(alternate),
        },
        "claim_boundary": (
            "This is one branch-completeness discriminator, not a whole-sphere or "
            "path-connectivity certificate."
        ),
    }


def build_record() -> PointingLimitRecord:
    degrees = math.radians
    free = LimitProfile.unrestricted_family_a()
    worked = profile(
        "worked-two-stop",
        (
            interval(degrees(-15), degrees(15)),
            Unrestricted(),
            interval(degrees(80), degrees(140)),
            Unrestricted(),
            Unrestricted(),
        ),
    )
    narrow = profile(
        "narrow-yaw",
        (
            interval(degrees(-14), degrees(14)),
            Unrestricted(),
            interval(degrees(80), degrees(140)),
            Unrestricted(),
            Unrestricted(),
        ),
    )
    seam = profile(
        "lifted-seam",
        (
            interval(degrees(345), degrees(375)),
            Unrestricted(),
            interval(degrees(80), degrees(140)),
            Unrestricted(),
            Unrestricted(),
        ),
    )
    outer_contact = profile(
        "outer-contact",
        (LockedAngle(0.0), Unrestricted(), LockedAngle(0.0), Unrestricted(), Unrestricted()),
    )
    inner_contact = profile(
        "inner-contact",
        (LockedAngle(0.0), Unrestricted(), LockedAngle(math.pi), Unrestricted(), Unrestricted()),
    )
    alternate = profile(
        "alternate-wrist",
        (
            Unrestricted(),
            Unrestricted(),
            Unrestricted(),
            interval(degrees(170), degrees(190)),
            interval(degrees(-130), degrees(-110)),
        ),
    )

    profile_rows: list[dict[str, object]] = []
    profile_ids: dict[str, str] = {}
    for value in (free, worked, narrow, seam, outer_contact, inner_contact, alternate):
        profile_ids[value.name] = value.digest
        profile_rows.append(
            {"id": value.name, "digest": value.digest, "payload": value.to_json_dict()}
        )

    queries: list[dict[str, object]] = []

    def sphere_query(
        query_id: str,
        selected: LimitProfile,
        lengths: tuple[float, float, float],
        target: tuple[float, float, float],
    ) -> None:
        queries.append(
            {
                "id": query_id,
                "kind": "sphere",
                "profile_id": selected.name,
                "profile_digest": selected.digest,
                "lengths": list(lengths),
                "target": list(target),
            }
        )

    def direction_query(
        query_id: str,
        selected: LimitProfile,
        lengths: tuple[float, float, float],
        target: tuple[float, float, float],
        requested: tuple[float, float, float],
    ) -> None:
        queries.append(
            {
                "id": query_id,
                "kind": "direction",
                "profile_id": selected.name,
                "profile_digest": selected.digest,
                "lengths": list(lengths),
                "target": list(target),
                "direction": list(requested),
            }
        )

    references: list[dict[str, object]] = []
    sphere_controls = (
        ("worked-plus-x", worked, (1.0, 1.0, 0.25), (1.0, 0.0, 0.0)),
        ("worked-minus-x", worked, (1.0, 1.0, 0.25), (-1.0, 0.0, 0.0)),
        ("worked-plus-y", worked, (1.0, 1.0, 0.25), (0.0, 1.0, 0.0)),
        ("narrow-plus-x", narrow, (1.0, 1.0, 0.25), (1.0, 0.0, 0.0)),
        ("seam-plus-x", seam, (1.0, 1.0, 0.25), (1.0, 0.0, 0.0)),
        ("worked-scale-001", worked, (0.01, 0.01, 0.0025), (0.01, 0.0, 0.0)),
        ("worked-scale-100", worked, (100.0, 100.0, 25.0), (100.0, 0.0, 0.0)),
        ("free-opening", free, (1.0, 0.8, 0.3), (0.3, 0.0, 0.0)),
        ("outer-contact", outer_contact, (1.0, 1.0, 0.0), (2.0, 0.0, 0.0)),
        ("inner-contact", inner_contact, (1.0, 1.0, 0.0), (0.0, 0.0, 0.0)),
    )
    expected = {
        "worked-plus-x": "FULL",
        "worked-minus-x": "FULL",
        "worked-plus-y": "NONE",
        "narrow-plus-x": "PARTIAL",
        "seam-plus-x": "FULL",
        "worked-scale-001": "FULL",
        "worked-scale-100": "FULL",
        "free-opening": "PARTIAL",
        "outer-contact": "FULL",
        "inner-contact": "FULL",
    }
    for case_id, selected, lengths, target in sphere_controls:
        query_id = f"query-{case_id}"
        sphere_query(query_id, selected, lengths, target)
        result = classify(lengths, target, selected.joints[0], selected.joints[2])
        if result.kind != expected[case_id]:
            raise AssertionError(f"{case_id}: expected {expected[case_id]}, got {result.kind}")
        references.append(reference_case(case_id, query_id, result))

    numerical: list[dict[str, object]] = []
    alternate_query = "query-alternate-wrist"
    alternate_lengths = (1.0, 1.0, 0.25)
    alternate_target = (1.25, 0.0, 0.0)
    alternate_direction = (1.0, 0.0, 0.0)
    direction_query(
        alternate_query,
        alternate,
        alternate_lengths,
        alternate_target,
        alternate_direction,
    )
    alternate_result = direction(
        alternate_lengths, alternate_target, alternate_direction, alternate
    )
    if alternate_result.decision != "YES" or alternate_result.witness is None:
        raise AssertionError("alternate wrist control must be admitted")
    numerical.append(numerical_case("alternate-wrist", alternate_query, alternate_result))

    generated_sources = (
        (0.2, -0.7, 1.1, 0.4, -0.8),
        (-0.9, 0.35, -1.25, 1.0, 0.55),
    )
    generated_lengths = (1.1, 0.8, 0.3)
    for index, source in enumerate(generated_sources, start=1):
        pose = fk("A", generated_lengths, source)
        generated_profile = profile(
            f"generated-{index}",
            tuple(interval(value - 0.04, value + 0.04) for value in source),  # type: ignore[arg-type]
        )
        profile_rows.append(
            {
                "id": generated_profile.name,
                "digest": generated_profile.digest,
                "payload": generated_profile.to_json_dict(),
            }
        )
        profile_ids[generated_profile.name] = generated_profile.digest
        query_id = f"query-generated-{index}"
        direction_query(
            query_id,
            generated_profile,
            generated_lengths,
            (
                float(pose.position[0]),
                float(pose.position[1]),
                float(pose.position[2]),
            ),
            (
                float(pose.direction[0]),
                float(pose.direction[1]),
                float(pose.direction[2]),
            ),
        )
        inverse_result = direction(
            generated_lengths, pose.position, pose.direction, generated_profile
        )
        if inverse_result.decision != "YES":
            raise AssertionError(f"generated state {index} was falsely excluded")
        numerical.append(numerical_case(f"generated-{index}", query_id, inverse_result))

    singular_source = (0.2, -math.pi / 2, 0.0, 0.4, -0.3)
    singular_lengths = (1.0, 1.0, 0.25)
    singular_pose = fk("A", singular_lengths, singular_source)
    direction_query(
        "query-vertical-wrist",
        free,
        singular_lengths,
        (
            float(singular_pose.position[0]),
            float(singular_pose.position[1]),
            float(singular_pose.position[2]),
        ),
        (
            float(singular_pose.direction[0]),
            float(singular_pose.direction[1]),
            float(singular_pose.direction[2]),
        ),
    )
    vertical = direction(
        singular_lengths, singular_pose.position, singular_pose.direction, free
    )
    if vertical.decision != "UNKNOWN":
        raise AssertionError("vertical wrist must remain explicit UNKNOWN")
    numerical.append(numerical_case("vertical-wrist", "query-vertical-wrist", vertical))

    direction_query(
        "query-zero-wrist",
        free,
        (1.0, 1.0, 0.25),
        (0.25, 0.0, 0.0),
        (1.0, 0.0, 0.0),
    )
    zero_wrist = direction((1.0, 1.0, 0.25), (0.25, 0.0, 0.0), (1, 0, 0), free)
    if zero_wrist.decision != "UNKNOWN":
        raise AssertionError("zero wrist must remain explicit UNKNOWN")
    numerical.append(numerical_case("zero-wrist", "query-zero-wrist", zero_wrist))

    metadata = {
        "reviewed_head": REVIEWED_HEAD,
        "physical_model": {
            "family": "A",
            "architecture": "URU",
            "axes": ["z", "y", "y", "z", "y"],
            "units": {"length": "common", "angle": "rad"},
            "collision_model": "omitted",
        },
        "profiles": profile_rows,
        "queries": queries,
        "scope": "Work 02.1 immutable limit semantics, 02.2 exact two-stop theorem, and 02.3 regular all-branch point inverse.",
        "implemented_steps": ["02.1", "02.2", "02.3"],
        "excluded_steps": ["02.4", "02.5"],
        "history_actions": {"commit": False, "merge": False, "push": False},
    }
    return PointingLimitRecord.create(
        metadata=metadata,
        reference_calculations={
            "category": "reference_calculations",
            "cases": references,
            "claim_boundary": "The whole-sphere decisions are exact only for the stated two-stop Family A theorem.",
        },
        measured_returns={
            "category": "measured_returns",
            "status": "NOT_RUN",
            "returns": [],
            "reason": "Work 02.5 physical-motion continuation is a separate, gated study.",
            "claim_boundary": "No trace, return, connected-component, limit-event, or path-reachability claim is made.",
        },
        new_numerical_estimates={
            "category": "new_numerical_estimates",
            "cases": numerical,
            "claim_boundary": "Regular branch witnesses and FK residuals are pointwise; singular UNKNOWNs and all of Work 02.4 remain unresolved.",
        },
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--baseline-snapshot",
        type=Path,
        help="optional immutable pre-Work02 snapshot directory to copy into the release",
    )
    arguments = parser.parse_args()
    output = arguments.output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory is not empty: {output}")
    data = output / "data"
    logs = output / "logs"
    data.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[1]

    record = build_record()
    record_path = data / "work02-record.json"
    record_path.write_text(record.to_json(), encoding="utf-8")
    validated = PointingLimitRecord.from_json(record_path.read_text(encoding="utf-8"))
    if validated.digest != record.digest:
        raise AssertionError("record digest changed across JSON round-trip")
    write_json(data / "reference-calculations.json", jsonable(record.reference_calculations))
    write_json(data / "measured-returns.json", jsonable(record.measured_returns))
    write_json(data / "new-numerical-estimates.json", jsonable(record.new_numerical_estimates))
    write_json(data / "baseline-discriminator.json", baseline_discriminator(root))

    baseline_manifest: dict[str, str] = {}
    if arguments.baseline_snapshot is not None:
        snapshot = arguments.baseline_snapshot.resolve()
        missing = [name for name in BASELINE_SNAPSHOT_FILES if not (snapshot / name).is_file()]
        if missing:
            parser.error(f"baseline snapshot is missing required files: {missing}")
        baseline_output = output / "baseline"
        baseline_output.mkdir()
        for name in BASELINE_SNAPSHOT_FILES:
            destination = baseline_output / name
            shutil.copyfile(snapshot / name, destination)
            baseline_manifest[f"baseline/{name}"] = sha256(destination)

    baseline_argument = (
        " --baseline-snapshot <captured-pre-Work02-snapshot>"
        if arguments.baseline_snapshot is not None
        else ""
    )
    commands = (
        "PYTHONPATH=src python -B scripts/run_pointing_work02.py <fresh-output>"
        f"{baseline_argument}\n"
        "PYTHONPATH=src python -B -m pytest -p no:cacheprovider -o addopts= -q "
        "tests/test_pointing_limits.py tests/test_pointing_limited_a.py "
        "tests/test_pointing_limits_a.py tests/test_pointing_limit_records.py "
        "tests/test_pointing_work02_exporter.py tests/test_pointing_families_source.py\n"
        "python -B -m ruff check --no-cache src/grashof_workspace/pointing_families/limits.py "
        "src/grashof_workspace/pointing_families/limited_a.py "
        "src/grashof_workspace/pointing_families/limited_a_inverse.py "
        "src/grashof_workspace/pointing_program/limit_records.py scripts/run_pointing_work02.py\n"
        "MYPY_CACHE_DIR=<outside-repository> python -B -m mypy --strict src\n"
    )
    (output / "reproducible-commands.log").write_text(commands, encoding="utf-8")
    gates = (
        "gate\tstatus\tdetail\n"
        "work02_1_profile_semantics\tPASS\tprofile round-trip and named domains exported\n"
        "work02_2_two_stop_controls\tPASS\tten analytical controls reproduced\n"
        "work02_3_regular_inverse\tPASS\talternate wrist and generated states admitted; singular ledger retained\n"
        "record_validation\tPASS\tstrict typed JSON round-trip\n"
        "work02_4_adaptive_bounds\tSKIP\tnot implemented; no sampled global certificate\n"
        "work02_5_physical_motion\tSKIP\tseparate gated study; measured returns NOT_RUN\n"
    )
    (output / "gates.tsv").write_text(gates, encoding="utf-8")

    source_paths = (
        "src/grashof_workspace/pointing_families/limits.py",
        "src/grashof_workspace/pointing_families/limited_a.py",
        "src/grashof_workspace/pointing_families/limited_a_inverse.py",
        "src/grashof_workspace/pointing_program/limit_records.py",
        "scripts/run_pointing_work02.py",
    )
    manifest = {
        "schema": "pointing_program_02_source_release_manifest_v1",
        "reviewed_head": REVIEWED_HEAD,
        "producer_head": git(root, "rev-parse", "HEAD"),
        "branch": git(root, "branch", "--show-current"),
        "record": "data/work02-record.json",
        "record_digest": record.digest,
        "categories": {
            "baseline_discriminator": "data/baseline-discriminator.json",
            "reference_calculations": "data/reference-calculations.json",
            "measured_returns": "data/measured-returns.json",
            "new_numerical_estimates": "data/new-numerical-estimates.json",
        },
        "implemented_steps": ["02.1", "02.2", "02.3"],
        "skipped_steps": {
            "02.4": "adaptive certified sphere bounds are not implemented",
            "02.5": "physical-motion continuation is a separate gated study",
        },
        "source_sha256": {path: sha256(root / path) for path in source_paths},
        "baseline_snapshot_sha256": baseline_manifest,
        "history_actions": {"commit": False, "merge": False, "push": False},
        "global_certificate_claimed": False,
    }
    write_json(output / "manifest.json", manifest)

    checksum_paths = sorted(
        path for path in output.rglob("*") if path.is_file() and path.name != "SHA256SUMS"
    )
    checksums = "".join(f"{sha256(path)}  {path.relative_to(output).as_posix()}\n" for path in checksum_paths)
    (output / "SHA256SUMS").write_text(checksums, encoding="utf-8")
    print(f"{record.schema} {record.digest} {len(checksum_paths)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
