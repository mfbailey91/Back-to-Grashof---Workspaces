"""Linkage-level tangency and independently checked exclusions."""
import math

import pytest

from grashof_workspace.pointing_families.uru_02f.request import FIVE_STOP_DEGREES, Request
from grashof_workspace.pointing_families.uru_02f1.contact import forced_contact
from grashof_workspace.pointing_families.uru_02f1.strict_verify import verify_strict


@pytest.mark.parametrize("y", [-.5, .5])
@pytest.mark.parametrize("z", [-1.6, -.5, .5, 1.6])
def test_contact_and_adjoining_exterior(y, z):
    for qy, expected in ((y, "YES"), (math.nextafter(y, math.copysign(math.inf, y)), "NO")):
        request = Request.create((1, 1, .25), (0, qy, z))
        proof = forced_contact(request)
        assert proof is not None and proof.status == expected
        verify_strict(request, proof.method, proof.status, proof.certificate)
    assert forced_contact(Request.create((1, 1, .25), (0, math.nextafter(y, 0), z))) is None


def test_contact_transforms_and_narrowed_domain():
    options = {"stops": [(-50, 70), *FIVE_STOP_DEGREES[1:]], "offsets": (10, 0, 0, 0, 0)}
    for request, expected in (
        (Request.create((4, 4, 1), (0, 2, 4), **options), "YES"),
        (Request.create((1, 1, .25), (0, .5, 1), stops=[(-59, 59), *FIVE_STOP_DEGREES[1:]]), "NO"),
        (Request.create((1, 1, .25), (0, .5, 1), stops=[(-60,60), *FIVE_STOP_DEGREES[1:3], (-89, 89), (-165, 165)]), "NO"),
        (Request.create((1, 1, .25), (0, .5, 1), stops=[(-60,60), *FIVE_STOP_DEGREES[1:3], (-90,-90), (180,180)]), "YES"),
    ):
        proof = forced_contact(request)
        assert proof is not None and proof.status == expected
        verify_strict(request, proof.method, proof.status, proof.certificate)
