"""Build the offline HTML and generate reference fixtures from the Python oracle."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from hashlib import sha256
from math import cos, pi, sin
from pathlib import Path
from random import Random

from grashof_workspace.fourbar_poses import admissible_input_angle_interval, solve_planar_2r
from grashof_workspace.parameter_atlas.planar import classify_planar, fixed_arm_trajectory
from grashof_workspace.planar3r import Planar3R

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
HTML_NAME = "planar_parameter_space.html"


def fixture_cases():
    """The paper examples, boundary controls, and seeded oracle probes."""
    cases = [
        ("restricted", (1.2, 1.0, 0.6), 1.9),
        ("complete", (1.2, 1.0, 0.6), 1.2),
        ("origin", (1.2, 1.0, 0.6), 0.0),
        ("inner-endpoint", (1.2, 1.0, 0.6), 0.4),
        ("annulus-start", (1.2, 1.0, 0.6), 0.8),
        ("annulus-end", (1.2, 1.0, 0.6), 1.6),
        ("radial-gap", (1.2, 1.0, 0.6), 0.6),
        ("outer-collinear", (1.2, 1.0, 0.6), 2.8),
        ("unreachable", (1.2, 1.0, 0.6), 3.0),
        ("role-a", (1.0, 3.0, 2.0), 2.5),
        ("role-b", (2.0, 3.0, 1.0), 2.5),
        ("fold-full", (2.0, 2.0, 1.0), 1.0),
        ("fold-restricted", (1.0, 1.0, 1.5), 1.5),
        ("zero-width", (3.0, 2.0, 2.0), 3.0),
        ("origin-singular", (1.0, 1.0, 2.0), 0.0),
        ("origin-unreachable", (1.0, 1.0, 3.0), 0.0),
        ("inner-collinear-proximal", (3.0, 1.0, 1.0), 1.0),
        ("inner-collinear-terminal", (1.0, 1.0, 3.0), 1.0),
    ]
    rng = Random(206)
    for index in range(36):
        lengths = tuple(rng.randint(10, 400) / 100 for _ in range(3))
        r = round(rng.uniform(0, 1.15 * sum(lengths)), 2)
        cases.append((f"seeded-{index:02}", lengths, r))
    return cases


def case_record(case_id, lengths, r):
    arm = Planar3R(*lengths)
    point = classify_planar(*lengths, r)
    trajectory = fixed_arm_trajectory(*lengths, samples=2)
    tol = point.tol * point.perimeter
    input_bounds = admissible_input_angle_interval(arm.fourbar_at_radius(r), tol=tol)
    probes = []
    for phi in (-pi, -2.3, -1.43, -0.58, 0.0, 0.58, 1.43, 2.3, pi):
        wrist = (r - arm.l3 * cos(phi), -arm.l3 * sin(phi))
        solution = solve_planar_2r(wrist, arm.l1, arm.l2, tol=tol)
        fold = r == arm.l3 and arm.l1 == arm.l2 and phi == 0.0
        probes.append(
            {
                "phi": phi,
                "feasible": solution is not None or fold,
                "elbow": solution[0] if solution is not None else None,
            }
        )
    return {
        "id": case_id,
        "point": asdict(point),
        "reachable": trajectory.reachable_r,
        "full": [interval.r for interval in trajectory.full_coverage],
        "input_bounds": input_bounds,
        "headings": probes,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=HERE)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    fixtures = args.output_dir / "fixtures"
    fixtures.mkdir(exist_ok=True)
    adapter = (HERE / "planar_adapter.js").read_text(encoding="utf-8")
    app = (HERE / "stage2_app.js").read_text(encoding="utf-8")
    template = (HERE / "stage2_template.html").read_text(encoding="utf-8")
    sources = (
        HERE / "build_stage2.py",
        HERE / "planar_adapter.js",
        HERE / "stage2_app.js",
        HERE / "stage2_template.html",
        REPO / "src/grashof_workspace/parameter_atlas/planar.py",
        REPO / "src/grashof_workspace/planar3r.py",
        REPO / "src/grashof_workspace/fourbar.py",
        REPO / "src/grashof_workspace/fourbar_poses.py",
    )
    hashes = {
        str(file.relative_to(REPO)): sha256(file.read_bytes()).hexdigest() for file in sources
    }
    metadata = {
        "schema": "pa02b_stage2_controls_v1",
        "source_sha256": hashes,
        "classification": "grashof_workspace.parameter_atlas.planar.classify_planar",
        "radial_intervals": "grashof_workspace.parameter_atlas.planar.fixed_arm_trajectory",
        "heading_oracle": "grashof_workspace.fourbar_poses",
        "cases": [case_record(*case) for case in fixture_cases()],
    }
    (fixtures / "stage2_controls.json").write_text(
        json.dumps(metadata, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf-8",
    )
    document = template.replace("/* INLINE_STAGE2_ADAPTER */", adapter.rstrip()).replace(
        "/* INLINE_STAGE2_APP */", app.rstrip()
    )
    (args.output_dir / HTML_NAME).write_text(document, encoding="utf-8")


if __name__ == "__main__":
    main()
