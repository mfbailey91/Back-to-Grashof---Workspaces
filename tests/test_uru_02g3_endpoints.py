"""A finite screen cannot substitute for the extent of the material."""

from fractions import Fraction as Q

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g2 import triangles
from grashof_workspace.pointing_families.uru_02g2.sections import typical
from grashof_workspace.pointing_families.uru_02g3 import endpoint_mesh, endpoints

PROFILE = make_profile(("8/5", "6/5", "1/5"), CLASSES["typical90"])


def example(length="1/100", first="1/4", **changes):
    probes = {Q(0): "NO", Q(1, 2): "YES", Q(1): "NO"}
    wire = {
        "status": "OK",
        "contacts": [],
        "coplanar_candidates": 0,
        "endpoint_hits": [],
        "crossings": [first, "3/4"],
        "samples": [[str(t), g] for t, g in probes.items()],
        **changes,
    }
    roots = [(x, x) for x in (Q(1, 4), Q(3, 4))]
    return endpoints.assess((Q(0),) * 3, (Q(length), Q(0), Q(0)), probes, roots, wire, Q(3))


def test_closed_tolerance_and_stricter_budget():
    # A shift of 0.05 on an interval of 0.50 is exactly allowed at this scale.
    assert example(first="3/10")["pass"]
    res = example(length="1/1000", first="31/100")
    assert (
        res["probes_pass"] and res["within_scale"] and not res["within_width"] and not res["pass"]
    )
    res = example(length="1", first="251/1000")
    assert (
        res["probes_pass"] and res["within_width"] and not res["within_scale"] and not res["pass"]
    )


@pytest.mark.parametrize(
    "change",
    [
        {"status": "OPEN"},
        {"crossings": ["3/4", "1/4"]},
        {"crossings": ["1/4", "1/4"]},
        {"crossings": ["1/4", "1/2", "3/4"]},
        {"samples": []},
        {"contacts": ["1/3"]},
        {"endpoint_hits": ["0"]},
        {"coplanar_candidates": 1},
    ],
)
def test_reject_ambiguous_wire(change):
    assert not example(**change)["pass"]


def test_broad_phase_exactly_matches_original():
    rng = np.random.default_rng(20261227)
    vertices = rng.normal(size=(300, 3))
    faces = np.arange(len(vertices)).reshape(-1, 3)
    wire = triangles.TriangleMesh(vertices, faces, np.empty((0, 3)))
    indexed = endpoints.IndexedWire(wire)
    for start, finish in [
        (np.zeros(3), np.ones(3)),
        (np.zeros(3), np.array([0.0, 0.0, 1.0])),
        *rng.normal(size=(20, 2, 3)),
    ]:
        p, q = triangles.vector(start), triangles.vector(finish)
        np.testing.assert_array_equal(indexed.line_candidates(p, q), wire.line_candidates(p, q))


def test_projection_retains_both_seam_constraints():
    chart = typical.bind(PROFILE)
    r = float(chart.lower.lo)
    t = typical.split(chart, r)[1]
    rho = (r * r - t * t) ** 0.5
    angles = np.array([3.05, 3.11])
    xyz = np.column_stack((rho * np.cos(angles), rho * np.sin(angles), [t, t]))
    mid = endpoint_mesh._midpoint(chart, xyz, ["inner-1-polar-rear", "rear-1"])
    assert np.linalg.norm(mid) == pytest.approx(r)
    assert np.linalg.norm(np.asarray(mid) - [0, 0, 1.6]) == pytest.approx(1.0)


def test_bad_segment_is_not_passed_off_as_contact():
    with pytest.raises(ValueError, match="nondegenerate"):
        next(endpoint_mesh.levels(PROFILE, [[[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]]))
