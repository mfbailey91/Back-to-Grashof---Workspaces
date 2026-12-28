import math
from fractions import Fraction

import pytest

from grashof_workspace.pointing_families.uru_ideal_atlas.atlas import angle_image
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import Path, elbow_path, replay


@pytest.mark.parametrize("elevation", [-90, -45, 0, 45, 90])
def test_authored_radius_survives_exact_elevation(elevation):
    contact = Query.from_elevation((1, 1, 1), 3, elevation)
    assert contact.rho2_exact == 9
    assert contact.reachable
    assert angle_image(contact, 3).arcs == ((0., 0.),)
    assert contact.r2_exact + contact.z2_exact == contact.rho2_exact
    if abs(elevation) == 45:
        assert contact.r2_exact == contact.z2_exact == Fraction(9, 2)
    if elevation:
        assert math.copysign(1, contact.z) == math.copysign(1, elevation)
    assert not Query((1, 1, 1), ("3.00000000000000001", 0, 0)).reachable


def test_01b_fold_step_replays_adapt():
    query = Query((1, ".99", 1), (1, 0, 0))
    path = elbow_path(query)
    assert path is not None
    for steps in (360, 720, 1440):
        result = replay(query, path, steps)
        assert result["status"] == "VERIFIED"
        assert result["max_increment_rad"] <= .35
        assert result["winding"] == (0, 0, 1, 0, -1)
    assert replay(query, path, 360)["subdivisions"] > 0
    assert replay(query, path, 360, max_depth=0)["status"] == "OPEN"


def test_false_winding_metadata_rejected():
    query = Query((1, ".99", 1), (1, 0, 0))
    good = elbow_path(query)
    assert good is not None
    lied = Path(good.joint, good.at, (0, 0, 1, 0, 0), good.proof)
    with pytest.raises(ValueError, match="winding"):
        replay(query, lied, 360)
