"""Exact trim topology and independently evaluated Arm 02 boundary curves."""

import json
from copy import deepcopy
from fractions import Fraction
from math import asin, atan2, degrees, dist, sqrt

import pytest

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g5 import patches
from grashof_workspace.pointing_families.uru_02h.brep import arm02


def pilot():
    return arm02.physical_card()


def build():
    return arm02.build(pilot())


def test_closed_arm_incidence_and_collapsed_poles():
    model = build()
    assert len(model["faces"]) == 12
    assert len(model["edges"]) == 28
    assert len(model["vertices"]) == 18
    assert len(model["supports"]) == 12
    assert model["shells"][0]["euler"] == 2
    assert sorted(len(face["loops"][0]) for face in model["faces"] if face["id"] in ("inner", "outer")) == [8, 10]
    assert [v["id"] for v in model["vertices"] if v["event"]["kind"] == "pole"] == ["pole-n", "pole-p"]
    assert {row["dimension"] for row in model["strata"]} == {0}
    assert all(edge["vertices"][0] != edge["vertices"][1] for edge in model["edges"])
    audit = arm02.reopen(json.loads(records.encoded(model)), pilot())
    assert audit["trim_identities"] == 28
    assert audit["directed_uses"] == 56
    assert audit["endpoint_checks"] == 56
    assert Fraction(audit["pole_links"]["squared_radius_monotonic_margin"]) > 0


def test_face_pcurves_agree_with_global_curve():
    model = build()
    for face in model["faces"]:
        for coedge in face["loops"][0]:
            edge_id = coedge["edge"]
            for t in (0, 0.125, 0.5, 0.875, 1):
                uv = arm02.pcurve_point(model, face["id"], edge_id, t)
                assert dist(arm02.edge_point(model, edge_id, t),
                            arm02.face_point(model, face["id"], uv)) < 5e-13


def test_signed_outer_pole_joins_have_one_vertex_and_proved_limit():
    model = build()
    _, b, c = (1.6, 1.2, 0.2)
    expected = 170 - degrees(asin(sqrt(1.6 * c / (b * 2.6))))
    for sign in ("n", "p"):
        for side in ("n", "p"):
            edge = f"outer-middle-{sign}-{side}"
            assert arm02.edge_point(model, edge, 0) == (0.0, 0.0, 2.6 if sign == "p" else -2.6)
            x, y, _ = arm02.edge_point(model, edge, 1e-6)
            assert abs(degrees(atan2(abs(y), x)) - expected) < 1e-8


def test_recorded_face_orientations_agree_with_independent_one_sided_checks():
    model = build()
    profile = patches.bind(pilot())
    delta = 1e-5
    for face in model["faces"]:
        name = face["id"]
        u, v = map(float, map(Fraction, face["witness_uv"]))
        origin = arm02.face_point(model, name, (u, v))
        up = arm02.face_point(model, name, (u+delta, v))
        vp = arm02.face_point(model, name, (u, v+delta))
        a = [p-q for p, q in zip(up, origin, strict=True)]
        b = [p-q for p, q in zip(vp, origin, strict=True)]
        normal = [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
        step = face["orientation"]*delta/sqrt(sum(d*d for d in normal))
        for side, grade in ((1, "NO"), (-1, "YES")):
            p = tuple(Fraction(str(o+side*step*n)) for o, n in zip(origin, normal, strict=True))
            assert patches.classify(profile, p, reader=True) == grade


@pytest.mark.parametrize("mutation", ("flip", "pcurve", "missing", "reflect", "contact", "hidden"))
def test_mutations_rejected_after_resealing(mutation):
    original = build()
    altered = deepcopy(original)
    if mutation == "flip":
        altered["faces"][0]["loops"][0][0]["direction"] *= -1
    elif mutation == "pcurve":
        altered["faces"][0]["loops"][0][0]["pcurve"]["kind"] = "not-the-incidence-map"
    elif mutation == "missing":
        altered["edges"].pop()
    elif mutation == "reflect":
        altered["supports"][2]["z_sign"] *= -1
    elif mutation == "contact":
        altered["strata"].pop()
    else:
        hidden = deepcopy(altered["faces"][0])
        hidden["id"] = "unexposed"
        altered["faces"].append(hidden)
    packet = records.sealed(altered)
    with pytest.raises(ValueError):
        arm02.reopen(records.unseal(packet), pilot())


def test_mechanism_order_and_stops_cannot_be_rebound():
    physical = pilot()
    physical["abc"][:2] = reversed(physical["abc"][:2])
    with pytest.raises(ValueError):
        arm02.build(physical)
