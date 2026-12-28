"""Checked parameter corners, directed uncertainty and normalized scale."""
from copy import deepcopy
from fractions import Fraction

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f4 import parameters


def test_mixed_does_not_depend_on_producer_during_readback(monkeypatch):
    proof = parameters.parameter_tile([13, 14], ["6/25", "1/4"], True)
    assert proof["status"] == "MIXED"
    assert set(proof["corners"]) == {"empty", "nonempty"}

    def unreachable(*args, **kwargs):
        raise AssertionError("re-running the parameter solver is not a proof reader")

    monkeypatch.setattr(parameters, "parameter_tile", unreachable)
    assert parameters.verify_parameter_tile(proof)


def test_scaled_corner_receipts_stay_physical():
    tile = parameters.parameter_tile([14, 15], ["51/200", "53/200"], True)
    scaled = parameters.parameter_tile([14, 15], ["51/200", "53/200"], True, scale="3/2")
    assert tile["status"] == scaled["status"] == "MIXED"
    assert parameters.verify_parameter_tile(scaled)
    for name in tile["corners"]:
        small, large = tile["corners"][name], scaled["corners"][name]
        for axes in ("p", "abc"):
            assert [Fraction(x) * Fraction(3, 2) for x in small["request"][axes]] == [
                Fraction(y) for y in large["request"][axes]
            ]
        assert small["proof_id"] != large["proof_id"]


def test_threshold_singleton_is_open_and_old_packet_is_readable():
    alpha = Fraction(14)
    threshold = sum(parameters._limits(alpha)) / 2
    tile = parameters.parameter_tile([alpha, alpha], [threshold, threshold], True)
    assert tile["status"] == "OPEN" and tile["unresolved"] and not tile["corners"]
    assert parameters.verify_parameter_tile(tile)
    old = parameters._historical_tile([13, 14], ["6/25", "1/4"], True)
    assert old["status"] == "OPEN" and parameters.verify_parameter_tile(old)


def test_resealed_mixed_mutations_are_rejected():
    tile = parameters.parameter_tile([13, 14], ["6/25", "1/4"], True)
    unrelated = parameters.parameter_tile([14, 15], ["1/4", "13/50"], True)
    assert parameters.verify_parameter_tile(unrelated)
    mutations = {}
    wrong_corner = deepcopy(tile)
    wrong_corner["corners"]["empty"]["yaw"] = "12"
    mutations["out-of-box yaw"] = wrong_corner
    wrong_tip = deepcopy(tile)
    wrong_tip["corners"]["nonempty"]["request"]["p"] = ["100", "0", "0"]
    mutations["nonempty tip changed"] = wrong_tip
    wrong_sign = deepcopy(tile)
    wrong_sign["second_elbow"] = False
    mutations["single elbow flag"] = wrong_sign
    wrong_id = deepcopy(tile)
    wrong_id["corners"]["nonempty"]["proof_id"] = "0" * 64
    mutations["corner proof ID"] = wrong_id
    repeated = deepcopy(tile)
    repeated["corners"]["nonempty"] = repeated["corners"]["empty"]
    mutations["two empty proofs"] = repeated
    transplanted = deepcopy(tile)
    transplanted["corners"]["nonempty"] = unrelated["corners"]["nonempty"]
    mutations["unrelated valid proof"] = transplanted
    for label, record in mutations.items():
        record["sha256"] = digest({k: v for k, v in record.items() if k != "sha256"})
        assert not parameters.verify_parameter_tile(record), label


def test_a_different_legal_tip_at_a_verified_corner_reopens():
    tile = parameters.parameter_tile([13, 14], ["6/25", "1/4"], True)
    inside = tile["corners"]["nonempty"]
    inside["request"]["p"] = ["517/500", "0", "0"]
    inside["proof"] = parameters.spatial.evaluate(parameters._physical(inside["request"]))
    assert inside["proof"]["status"] == "YES"
    inside["proof_id"] = digest(inside["proof"])
    tile["sha256"] = digest({k:v for k,v in tile.items() if k != "sha256"})
    assert parameters.verify_parameter_tile(tile)


def test_axial_annotation_has_independent_profile_and_cube_proofs():
    request = parameters._request(Fraction(14), Fraction(1, 4), True, Fraction(1),
                                  (Fraction(517, 500), 0, 0))
    problem = parameters.physical_input(request)
    profile = parameters.spatial.profile_theorem(problem)
    cube = parameters.spatial.cube(problem, "1/10000")
    axial = parameters.axial_endpoint_bounds(problem, profile)
    view = {"request":request, "cube":cube, "profile":profile, "axial":axial}
    assert parameters.verify_region_annotation(view)
    assert sorted(map(Fraction, axial["positive_left"])) == list(map(Fraction, axial["positive_left"]))
    assert Fraction(axial["positive_left"][1]) < Fraction(517, 500) < Fraction(axial["positive_right"][0])
    altered = deepcopy(view)
    altered["axial"]["positive_left"][1] = "1"
    assert not parameters.verify_region_annotation(altered)
