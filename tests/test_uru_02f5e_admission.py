from copy import deepcopy
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f5c import boundary
from grashof_workspace.pointing_families.uru_02f5d import contact, dispatch, symmetry, verify_contact, verify_transport


TIP = (-Q(89, 100), 0, Q(1, 25))


def signed_request(ray):
    return Request.create(boundary.LENGTHS, TIP, stops=boundary.STOPS, heading=ray)


def test_signed_directions_are_not_the_universal_task():
    fixed_tip = boundary.profile(TIP)
    q1, q2 = signed_request((1, 0, 0)), signed_request((-1, 0, 0))
    solver = dispatch.Dispatcher("analytical")
    assert q1.identity == q2.identity == fixed_tip.identity
    results = [solver.run(q) for q in (q1, q2, fixed_tip)]
    assert [result.receipt["grade"] for result in results] == ["YES", "YES", "NO"]
    assert len({result.receipt["query_id"] for result in results}) == 3
    for q, result in zip((q1, q2, fixed_tip), results, strict=True):
        assert dispatch.verify(q, result)
    assert not dispatch.verify(q1, results[1])
    assert not dispatch.verify(q1, results[2])
    assert contact.classify(q1) is None
    with pytest.raises(ValueError, match="task"):
        solver.run(fixed_tip, task="six-axis-orientation")
    with pytest.raises(ValueError, match="full-pointing"):
        solver.derive(q1)


def test_signed_ray_normalization_preserves_scale_and_sign():
    q = signed_request((Q(3, 5), Q(4, 5), 0))
    same = signed_request((3, 4, 0))
    opposite = signed_request((-3, -4, 0))
    assert q.task_id("directed-heading") == same.task_id("directed-heading")
    assert q.task_id("directed-heading") != opposite.task_id("directed-heading")
    assert q.task_id("reach") != same.task_id("directed-heading")


@pytest.mark.parametrize(("path", "value"), [
    (("schema",), "wrong-version"),
    (("proof", "limit_height"), ["-1", "99"]),
    (("proof", "wrist_radius"), ["50", "100"]),
    (("proof", "unsquared_residual"), ["9", "9"]),
    (("proof", "wrist_dot_contact"), ["1", "1", "1"]),
    (("proof", "closed_equality"), False),
    (("proof", "unsquared_sign"), "negative-root"),
])
def test_resealed_contact_diagnostics_must_agree(path, value):
    q = boundary.profile(TIP)
    genuine = contact.classify(q)
    assert verify_contact.verify(q, genuine)
    copy = deepcopy(genuine)
    (copy if len(path) == 1 else copy[path[0]])[path[-1]] = value
    copy["sha256"] = digest({k:v for k,v in copy.items() if k != "sha256"})
    assert not verify_contact.verify(q, copy)


def test_transport_requires_both_complete_independent_proofs():
    q = boundary.profile((Q(89, 100), 0, Q(1, 25)))
    target = boundary.profile((Q(89, 100), 0, -Q(1, 25)))
    base = dispatch.Dispatcher("direct").run(q).receipt
    result = symmetry.transport(q, target, base)
    assert verify_transport.verify(q, target, result, base)

    for standing in ({**base, "physical_id":"wrong source"},
                     {**base, "proof":{"tree":base["proof"]["tree"]}},
                     {**base, "method":"other-method"}):
        resealed = {**result, "source_proof":digest(standing["proof"]), "source_receipt":digest(standing)}
        assert not verify_transport.verify(q, target, resealed, standing)
    assert not verify_transport.verify(q, target, {**result, "method":"foreign"}, base)
