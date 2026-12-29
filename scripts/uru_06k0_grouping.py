#!/usr/bin/env python3
"""Produce and re-open the 06K.0 regrouping and negative-reuse evidence."""

import argparse
from fractions import Fraction as Q
from math import atan2, degrees
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families import source
from grashof_workspace.pointing_families.lwr06k import grouping as g
from grashof_workspace.pointing_families.lwr06k import mdh, model
from grashof_workspace.pointing_families.uru_02g2 import records

SCHEMA = "pointing.06k0.regrouping.v1"
FIXTURES = (
    ("home", (0, 0, 0, 0, 0, 0, 0)),
    ("bend-positive", (0, 0, 0, 1, 0, 0, 0)),
    ("bend-negative", (0, 0, 0, -1, 0, 0, 0)),
    ("compound", ("1/3", "-2/7", "3/5", "4/5", "-1/7", "2/5", "-5/9")),
    ("opposite-handed", ("-1/3", "2/7", "-3/5", "-4/5", "1/7", "-2/5", "5/9")),
    ("elbow-axes-coincident", ("3/5", "1/5", "2/7", 0, "7/11", "-3/5", "1/3")),
)


def vector(value):
    return list(map(str, value))


def proof_for_exact_state(label, parameters):
    params = tuple(map(Q, parameters))
    trig = tuple(map(g.tan_half, params))
    configuration = g.exact_chain(trig)
    if not g.grounding_witness(trig):
        raise ValueError("grounded frame change disagrees with independent exact assembly")
    groups = {}
    probe = (Q(19), Q(-11), Q(7))
    for name in g.GROUPS:
        layout = g.regroup(configuration, name)
        flat = tuple(line.index for group in layout for line in group)
        if flat != (2, 3, 4, 5, 6):
            raise ValueError("regrouping changes the ordered effective motors")
        for group in layout:
            for line in group:
                origin = configuration.joints[line.index-1]
                angle = trig[line.index-1]
                if (line.positive_axis, line.moment, line.stops_deg, line.rotate_point(probe, angle)) != (
                    origin.positive_axis, origin.moment, origin.stops_deg, origin.rotate_point(probe, angle),
                ):
                    raise ValueError("a regrouping changed physical line motion or limits")
        groups[name] = {"indices": [[line.index for line in group] for group in layout],
                        "centers_mm": [vector(group[0].origin) for group in layout],
                        "axes": [[vector(line.positive_axis) for line in group] for group in layout]}
    # The exact states above use canonical principal tangent-half angles in
    # [-90, 90] and hence have literal lifts inside all seven physical stops.
    degrees_lift = [degrees(atan2(float(sine), float(cosine))) for sine, cosine in trig]
    if not mdh.legal(degrees_lift):
        raise ValueError("the numerical fixture lift leaves its physical interval")
    numerical = mdh.forward(degrees_lift)
    expected_points = [configuration.elbow, configuration.wrist, configuration.tip]
    points = [numerical.elbow, numerical.wrist, numerical.tip]
    expected_origins = [j.origin for j in configuration.joints]
    expected_axes = [j.positive_axis for j in configuration.joints]
    point_gap = float(np.linalg.norm(np.asarray(expected_points,dtype=float)-points, axis=1).max())
    origin_gap = float(np.linalg.norm(np.asarray(expected_origins,dtype=float)-numerical.joint_origins, axis=1).max())
    axis_gap = float(np.linalg.norm(np.asarray(expected_axes,dtype=float)-numerical.joint_axes, axis=1).max())
    direction_gap = float(np.linalg.norm(np.asarray(configuration.direction,dtype=float)-numerical.direction))
    if max(point_gap, origin_gap) > 1e-8 or max(axis_gap, direction_gap) > 1e-10:
        raise ValueError("exact geometry fixture and separately built MDH disagree")
    return {
        "name": label, "canonical_half_angle_tangents": vector(params), "q_deg_diagnostic": degrees_lift,
        "elbow_mm": vector(configuration.elbow), "wrist_mm": vector(configuration.wrist),
        "tip_mm": vector(configuration.tip), "direction": vector(configuration.direction),
        "same_axis_point_action_checked": True, "grounding_rigid_map_checked": True,
        "j3_j5_dot": str(g.dot(configuration.joints[2].positive_axis, configuration.joints[4].positive_axis)),
        "groups": groups, "mdh_checks": {"points_mm":point_gap,"joint_origins_mm":origin_gap,
                                         "unit_axes_chord":axis_gap,"tool_direction_chord":direction_gap},
    }


def negative_family_a():
    exact = g.nominal_home_columns()
    frame = np.array(((0,0,-1),(0,1,0),(1,0,0)), dtype=float)
    family_a = source.fk("A", (400.,390.,118.), (0.,)*5)
    family_jacobian = source.task_jacobian(family_a)
    kuka_home = mdh.forward((0.,)*7)
    kuka_bend = mdh.forward((0.,0.,0.,90.,0.,0.,0.))
    kuka_column = kuka_home.jacobian()[:,2]
    aligned_family_column = np.concatenate((frame@family_jacobian[:3,1], frame@family_jacobian[3:,1]))
    family_elbow = frame@np.cross(family_a.axes[1], family_a.centers[1]-family_a.axis_points[1])
    if (not np.allclose(frame@family_a.position, kuka_home.tip, rtol=0, atol=1e-12)
            or not np.allclose(frame@family_a.direction, kuka_home.direction, rtol=0, atol=1e-12)
            or not np.allclose(aligned_family_column, (908.,0.,0.,1.,0.,0.), rtol=0, atol=1e-12)
            or not np.allclose(kuka_column, np.zeros(6), rtol=0, atol=1e-12)
            or not np.allclose(family_elbow, (400.,0.,0.), rtol=0, atol=1e-12)
            or not np.allclose(kuka_bend.jacobian()[:,2], (0.,508.,0.,0.,1.,0.), rtol=0, atol=1e-12)):
        raise ValueError("the independently computed Family A incompatibility did not replay")
    return {
        "same_home_tip_and_direction_after_rotation": True,
        "family_a_model": "five effective motors with ordinary calibrated A geometry",
        "aligned_analytic_columns": {key: (list(map(vector, v)) if len(v)==2 else vector(v))
                                     if isinstance(v, tuple) else str(v) for key,v in exact.items()},
        "actual_family_a_aligned_second_column": aligned_family_column.tolist(),
        "actual_kuka_grounded_second_column": kuka_column.tolist(),
        "actual_kuka_j3_at_positive_right_elbow_bend": kuka_bend.jacobian()[:,2].tolist(),
        "decision": "REJECT_REUSE",
        "scope": "Rigid alignment with unchanged effective motor index and either motor sign.",
    }


def evidence():
    if model.STOPS_DEG != g.SIGNED_STOPS or model.LENGTHS_MM != (400,390):
        raise ValueError("independent grouping model disagrees with admitted joint input")
    fixtures = [proof_for_exact_state(label, parameters) for label, parameters in FIXTURES]
    suffix = (-37, 71, 61, -83, 43, 170)
    prefix = [str(g.grounded_lift(q, suffix)[0]) for q in (0, 37, -170, 170)]
    return records.sealed({
        "schema": SCHEMA, "stage": "06K.0", "physical_id": model.physical_id(), "decision": "ACCEPT",
        "proof": {
            "relocation": "v x (p + t v) = v x p. A rotation about the same signed line has the same point action.",
            "indexed_centers": {"S": [2,3], "E": [3,4,5], "W": [5,6,7]},
            "group_layouts": {k: [list(group) for group in value] for k, value in g.GROUPS.items()},
            "upper_translation": "E-S = a e, where e is the positive J3 axis.",
            "forearm_translation": "W-E = b f, where f is the positive J5 axis.",
            "spherical_scope": "Three concurrent ordered axes. Coincident axes and restricted motor domains remain.",
            "unreduced_grounded_groups": [[2, 3], [4], [5, 6, 7]],
            "task_roll_quotient": "J7 passes through W, the inline TCP and the marked axis. Its task column vanishes.",
            "legal_j7_lift_deg": 0,
            "ground_frame": "World p = origin + B Rz(q1) p0. World d = B Rz(q1) d0.",
            "ground_frame_scope": "For every exact legal q1, the first MDH transform inserts only rotation about Z.",
            "signed_prefix_lifts_deg": prefix,
            "physical_suffix_lift_deg": list(suffix),
        },
        "exact_fixtures_and_numeric_mdh_corroboration": fixtures,
        "family_a_negative_control": negative_family_a(),
        "workspace_claims": [],
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build","verify"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = evidence()
    if args.action == "build":
        with args.output.open("xb") as stream:
            stream.write(records.encoded(result))
    elif args.output.read_bytes() != records.encoded(result):
        raise ValueError("independent regrouping evidence changed on readback")
    print(f'{args.action}: 4 equivalent ordered groupings, 6 exact fixtures, Family A reuse rejected.')


if __name__ == "__main__":
    main()
