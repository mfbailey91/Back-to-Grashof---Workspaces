"""Discriminating global clip and pole controls for the calibrated URU pilot."""

from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02h.brep.coverage import (
    certify,
    strip_polynomial,
)


def pilot(scale=Q(1)):
    return make_profile(tuple(scale*v for v in (Q(8, 5), Q(6, 5), Q(1, 5))), CLASSES["typical90"])


def test_bounds_are_exact_and_cover_corner_collapse():
    control = certify(pilot())
    assert control["radial"]["outer"] == "13/5"
    assert control["pole"]["sine_squared_of_azimuth_deficit"] == "4/39"
    assert Q(control["middle_strip"]["minimum_height"]) > 0
    assert Q(control["middle_strip"]["decrease_margin"]) > 0
    assert strip_polynomial((Q(8, 5), Q(6, 5), Q(1, 5)), Q(13, 5), Q(1)) == 0
    assert strip_polynomial((Q(8, 5), Q(6, 5), Q(1, 5)), Q(13, 5), Q(999, 1000)) > 0


def test_scale_preserves_pole_sector_and_scales_strict_margin():
    first = certify(pilot())
    factor = Q(7, 3)
    scaled = certify(pilot(factor))
    assert scaled["pole"] == first["pole"]
    assert Q(scaled["middle_strip"]["decrease_margin"]) > 0
    assert Q(scaled["radial"]["outer"]) == factor * Q(first["radial"]["outer"])


def test_wrong_axis_and_unsupported_length_family_are_held_at_admission():
    one = pilot()
    one["axes"][3] = "X"
    with pytest.raises(ValueError):
        certify(one)
    with pytest.raises(ValueError, match="pilot"):
        certify(make_profile(("19/10", "9/10", "1/5"), CLASSES["typical90"]))


def test_every_signed_face_has_two_sided_independent_point_controls():
    from grashof_workspace.pointing_families.uru_02h.brep.inspection import exposure_controls

    rows = exposure_controls(pilot())
    assert len(rows) == 12
    assert {row["inside"]["full_pointing"] for row in rows} == {"YES"}
    assert {row["outside"]["full_pointing"] for row in rows} == {"NO"}
