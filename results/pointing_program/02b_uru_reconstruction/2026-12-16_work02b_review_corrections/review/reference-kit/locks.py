"""Run from the 02B worktree with PYTHONPATH=src python -B /path/to/sphere_checks_02b.py."""
import itertools
import json
import numpy as np

from grashof_workspace.pointing_families.limited_a_inverse import direction
from grashof_workspace.pointing_families.limited_a_position import (
    FiveStopFullPointingExclusion, position, radial_shell
)
from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.source import fk


def profile(intervals):
    return LimitProfile.from_degrees(name="review", family="A", intervals=intervals)


def cardinal_locks(lengths):
    """Each rotation maps axes to signed axes, so the decimal targets are exact."""
    no, checked = 0, 0
    first = None
    for angles in itertools.product([0, 90, -90, 180], repeat=5):
        checked += 1
        stops = profile([[v, v] for v in angles])
        pose = fk("A", lengths, np.deg2rad(angles))
        p = np.round(pose.position, 10)
        d = np.round(pose.direction, 10)
        r = position(lengths, p, stops)
        if r.decision == "NO":
            no += 1
            if first is None:
                first = dict(angles=angles, target=p.tolist(), heading=d.tolist(),
                             position=r.decision, status=r.proof_status, reason=r.method,
                             inverse=direction(lengths,p,d,stops).decision)
    return dict(checked=checked, false_no=no, first=first)


five = profile([[-60, 60], [-135, 120], [15, 145], [-165, 165], [-165, 165]])
lengths = (1., 1., .25)
x = (-1., 0., 0.)
proof = FiveStopFullPointingExclusion.from_profile(lengths, five).excluded_direction(x)
inverse = direction(lengths, x, proof.direction, five)
shell = radial_shell((1., 1., 1.5), profile([None]*4+[[0, 0]]))
print(json.dumps(dict(
    case03=cardinal_locks((1.4,1.1,.5)),
    W=cardinal_locks(lengths),
    negative_sheet=dict(position=x, reported_missing=proof.direction, actual=inverse.decision,
        witness_degrees=(np.rad2deg(inverse.witness.source_angles).tolist() if inverse.witness else None)),
    long_tool_shell=shell.intervals
),indent=2))
