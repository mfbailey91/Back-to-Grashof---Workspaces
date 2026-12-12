"""Validate JS analytical poses against the production serial source chain."""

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

probes = json.loads(Path(sys.argv[1]).read_bytes())
if not probes:
    raise ValueError("Expected saved JS pose probes")
template = source_config(Path.cwd()).geometry
max_errors = np.zeros(3)
arms = {}
for row in probes:
    lengths = tuple(row["lengths"])
    if lengths not in arms:
        a, b, c = lengths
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
        arms[lengths] = build_positive_control_arm(geometry)
    arm = arms[lengths]
    q = row["q"]
    result = arm.chain.evaluate(q)
    errors = [
        np.linalg.norm(result.p - row["p"]),
        np.linalg.norm(result.d - row["d"]),
        np.linalg.norm(evaluate_wrist_center(arm, q) - row["W"]),
    ]
    assert max(errors) < 1e-10, (row, errors)
    max_errors = np.maximum(max_errors, errors)
print(f"{len(probes)} poses passed the production source chain. Max Δp, Δd, Δw = {max_errors}.")
