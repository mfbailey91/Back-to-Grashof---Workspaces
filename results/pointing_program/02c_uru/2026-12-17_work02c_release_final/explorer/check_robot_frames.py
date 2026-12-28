"""Compare displayed facsimile frames with the independent source-chain implementation."""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

from grashof_workspace.parameter_atlas.uuru import source_config
from grashof_workspace.spatial_experiments.l5_reconstruction.positive_control import (
    build_positive_control_arm,
    evaluate_wrist_center,
)
from grashof_workspace.spatial_experiments.rotations import rotation_about_axis


def verify(path: Path) -> None:
    probes = json.loads(path.read_bytes())
    if not probes:
        raise ValueError("Expected saved robot frame probes")
    template = source_config(Path.cwd()).geometry
    tolerance = 2e-12
    worst = {}

    def compare(name, actual, expected):
        error = float(np.linalg.norm(np.asarray(actual) - expected))
        if not error <= tolerance:
            raise AssertionError((row["id"], name, error, tolerance))
        worst[name] = max(worst.get(name, 0.0), error)

    for row in probes:
        a, b, c = row["lengths"]
        q = row["q"]
        geometry = replace(
            template,
            L1=a,
            L2=b,
            tool_offset=c,
            r_min=abs(a - b),
            r_max=a + b,
            home_wrist_center=(a + b, 0.0, 0.0),
            home_tool_point=(a + b + c, 0.0, 0.0),
        )
        arm = build_positive_control_arm(geometry)
        chain = arm.chain
        actual = chain.evaluate(q)
        compare("tool position", row["p"], actual.p)
        compare("tool direction", row["d"], actual.d)
        compare("wrist position", row["W"], evaluate_wrist_center(arm, q))
        compare("elbow position", row["E"], actual.axes[2].r_array)
        rotation = np.eye(3)
        for i, (joint, bearing, axis, home) in enumerate(
            zip(row["joints"], row["bearings"], actual.axes, chain.home_axes, strict=True)
        ):
            compare("true axis point", joint["anchor"], axis.r_array)
            compare("true axis direction", joint["axis"], axis.w_array)
            compare("upstream frame", np.asarray(joint["upstreamBasis"]).T, rotation)
            rotation = rotation @ rotation_about_axis(home.w_array, q[i])
            compare("moving body frame", np.asarray(joint["basis"]).T, rotation)
            for cap in bearing["centers"]:
                compare("bearing cap on true axis", np.cross(np.asarray(cap) - axis.r_array, axis.w_array), np.zeros(3))
        compare("tool orientation", rotation @ chain.R0_array, actual.R)
    print(f"{len(probes)} facsimile poses matched production at {tolerance:g} in physical units and unit-vector/matrix norm.")
    for name, maximum in worst.items():
        print(f"  Max {name} residual {maximum:.3g}")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
