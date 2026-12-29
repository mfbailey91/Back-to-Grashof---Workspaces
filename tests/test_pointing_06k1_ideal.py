from fractions import Fraction as Q
from math import cos, pi
from statistics import fmean

import pytest

from grashof_workspace.pointing_families.lwr06k.ideal import GroundedTorus


def test_exact_torus_boundary_closes_with_both_radial_and_normal_contacts():
    torus = GroundedTorus()
    assert torus.major == 400 and torus.minor == 272
    assert torus.dimension == 3
    for p in ((128,0,0), (-128,0,0), (0,0,672), (0,0,-672), (400,272,0), (-400,-272,0)):
        assert torus.contains(p)
    for p in ((Q(127999,1000),0,0), (0,0,Q(672001,1000)), (400,Q(272001,1000),0), (0, 0, 0),
              (0, 272, 0)):
        assert not torus.contains(p)


def test_nonempty_circle_at_equality_and_empty_beyond():
    circle = GroundedTorus(tool=390)
    empty = GroundedTorus(tool=Q(390001,1000))
    assert circle.dimension == 1 and circle.minor == 0 and circle.contains((400,0,0))
    assert not circle.contains((400,Q(1,1000),0))
    assert circle.surface_area_over_pi_squared == circle.volume_over_pi_squared == 0
    assert empty.dimension is None and empty.minor is None and not empty.contains((400,0,0))


def test_zero_tool_and_rescaling_preserve_exact_membership_and_measure():
    baseline = GroundedTorus(tool=0)
    assert baseline.minor == 390
    assert baseline.contains((10,0,0)) and not baseline.contains((Q(9999,1000),0,0))
    for scale in (Q(1,1000), Q(3,2)):
        scaled = GroundedTorus(400*scale,390*scale,118*scale)
        torus = GroundedTorus()
        assert scaled.surface_area_over_pi_squared == torus.surface_area_over_pi_squared*scale**2
        assert scaled.volume_over_pi_squared == torus.volume_over_pi_squared*scale**3
        for coords in ((128,0,0), (0,0,0), (400,271,0), (400,273,0)):
            assert scaled.contains(tuple(scale*x for x in coords)) == torus.contains(coords)


def test_area_and_volume_replay_against_two_independent_integrals():
    torus = GroundedTorus(400,390,118)
    a, r = torus.major, torus.minor
    n = 256
    # Surface of revolution parameter speed s(a+s cos t). The volume slice
    # at y=s sin t is the annulus difference times dy/dt.
    speed = fmean(r*(a+r*cos((j+.5)*2*pi/n)) for j in range(n))
    volume = fmean(4*pi*a*r*r*cos(-pi/2+(j+.5)*pi/n)**2 for j in range(n))*pi
    assert torus.surface_area_over_pi_squared == 435200
    assert torus.volume_over_pi_squared == 59187200
    assert speed*4 == pytest.approx(float(torus.surface_area_over_pi_squared), rel=1e-12)
    assert volume/(pi*pi) == pytest.approx(float(torus.volume_over_pi_squared), rel=1e-12)


@pytest.mark.parametrize("sizes", [(390,390,118), (400,0,118), (400,390,-1)])
def test_unsupported_ideal_geometry_is_rejected(sizes):
    with pytest.raises(ValueError, match="grounded torus"):
        GroundedTorus(*sizes)
