"""Check consistency of numerical area diagnostics at the recorded scales."""

import numpy as np
import pytest
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2.sections.wire import Plane
from grashof_workspace.pointing_families.uru_02g2.surface_checks import (
    typical_area,
    typical_reference,
)
from grashof_workspace.pointing_families.uru_02h import transfer_area
from grashof_workspace.pointing_families.uru_02h.brep import arm02


def rectangle(left, right, low=0., high=1.):
    vertices = np.array(((left, low, 0.), (right, low, 0.), (right, high, 0.), (left, high, 0.)))
    return vertices[np.array(((0, 1), (1, 2), (2, 3), (3, 0)))]


@pytest.mark.parametrize(("wire_left", "wire_right", "wire_area", "difference"),
                         ((0., 1., 1., 0.), (0., .5, .5, .5), (2., 3., 1., 2.)))
def test_equal_nested_and_disjoint_areas(wire_left, wire_right, wire_area, difference):
    sections = rectangle(wire_left, wire_right)
    grids = [[(.25, .5, [(0., 1.)]), (.75, .5, [(0., 1.)])]] * 2
    result = transfer_area.symmetric_difference(sections, grids, 1., wire_area, open_chains=0)
    assert result["status"] == "ESTIMATE"
    assert result["model2_estimate"] == difference


def test_inconsistent_overlap_is_unresolved_instead_of_clamped():
    sections = rectangle(0., 1.)
    # This coarse chord integration overcounts the physical overlap.
    grids = [[(.5, 1., [(0., 1.)])], [(.5, 1.1, [(0., 1.)])]]
    result = transfer_area.symmetric_difference(sections, grids, 1., .95, open_chains=0)
    assert result["status"] == "AREA_UNRESOLVED"
    assert result["model2_estimate"] is None
    assert result["raw_model2_estimates"][-1] < 0.
    assert result["nominal_bounds_model2"][0] == pytest.approx(.05)


def test_small_cap_disagreement_respects_numerical_uncertainty():
    # Scaling units and estimates together must preserve the failure.
    # A slightly oversized numerical intersection is large at cap scale.
    sections = rectangle(0., 1e-5, 0., 1e-5)
    grids = [[(5e-6, 9.6e-6, [(0., 1e-5)])],
             [(5e-6, 9.9e-6, [(0., 1e-5)])]]
    result = transfer_area.symmetric_difference(
        sections, grids, 1e-10, 9.8e-11, open_chains=0, analytical_error=1e-12,
    )
    assert result["status"] == "AREA_UNRESOLVED"
    assert result["model2_estimate"] is None
    assert result["nominal_bounds_model2"][0] == pytest.approx(2e-12, rel=1e-12, abs=0.)
    assert result["component_uncertainty_model2"][0] == 1e-12
    assert result["consistent_within_reported_uncertainty"]


def test_small_physical_polar_cap_disjoint_from_wire():
    physical = arm02.physical_card()
    plane = Plane.create((0, 0, 1), "259999/100000")
    analytical_area = typical_area(typical_reference(physical), float(plane.offset))
    assert 0. < analytical_area < 1e-3
    # The plane cuts a small polar cap near the shoulder axis. The supplied
    # diagnostic wire remains outside the entire physical cap.
    wire = rectangle(.1, .101, .002, .003)
    result = transfer_area.symmetric_difference(
        wire, transfer_area.samples(physical, plane), analytical_area, 1e-6, open_chains=0,
    )
    assert result["status"] == "ESTIMATE"
    assert result["quadrature_sample_counts"] == [64, 128]
    assert result["model2_estimate"] == analytical_area + 1e-6


def test_upper_bound_and_nonfinite_inputs():
    estimate = transfer_area.validate_estimates(2., 1., [3., 3.25], [64, 128])
    assert estimate["status"] == "AREA_UNRESOLVED"
    assert estimate["model2_estimate"] is None
    assert estimate["nominal_bounds_model2"] == [1., 3.]
    with pytest.raises(ValueError, match="finite"):
        transfer_area.validate_estimates(2., 1., [3., float("nan")], [64, 128])


def test_wire_and_quadrature_numpy_inputs_can_be_sealed():
    result = transfer_area.validate_estimates(
        1., np.float64(.95), [np.float64(1.), np.float64(.9)], [64, 128],
    )
    assert records.encoded(result)
