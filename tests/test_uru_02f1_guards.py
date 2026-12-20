"""Regression controls for exact position authority."""
import math

import pytest

from grashof_workspace.pointing_families.uru_02f.request import Request
from grashof_workspace.pointing_families.uru_02f1.guards import exact_guards
from grashof_workspace.pointing_families.uru_02f1.strict_verify import verify_strict

CASES = [
    ((1.5, .75, .75), (2.9828979173151655, 0., 0.), {}, "NO"),
    ((1.55, 1.4, .05), (2.974827872900311, 0., 0.), {}, "NO"),
    ((1, 1, 1), ("0.99999999999999999999", 0, 0), {"stops": [None, None, 0, None, None]}, "NO"),
    ((1, 1, 1), (1, 0, 0), {"stops": [None, None, 0, None, None]}, "YES"),
    ((1, 1, 1), (0, 3, 0), {"stops": [(90, 180), None, None, None, None]}, "YES"),
    ((1, 1, 1), (0, 3, 0), {"stops": [(105, 195), None, None, None, None], "offsets": (15, 0, 0, 0, 0)}, "YES"),
    ((1, 1, 0), (0, 0, 0), {"stops": [None, None, (3, "3.14159265358979324"), None, None], "units": "radians"}, "YES"),
    ((1, 1, 0), (0, 0, 0), {"stops": [None, None, (3, math.pi), None, None], "units": "radians"}, "NO"),
    ((1, 1, 0), (0, 0, 0), {"stops": [None, None, (3, "3.141592653589794"), None, None], "units": "radians"}, "YES"),
    ((1, 1, "0.00000001"), ("2.00000000982", 0, 0), {"stops": [0, 0, None, 0, 0]}, "NO"),
    ((1, 1, "0.00000001"), ("2.00000001", 0, 0), {"stops": [0, 0, None, 0, 0]}, "YES"),
]


@pytest.mark.parametrize(("lengths", "target", "options", "status"), CASES)
def test_eleven_strict_controls(lengths, target, options, status):
    request = Request.create(lengths, target, **options)
    proofs = exact_guards(request)
    assert {proof.status for proof in proofs} == {status}
    for proof in proofs:
        verify_strict(request, proof.method, proof.status, proof.certificate)


def test_exact_guard_cannot_be_swapped_across_authored_requests():
    first = Request.create((1, 1, 0), (0, 0, 0), stops=[None, None, (3, math.pi), None, None], units="radians")
    second = Request.create((1, 1, 0), (0, 0, 0), stops=[None, None, (3, "3.14159265358979324"), None, None], units="radians")
    proof, = exact_guards(first)
    with pytest.raises(ValueError):
        verify_strict(second, proof.method, proof.status, proof.certificate)
