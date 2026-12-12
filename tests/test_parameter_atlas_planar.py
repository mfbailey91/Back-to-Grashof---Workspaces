import csv
import json
from fractions import Fraction
from itertools import product
from pathlib import Path

import pytest

from grashof_workspace.parameter_atlas.__main__ import main
from grashof_workspace.parameter_atlas.planar import (
    classify_planar,
    fixed_arm_trajectory,
    from_contrasts,
    normalize_lengths,
    to_contrasts,
)
from grashof_workspace.planar3r import Planar3R


def test_coordinate_round_trips_and_scale_invariance() -> None:
    rational = (Fraction(1, 7), Fraction(2, 7), Fraction(4, 7), Fraction(0))
    assert from_contrasts(to_contrasts(rational)) == rational
    uvw = (Fraction(-1, 7), Fraction(1, 5), Fraction(2, 13))
    assert to_contrasts(from_contrasts(uvw)) == uvw

    for lengths in ((1, 3, 2, 2.5), (1.2, 1.0, 0.6, 0.4), (1, 1, 1, 3), (1, 1, 1, 4)):
        base = classify_planar(*lengths)
        for factor in (1e-150, 1e-6, 1.0, 1e6, 1e150):
            l1, l2, l3, r = (length * factor for length in lengths)
            point = classify_planar(l1, l2, l3, r)
            assert sum(point.normalized) == pytest.approx(1.0)
            assert from_contrasts(point.contrasts) == pytest.approx(point.normalized)
            assert point.normalized == pytest.approx(base.normalized)
            assert point.contrasts == pytest.approx(base.contrasts)
            assert point.assembly_class == base.assembly_class
            assert point.grashof_class == base.grashof_class
            assert point.terminal_coverage == base.terminal_coverage


def test_eight_sectors_and_change_point_planes_against_fourbar() -> None:
    sectors = list(product((-0.125, 0.125), repeat=3))
    planes = [(0.0, 0.125, 0.25), (0.125, 0.0, 0.25), (0.125, -0.25, 0.0)]
    # A tiny product alone does not put this point in an equality band.
    for u, v, w in [*sectors, *planes, (1e-5, -1e-5, 1e-5)]:
        l1, l2, l3, r = from_contrasts((u, v, w))
        point = classify_planar(l1, l2, l3, r)
        bar = Planar3R(l1, l2, l3).fourbar_at_radius(r)
        assert point.assembly_class == "interior"
        assert bar.is_assemblable()
        assert point.grashof_class == bar.grashof_class()
        assert point.contrast_boundary_planes == tuple(
            label for label, value in zip("uvw", (u, v, w)) if value == 0
        )
        assert (point.terminal_coverage != "incomplete") == (u >= 0 and v * w <= 0)

    for radius, label in [(3.0, "assembly-boundary"), (3.01, "non-assemblable")]:
        point = classify_planar(1, 1, 1, radius)
        bar = Planar3R(1, 1, 1).fourbar_at_radius(radius)
        assert point.assembly_class == label
        assert (label == "assembly-boundary") == bar.is_assemblable()
        assert point.terminal_coverage == "incomplete"


def test_same_sorted_lengths_have_different_terminal_coverage() -> None:
    a = classify_planar(1, 3, 2, 2.5)
    b = classify_planar(2, 3, 1, 2.5)
    assert sorted(a.normalized) == sorted(b.normalized)
    assert a.grashof_class == b.grashof_class == "grashof"
    assert a.terminal_coverage == "incomplete"
    assert b.terminal_coverage == "full-strict"


@pytest.mark.parametrize(
    ("lengths", "r", "coverage", "inner", "outer"),
    [
        ((1.2, 1, 0.6), 0.0, "full-strict", False, False),
        ((3, 2, 1), 0.0, "full-boundary", True, False),
        ((1, 1, 2), 0.0, "full-boundary", False, True),
        ((1, 1, 3), 0.0, "incomplete", False, False),
        ((1.2, 1, 0.6), 0.4, "full-boundary", True, False),
        ((1.2, 1, 0.6), 0.6, "incomplete", False, False),
        ((1.2, 1, 0.6), 0.8, "full-boundary", True, False),
        ((1.2, 1, 0.6), 1.6, "full-boundary", False, True),
        ((1.2, 1, 0.6), 1.6 + 1e-13, "full-boundary", False, True),
        ((1.2, 1, 0.6), 1.6 + 1e-8, "incomplete", False, False),
        ((2, 2, 1), 1.0, "full-boundary", True, False),
        ((3, 2, 2), 3.0, "full-boundary", True, True),
    ],
)
def test_coverage_matches_wrist_and_oracle(
    lengths: tuple[float, float, float],
    r: float,
    coverage: str,
    inner: bool,
    outer: bool,
) -> None:
    point = classify_planar(*lengths, r)
    arm = Planar3R(*lengths)
    physical_tol = point.tol * point.perimeter
    low, high = arm.wrist_distance_bounds(r)
    full = (
        low >= arm.two_link_inner_radius - physical_tol
        and high <= arm.two_link_outer_radius + physical_tol
    )
    assert full == arm.is_dexterous_radius(r, tol=physical_tol)
    assert full == (point.terminal_coverage != "incomplete")
    assert point.terminal_coverage == coverage
    assert point.continuous_nonsingular_traversal == (coverage == "full-strict")
    assert (point.inner_wrist_boundary, point.outer_wrist_boundary) == (inner, outer)
    assert point.degenerate_ground == (r == 0)
    if r == 0:
        assert point.grashof_class == "not-applicable"


def test_fixed_arm_line_intersections_and_zero_width_components() -> None:
    arm = Planar3R(1.2, 1, 0.6)
    a = arm.reachable_radial_interval()[1]
    trajectory = fixed_arm_trajectory(arm.l1, arm.l2, arm.l3, samples=7)
    x0 = normalize_lengths(arm.l1, arm.l2, arm.l3, 0)
    x1 = (0.0, 0.0, 0.0, 1.0)
    for sample in trajectory.samples:
        t = sample.t
        assert t == pytest.approx(sample.point.r / (a + sample.point.r))
        assert sample.point.normalized == pytest.approx(
            [(1 - t) * start + t * end for start, end in zip(x0, x1)]
        )

    # Intersect the affine contrast line with the three equality planes and
    # map those crossings back to physical radius.
    roots = [start / (start - end) for start, end in zip(to_contrasts(x0), to_contrasts(x1))]
    crossing_radii = sorted(a * t / (1 - t) for t in roots)
    assert crossing_radii == pytest.approx([0.4, 0.8, 1.6])
    for component, expected in zip(
        trajectory.full_coverage,
        ((0.0, crossing_radii[0]), (crossing_radii[1], crossing_radii[2])),
        strict=True,
    ):
        assert component.r == pytest.approx(expected)
        assert component.t == pytest.approx([r / (a + r) for r in expected])
        assert not component.zero_width
        for endpoint in component.r:
            assert endpoint in [sample.point.r for sample in trajectory.samples]

    zero_width = fixed_arm_trajectory(3, 2, 2).full_coverage[1]
    assert zero_width.r == (3.0, 3.0)
    assert zero_width.zero_width
    assert fixed_arm_trajectory(1, 1, 2).full_coverage[0].r == (0.0, 0.0)
    assert not fixed_arm_trajectory(1, 1, 3).full_coverage


def test_rejects_invalid_lengths_chart_coordinates_and_sample_count() -> None:
    for lengths in ((0, 1, 1, 0), (1, -1, 1, 0), (1, 1, 1, -1), (1, 1, 1, float("nan"))):
        with pytest.raises(ValueError):
            classify_planar(*lengths)
    with pytest.raises(ValueError):
        to_contrasts((0.1, 0.1, 0.1, 0.1))
    with pytest.raises(ValueError):
        from_contrasts((1.0, 1.0, -1.0))
    with pytest.raises(ValueError):
        classify_planar(1, 1, 1, 1, tol=-1.0)
    with pytest.raises(ValueError):
        fixed_arm_trajectory(1, 1, 1, samples=1)


def test_export_is_deterministic_and_preserves_plot_coordinates(tmp_path: Path) -> None:
    args = [
        "export-planar",
        "--lengths",
        "1.2",
        "1.0",
        "0.6",
        "--samples",
        "9",
        "--length-unit",
        "m",
        "--output",
        str(tmp_path),
    ]
    assert main(args) == 0
    json_path, csv_path = (tmp_path / name for name in ("trajectory.json", "trajectory.csv"))
    original = (json_path.read_bytes(), csv_path.read_bytes())
    assert main(args) == 0
    assert original == (json_path.read_bytes(), csv_path.read_bytes())

    payload = json.loads(original[0])
    assert payload["schema_version"] == "planar_parameter_atlas_v1"
    assert payload["arm"] == {"l1": 1.2, "l2": 1.0, "l3": 0.6}
    assert payload["length_unit"] == "m"
    assert payload["controls"]["grashof_incomplete_terminal"]["terminal_coverage"] == "incomplete"
    with csv_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row, sample in zip(rows, payload["samples"], strict=True):
        assert row["length_unit"] == "m"
        assert float(row["r"]) == sample["point"]["r"]
        assert float(row["t"]) == sample["t"]
        assert [float(row[key]) for key in "uvw"] == sample["point"]["contrasts"]
