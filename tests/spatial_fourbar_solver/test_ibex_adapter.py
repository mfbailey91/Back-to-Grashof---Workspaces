from __future__ import annotations

import math
import struct
from dataclasses import replace
from pathlib import Path
from typing import cast

import numpy as np
import pytest

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.assembly import (
    build_global_control_cases,
    reduced_global_problem,
)
from grashof_workspace.spatial_fourbar_solver.ibex_adapter import (
    COV_SIGNATURE,
    DEFAULT_IBEXSOLVE,
    export_reduced_minibex,
    parse_cov_solver_data,
    run_ibexsolve,
)
from grashof_workspace.spatial_fourbar_solver.models import RigidTransform


@pytest.mark.parametrize("family", tuple(OrderedFamily))
def test_reduced_minibex_export_has_declared_dimensions(family: OrderedFamily) -> None:
    case = next(
        item
        for item in build_global_control_cases()
        if item.family is family
        and item.control_kind == "regular_full_periodic_candidate"
        and item.case_index == 0
    )
    exported = export_reduced_minibex(case.geometry)
    if "S" in family.value:
        assert len(exported.variable_names) == 4
        assert len(exported.constraint_expressions) == 3
    else:
        assert len(exported.variable_names) == 5
        assert len(exported.constraint_expressions) == 4
    assert exported.text.startswith("// SF4 reduced equations")
    assert f"geometry_sha256={case.geometry.geometry_sha256}" in exported.text
    assert exported.text.endswith("end\n")
    assert all(
        f"{name} in [-{math.pi:.17g},{math.pi:.17g}];" in exported.text
        for name in exported.variable_names
    )
    point = np.linspace(-0.31, 0.29, len(exported.variable_names), dtype=float)
    namespace: dict[str, object] = {"sin": math.sin, "cos": math.cos}
    namespace.update(
        {name: float(value) for name, value in zip(exported.variable_names, point, strict=True)}
    )
    exported_values = np.asarray(
        [
            float(
                cast(
                    float,
                    eval(expression, {"__builtins__": {}}, namespace),
                )
            )
            for expression in exported.constraint_expressions
        ],
        dtype=float,
    )
    reference = np.asarray(reduced_global_problem(case.geometry).residual(point), dtype=float)
    expected = reference.copy()
    expected[:3] *= case.geometry.reference_length
    assert np.allclose(exported_values, expected, atol=1e-12)


def test_export_preserves_stored_constants_and_native_inverse_semantics() -> None:
    case = next(
        item
        for item in build_global_control_cases()
        if item.family is OrderedFamily.UURU
        and item.control_kind == "regular_full_periodic_candidate"
        and item.case_index == 0
    )
    joints = list(case.geometry.joints)
    attachment = joints[0].attachment_b
    rotation = [list(row) for row in attachment.rotation]
    rotation[0][0] += 2e-10
    perturbed = RigidTransform(
        rotation=tuple(tuple(value for value in row) for row in rotation),  # type: ignore[arg-type]
        translation=attachment.translation,
    )
    joints[0] = replace(joints[0], attachment_b=perturbed)
    geometry = replace(
        case.geometry,
        joints=(joints[0], joints[1], joints[2], joints[3]),
    )
    exported = export_reduced_minibex(geometry)
    point = np.linspace(-0.37, 0.41, len(exported.variable_names), dtype=float)
    namespace: dict[str, object] = {"sin": math.sin, "cos": math.cos}
    namespace.update(
        {name: float(value) for name, value in zip(exported.variable_names, point, strict=True)}
    )
    actual = np.asarray(
        [
            float(eval(expression, {"__builtins__": {}}, namespace))
            for expression in exported.constraint_expressions
        ]
    )
    expected = np.asarray(reduced_global_problem(geometry).residual(point), dtype=float)
    expected[:3] *= geometry.reference_length
    assert np.allclose(actual, expected, atol=2e-14, rtol=2e-14)


@pytest.mark.skipif(not DEFAULT_IBEXSOLVE.is_file(), reason="pinned ibexsolve is absent")
def test_pinned_ibex_validates_reduced_sf4_solution_boxes(tmp_path: Path) -> None:
    case = next(
        item
        for item in build_global_control_cases()
        if item.family is OrderedFamily.UURU
        and item.control_kind == "regular_full_periodic_candidate"
        and item.case_index == 0
    )
    exported = export_reduced_minibex(case.geometry)
    result = run_ibexsolve(
        exported,
        tmp_path,
        eps_min=0.75,
        eps_max=0.75,
        timeout_seconds=2.0,
    )
    reparsed = parse_cov_solver_data(next(tmp_path.glob("*.cov")))
    assert result.return_code == 0
    assert result.cov == reparsed
    assert result.cov.dimension == 5
    assert result.cov.equality_count == 4
    assert result.cov.ibu_boundary_type == 1
    # Ibex 2.9.1 serializes EQU_ONLY here even though the command requested
    # --boundary=full-rank; the request is retained in the command, not promoted
    # into a stronger artifact claim.
    assert result.cov.manifold_boundary_type == 0
    assert "--boundary=full-rank" in result.command
    assert result.cov.search_status in (0, 2, 3)
    if result.cov.search_complete:
        assert result.cov.unknown_box_count == 0
        assert result.cov.pending_box_count == 0
    else:
        assert result.cov.unknown_box_count > 0
    assert result.cov.to_json_dict()["component_connectivity_certified"] is False

    resumed = run_ibexsolve(
        exported,
        tmp_path / "resume",
        eps_min=0.75,
        eps_max=0.75,
        timeout_seconds=0.25,
        input_cov=Path(result.output_cov_path),
    )
    assert resumed.input_cov_sha256 == result.cov.file_sha256
    assert any(item.startswith("--input=") for item in resumed.command)
    assert Path(resumed.output_cov_path) != Path(result.output_cov_path)


def test_mixed_ibu_boundary_not_promoted_to_solver_known(tmp_path: Path) -> None:
    path = tmp_path / "mixed.cov"
    values = bytearray(COV_SIGNATURE)
    values.extend(struct.pack("<I", 5))
    values.extend(struct.pack("<6I", 0, 0, 0, 0, 0, 0))
    values.extend(struct.pack("<6I", 1, 1, 1, 1, 1, 2))
    values.extend(struct.pack("<II", 2, 3))
    for bounds in (((0.0, 0.1), (0.0, 0.1)), ((0.2, 0.3), (0.2, 0.3)), ((0.4, 0.5), (0.4, 0.5))):
        for lower, upper in bounds:
            values.extend(struct.pack("<dd", lower, upper))
    values.extend(struct.pack("<I", 0))  # no inner boxes
    values.extend(struct.pack("<I", 1))  # IBU INNER_AND_OUTER_PT
    values.extend(struct.pack("<III", 2, 0, 1))  # two IBU boundaries
    values.extend(struct.pack("<III", 1, 0, 0))  # one equality, no inequality, EQU_ONLY
    values.extend(struct.pack("<II", 1, 0))  # one solution at box zero
    values.extend(struct.pack("<I", 1))  # parameter index
    for lower, upper in ((0.0, 0.1), (0.0, 0.1)):
        values.extend(struct.pack("<dd", lower, upper))
    values.extend(struct.pack("<I", 0))  # no CovManifold boundary boxes
    values.extend(b"x\x00y\x00")
    values.extend(struct.pack("<IdII", 2, 0.5, 7, 0))
    path.write_bytes(values)

    parsed = parse_cov_solver_data(path)
    assert tuple(item.box_index for item in parsed.solutions) == (0,)
    assert parsed.ibu_boundary_indices == (0, 1)
    assert parsed.pending_indices == ()
    assert parsed.unknown_indices == (1, 2)
