"""Focused regressions for independent carrier/error readback."""

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02h.brep import arm02
from grashof_workspace.pointing_families.uru_02h.brep import tessellation_error as error


@pytest.fixture
def mechanism():
    graph = arm02.build(arm02.physical_card())
    return graph, {f["id"]: f for f in graph["supports"]}, error.Model.arm(graph["model"]["physical"])


@pytest.mark.parametrize("name", ["rear-n", "rear-p", "middle-p-p", "middle-n-n"])
def test_collapsed_pole_has_a_tight_interval_and_finite_bound(mechanism, name):
    graph, faces, model = mechanism
    # A valid normalized triangle with one vertex exactly at the outer pole.
    uv = np.array([[0.99, 0], [1, 0], [0.99, .01]])
    side = faces[name]
    if side["orientation"] < 0:
        uv = uv[::-1]
    xyz = np.asarray([arm02.face_point(graph, name, point) for point in uv])
    report = error.face_checks(model, side, xyz[None], uv[None], np.array([7]))
    assert report["bounds_model_units"]["vertex_to_exact_chart_corner"]["value"] < 1e-12
    assert report["measurements"]["sampled_nonoutward_or_degenerate_facets"] == 0
    assert report["bounds_model_units"]["flat_simplex_to_untrimmed_carrier"]["value"] > 0


def test_orientation_and_decimal_rounding_are_separate(mechanism):
    graph, faces, model = mechanism
    uv = np.array([[0.2, 0.2], [0.25, 0.21], [0.24, 0.3]])
    face = faces["outer"]
    assert face["orientation"] > 0
    xyz = np.asarray([arm02.face_point(graph, "outer", point) for point in uv])
    linear = error.face_checks(model, face, xyz[None], uv[None], np.array([4]))
    reverse = error.face_checks(model, face, xyz[None, ::-1], uv[None, ::-1], np.array([4]), literal=True)
    assert linear["measurements"]["sampled_nonoutward_or_degenerate_facets"] == 0
    assert reverse["measurements"]["first_nonoutward_or_degenerate_facet"] == 4
    assert reverse["bounds_model_units"]["vertex_to_exact_chart_corner"]["value"] >= (
        linear["bounds_model_units"]["vertex_to_exact_chart_corner"]["value"]
    )
