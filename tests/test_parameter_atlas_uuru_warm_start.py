"""PA-04 selection and target correction fixtures without benchmark jobs."""

import json
from copy import deepcopy
from dataclasses import replace
from math import pi, tau
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from grashof_workspace.parameter_atlas import uuru
from grashof_workspace.parameter_atlas import uuru_warm_start as warm
from grashof_workspace.spatial_fourbar_solver.continuation import (
    SeedStatus,
    SF4ContinuationSettings,
)


@pytest.fixture
def cases():
    parent = next(item for item in uuru.parent_designs() if item.split == "train")
    capsule = uuru.generate(parent, 0, uuru.source_config(Path.cwd()))
    target = warm.Case.from_capsule("target", capsule)
    peer = replace(target, case_id="peer", query=replace(target.query, parent_group="fixture-peer"))
    return target, peer


def select(target, donors, *, distance=1.0, deadline=None):
    return warm.propose(
        target,
        tuple(donors),
        SF4ContinuationSettings(),
        maximum_distance=distance,
        deadline=monotonic() + 5 if deadline is None else deadline,
    )


def test_identity_transfer_is_the_existing_source_witness_and_ties_by_id(cases):
    target, peer = cases
    peers = tuple(warm.Donor(replace(peer, case_id=name), (tau,) * 7, True) for name in ("z", "a"))
    result = select(target, peers)
    assert result.donor_id == "a"
    assert result.disposition == "identity_transfer"
    assert result.seed == pytest.approx(target.witness, abs=1e-12)
    assert result.correction_attempts == 1
    assert 0 < result.remaining_seconds <= 5


def test_ineligible_donors_and_seams_fall_back(cases):
    target, peer = cases
    mismatched = replace(peer, query=replace(peer.query, chart_id="independent-chart"))
    invalid = (warm.Donor(mismatched, peer.witness, True), warm.Donor(peer, peer.witness, False))
    assert select(target, invalid).disposition == "no_compatible_neighbor"
    far = replace(peer, query=replace(peer.query, lambda_rad=peer.query.lambda_rad + 0.2))
    assert select(target, [warm.Donor(far, peer.witness, True)], distance=0).disposition == (
        "no_compatible_neighbor"
    )
    seam = warm.Donor(peer, (pi, *peer.witness[1:]), True)
    result = select(target, [seam])
    assert result.disposition == "transfer_rejected"
    assert result.seed == target.witness
    assert result.correction_attempts == 0


def test_failed_projection_source_and_component_checks_preserve_the_fallback(cases, monkeypatch):
    target, peer = cases
    donor = warm.Donor(peer, peer.witness, True)
    monkeypatch.setattr(
        warm,
        "correct_arbitrary_seed",
        lambda *_: SimpleNamespace(status=SeedStatus.CORRECTOR_FAILED),
    )
    result = select(target, [donor])
    assert result.disposition == "correction_rejected" and result.seed == target.witness
    monkeypatch.undo()
    inconsistent = replace(target, query=replace(target.query, target_m=(8.0, 8.0, 8.0)))
    with pytest.raises(ValueError, match="failed standalone or source admission"):
        select(inconsistent, [donor])
    with monkeypatch.context() as stub:
        stub.setattr(
            warm,
            "correct_arbitrary_seed",
            lambda *_: SimpleNamespace(
                status=SeedStatus.ACCEPTED, coordinates=(0.001, *target.witness[1:])
            ),
        )
        result = select(target, [donor])
        assert result.disposition == "source_verification_failed" and result.seed == target.witness
    monkeypatch.setattr(warm, "physical_state_distance", lambda *_: SimpleNamespace(maximum=1.0))
    result = select(target, [donor])
    assert result.disposition == "unresolved_component_correspondence"
    assert result.seed == target.witness


def test_expired_budget_never_proposes_a_fallback(cases):
    target, peer = cases
    result = select(target, [warm.Donor(peer, peer.witness, True)], deadline=monotonic() - 1)
    assert result.disposition == "time_budget_exhausted"
    assert result.seed is None and result.correction_attempts == 0


@pytest.mark.parametrize("offset", [1e-9, tau])
def test_capsule_cannot_substitute_a_different_source_anchor(offset):
    parent = next(item for item in uuru.parent_designs() if item.split == "train")
    capsule = uuru.generate(parent, 0, uuru.source_config(Path.cwd()))
    capsule["standalone_witness"] = [offset, 0, 0, 0, 0, 0, 0]
    with pytest.raises(ValueError, match="nominated zero anchor"):
        warm.Case.from_capsule("target", capsule)


def test_returned_fallback_and_identity_seed_are_independently_admitted(cases):
    target, peer = cases
    for donors in ((), (warm.Donor(peer, peer.witness, True),)):
        seed = select(target, donors).seed
        assert seed == target.witness
        settings = SF4ContinuationSettings()
        admission, _ = warm._audit_witness(
            warm.FastLoopProblem(target.geometry),
            warm.IndependentBodyProblem(target.geometry),
            np.asarray(seed),
            settings,
        )
        assert admission["passed"] and warm._source_passes(target, seed)


@pytest.fixture
def archived_capsule():
    return load_archived_capsule("pa04_archived_capsule.json")


def load_archived_capsule(name):
    path = Path(__file__).with_name("fixtures") / name
    return json.loads(path.read_bytes())


@pytest.mark.parametrize(
    "fixture_name", ["pa04_archived_capsule.json", "pa04_archived_capsule_second.json"]
)
def test_capsule_admits_recorded_linux_adapter_roundoff(fixture_name, monkeypatch):
    archived_capsule = load_archived_capsule(fixture_name)
    capsule = archived_capsule["producer_capsule"]
    regenerated = deepcopy(capsule["standalone"]["geometry"])
    for difference in archived_capsule["linux_geometry_differences"]:
        parts = difference["path"].strip("/").split("/")
        container = regenerated
        for part in parts[:-1]:
            container = container[int(part) if isinstance(container, list) else part]
        index = int(parts[-1])
        assert container[index] == difference["recorded"]
        container[index] = difference["recomputed"]
    geometry = warm.SpatialFourBarGeometry.from_json_dict(regenerated)
    recorded_hash = capsule["standalone"]["geometry_sha256"]
    assert geometry.geometry_sha256 == archived_capsule["linux_geometry_sha256"] != recorded_hash

    adapt = warm.adapt_source_uuru_problem

    def linux_adapter(*args, **kwargs):
        control = adapt(*args, **kwargs)
        return replace(control, assembly=replace(control.assembly, geometry=geometry))

    monkeypatch.setattr(warm, "adapt_source_uuru_problem", linux_adapter)
    case = warm.Case.from_capsule(archived_capsule["case_id"], capsule)
    assert case.geometry.geometry_sha256 == recorded_hash


def test_capsule_rejects_material_frame_change_even_with_valid_hash(archived_capsule):
    capsule = archived_capsule["producer_capsule"]
    stored = capsule["standalone"]
    geometry = warm.SpatialFourBarGeometry.from_json_dict(stored["geometry"])
    # A common gauge rotation about the elbow axis preserves this zero assembly.
    # Its recorded frame still has to correspond to the prescribed source frame.
    elbow = geometry.joints[2]
    gauge = Rotation.from_rotvec([0, 0, 1e-4]).as_matrix()

    def rotated(attachment):
        return replace(
            attachment,
            rotation=tuple(tuple(row) for row in np.asarray(attachment.rotation) @ gauge),
        )

    changed = replace(
        elbow, attachment_a=rotated(elbow.attachment_a), attachment_b=rotated(elbow.attachment_b)
    )
    geometry = replace(geometry, joints=(*geometry.joints[:2], changed, geometry.joints[3]))
    stored["geometry"] = geometry.to_json_dict()
    stored["geometry_sha256"] = geometry.geometry_sha256
    with pytest.raises(ValueError, match="Standalone geometry does not match"):
        warm.Case.from_capsule(archived_capsule["case_id"], capsule)


@pytest.mark.parametrize(
    "field",
    [
        "source_joint_role_sequence",
        "ordered_joint_source_map",
        "designated_axis_source_map",
    ],
)
def test_capsule_rejects_changed_source_convention(archived_capsule, field):
    capsule = archived_capsule["producer_capsule"]
    capsule["standalone"][field].reverse()
    with pytest.raises(ValueError, match="Standalone conventions do not match"):
        warm.Case.from_capsule(archived_capsule["case_id"], capsule)


def test_capsule_keeps_exact_archived_geometry_hash(archived_capsule):
    capsule = archived_capsule["producer_capsule"]
    rotation = capsule["standalone"]["geometry"]["joints"][0]["attachment_b"]["rotation"]
    rotation[0][0] += 1e-16
    with pytest.raises(ValueError, match="geometry or witness identity changed"):
        warm.Case.from_capsule(archived_capsule["case_id"], capsule)


def test_capsule_rejects_different_coordinate_map(archived_capsule):
    capsule = archived_capsule["producer_capsule"]
    capsule["standalone"]["coordinate_map"] = "changed"
    with pytest.raises(ValueError, match="nominated zero anchor"):
        warm.Case.from_capsule(archived_capsule["case_id"], capsule)


@pytest.mark.parametrize("change", ["reference_length", "designated_axis", "ground"])
def test_capsule_rejects_rehashed_scale_or_role(archived_capsule, change):
    capsule = archived_capsule["producer_capsule"]
    stored = capsule["standalone"]
    geometry = warm.SpatialFourBarGeometry.from_json_dict(stored["geometry"])
    if change == "reference_length":
        scale = 1.001

        def scaled(attachment):
            return replace(attachment, translation=tuple(scale * x for x in attachment.translation))

        geometry = replace(
            geometry,
            reference_length=scale * geometry.reference_length,
            joints=tuple(
                replace(
                    joint,
                    attachment_a=scaled(joint.attachment_a),
                    attachment_b=scaled(joint.attachment_b),
                )
                for joint in geometry.joints
            ),
        )
    elif change == "ground":
        ground = next(
            body.body_id for body in geometry.bodies if body.body_id != geometry.ground_body_id
        )
        geometry = replace(geometry, ground_body_id=ground)
    else:
        axis_a, axis_b = geometry.designated_axes
        geometry = replace(geometry, designated_axes=(replace(axis_a, sign=-axis_a.sign), axis_b))
    stored["geometry"] = geometry.to_json_dict()
    stored["geometry_sha256"] = geometry.geometry_sha256
    with pytest.raises(ValueError, match="Standalone geometry does not match"):
        warm.Case.from_capsule(archived_capsule["case_id"], capsule)
