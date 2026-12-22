"""Export deterministic source evidence for Work 03.1--03.3."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import subprocess
from collections.abc import Mapping
from fractions import Fraction
from pathlib import Path
from typing import Any

from grashof_workspace.pointing_families.b_atlas import classify as classify_b
from grashof_workspace.pointing_families.b_atlas import direction as direction_b
from grashof_workspace.pointing_families.b_atlas import ray_atlas
from grashof_workspace.pointing_families.c import classify as old_classify_c
from grashof_workspace.pointing_families.c_sections import (
    axial_classify,
    equatorial_heading,
    zero_tool_classify,
)

REVIEWED_HEAD = "c48dfd9ef38c2e7bb345f313b107a472b17e2d2a"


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


def node_json(root: Path, relative: str) -> dict[str, object]:
    script = root / relative
    completed = subprocess.run(
        ["node", str(script)],
        cwd=script.parent,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout)  # type: ignore[no-any-return]


def reference_calculations() -> dict[str, object]:
    atlas = ray_atlas((5.0, 7.0, 5.0), 0.0)
    full_events = atlas.full_points
    if [event.radius for event in full_events] != [1.0, 7.0]:
        raise AssertionError("Family B must retain both isolated full rings")
    near = classify_b((5.0, 7.0, 5.0), (7.0, 0.0, 1e-12))
    if near.kind != "PARTIAL":
        raise AssertionError("strict near-contact control must remain PARTIAL")
    return {
        "category": "reference_calculations",
        "cases": [
            {
                "id": "b-two-isolated-rings",
                "status": "FULL_CONTACTS",
                "method": atlas.method,
                "lengths": list(atlas.lengths),
                "inclination_rad": atlas.inclination,
                "events": [jsonable(event) for event in full_events],
                "support": (
                    "analytical quadratic roots re-evaluated in the original signed "
                    "squared predicates"
                ),
            },
            {
                "id": "b-near-outer-ring-counterexample",
                "status": near.kind,
                "method": near.method,
                "target": [7.0, 0.0, 1e-12],
                "full_margins_squared": jsonable(near.full_margins_squared),
                "support": "strict exact-decimal negative squared margin",
            },
        ],
        "claim_boundary": (
            "The event partition is exact only on the stated one-dimensional ray. "
            "Revolution dimensions are recorded separately; no sampled cell is promoted."
        ),
    }


def measured_returns() -> dict[str, object]:
    return {
        "category": "measured_returns",
        "status": "NOT_RUN",
        "returns": [],
        "reason": "Work 03.6 reconstruction and physical continuation were not authorized.",
        "claim_boundary": "No trace, component, return, or path-connectivity claim is made.",
    }


def numerical_estimates() -> dict[str, object]:
    b_direction = direction_b((5.0, 7.0, 5.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    if b_direction.decision != "YES":
        raise AssertionError("isolated B ring direction witness must verify")

    c_radii = (1.0, math.sqrt(2.0), 1.6)
    old = [old_classify_c((1.0, 1.0, 0.0), (radius, 0.0, 0.0)).kind for radius in c_radii]
    exact = [zero_tool_classify((1.0, 1.0, 0.0), (radius, 0.0, 0.0)) for radius in c_radii]
    if old != ["UNKNOWN", "UNKNOWN", "UNKNOWN"]:
        raise AssertionError("reviewed C comparator no longer matches the recorded baseline")
    if [decision.kind for decision in exact] != ["FULL", "FULL", "PARTIAL"]:
        raise AssertionError("zero-tool C section controls changed")

    axial = axial_classify((1.0, 1.0, 0.5), (0.0, 0.0, 1.5))
    equatorial_yes = equatorial_heading((1.0, 1.0, 0.5), 1.5, 1.0 / 3.0)
    equatorial_no = equatorial_heading((1.0, 1.0, 0.5), 1.5, 0.0)
    if (axial.kind, equatorial_yes.decision, equatorial_no.decision) != (
        "FULL",
        "YES",
        "NO",
    ):
        raise AssertionError("positive-offset C controls changed")

    return {
        "category": "new_numerical_estimates",
        "cases": [
            {
                "id": "b-ring-direction-witnesses",
                "status": b_direction.decision,
                "method": b_direction.method,
                "payload": jsonable(b_direction),
                "support": "production FK residuals; independent fixed-pin POE is asserted by the source tests",
            },
            {
                "id": "c-zero-tool-section",
                "status": [decision.kind for decision in exact],
                "radii": list(c_radii),
                "old_comparator": old,
                "payload": [jsonable(decision) for decision in exact],
                "support": "outward-rounded decisive quadratics and source-FK witnesses",
            },
            {
                "id": "c-positive-offset-controls",
                "status": [axial.kind, equatorial_yes.decision, equatorial_no.decision],
                "payload": {
                    "axial": jsonable(axial),
                    "equatorial_yes": jsonable(equatorial_yes),
                    "equatorial_no": jsonable(equatorial_no),
                },
                "support": "exact axial theorem and pointwise bounded scalar decisions",
            },
        ],
        "claim_boundary": (
            "Pointwise equatorial headings do not certify a whole sphere. Generic "
            "positive-tool off-axis C targets remain UNKNOWN pending a validated cap cover."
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

    files = {
        "baseline_old_behavior": "data/baseline-old-behavior.json",
        "browser_boundary": "data/browser-boundary.json",
        "reference_calculations": "data/reference-calculations.json",
        "measured_returns": "data/measured-returns.json",
        "new_numerical_estimates": "data/new-numerical-estimates.json",
    }
    write_json(
        output / files["baseline_old_behavior"],
        node_json(root, "docs/paper/interactive/pointing_lab/check_work03_baseline.cjs"),
    )
    write_json(
        output / files["browser_boundary"],
        node_json(
            root,
            "docs/paper/interactive/pointing_lab/check_families_b_atlas_exact.cjs",
        ),
    )
    write_json(output / files["reference_calculations"], reference_calculations())
    write_json(output / files["measured_returns"], measured_returns())
    write_json(output / files["new_numerical_estimates"], numerical_estimates())

    commands = (
        "node docs/paper/interactive/pointing_lab/check_work03_baseline.cjs\n"
        "node docs/paper/interactive/pointing_lab/check_families_b_atlas_exact.cjs\n"
        "PYTHONPATH=src python -B scripts/run_pointing_work03.py <fresh-output>\n"
        "PYTHONPATH=src python -B -m pytest -p no:cacheprovider -o addopts= -q "
        "tests/test_pointing_families_b_atlas.py tests/test_pointing_families_c_sections.py "
        "tests/test_pointing_families_source.py tests/test_pointing_work03_exporter.py\n"
        "python -B -m ruff check --no-cache src/grashof_workspace/pointing_families/b_atlas.py "
        "src/grashof_workspace/pointing_families/c_sections.py scripts/run_pointing_work03.py\n"
        "MYPY_CACHE_DIR=<outside-repository> python -B -m mypy --strict "
        "src/grashof_workspace/pointing_families/b_atlas.py "
        "src/grashof_workspace/pointing_families/c_sections.py scripts/run_pointing_work03.py\n"
    )
    (output / "reproducible-commands.log").write_text(commands, encoding="utf-8")
    gates = (
        "gate\tstatus\tdetail\n"
        "work03_1_six_family_audit\tPASS\treviewed comparator behavior retained\n"
        "work03_2_b_python_atlas\tPASS\ttwo isolated rings and strict near-contact control\n"
        "work03_2_shared_browser_boundary\tPASS\tDOM-free exact-decimal event contract\n"
        "work03_3_c_exact_sections\tPASS\tzero-tool, axial, and pointwise equatorial controls\n"
        "work03_4_positive_offset_cap_cover\tSKIP\tno validated interval cover; generic targets UNKNOWN\n"
        "work03_5_pointing_lab\tSKIP\tC cap cover unavailable; presentation integration not reviewed\n"
        "work03_6_reconstruction\tSKIP\tmeasured returns NOT_RUN\n"
    )
    (output / "gates.tsv").write_text(gates, encoding="utf-8")

    source_paths = (
        "src/grashof_workspace/pointing_families/b_atlas.py",
        "src/grashof_workspace/pointing_families/c_sections.py",
        "docs/paper/interactive/pointing_lab/check_work03_baseline.cjs",
        "docs/paper/interactive/pointing_lab/families_b_atlas_exact.js",
        "docs/paper/interactive/pointing_lab/check_families_b_atlas_exact.cjs",
        "scripts/run_pointing_work03.py",
    )
    manifest = {
        "schema": "pointing_program_03_source_release_manifest_v1",
        "reviewed_head": REVIEWED_HEAD,
        "producer_head": git(root, "rev-parse", "HEAD"),
        "branch": git(root, "branch", "--show-current"),
        "categories": files,
        "implemented_steps": [
            "03.1",
            "03.2-python",
            "03.2-browser-source",
            "03.3-exact-sections",
        ],
        "skipped_steps": {
            "03.4": "validated positive-offset cap cover not implemented",
            "03.5": "Pointing Lab unchanged; C cap cover and cross-view integration remain",
            "03.6": "physical reconstruction not run",
        },
        "smallest_unresolved": {
            "B": (
                "ordering or coincidence of derived non-cardinal binary64 ray roots "
                "near a multiple event"
            ),
            "B_evidence_needed": (
                "outward root isolation or exact algebraic event coordinates; exact point "
                "predicates alone do not certify the numerical root ordering"
            ),
            "C": "a generic positive-tool off-axis target in the residual cap band",
            "C_evidence_needed": (
                "validated mu-interval root cover and inclination minimax with original-g "
                "strict-sign checks"
            ),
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
    print(f"pointing_program_03_source_release_v1 {len(checksum_paths)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
