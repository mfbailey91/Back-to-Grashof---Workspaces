"""Independently verify the browser's complete frame ledger using the Python oracle."""

import json
import math
import sys
from pathlib import Path

from grashof_workspace.fourbar_poses import solve_planar_2r
from grashof_workspace.parameter_atlas.planar import classify_planar


def check(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1080
    max_error = 0.0
    for i, row in enumerate(rows):
        assert row["index"] == i and abs(row["time"] - i / 30) < 1e-12
        l1, l2, l3 = row["lengths"]
        r, phi = row["radius"], row["heading"]
        point = classify_planar(l1, l2, l3, r)
        assert point.terminal_coverage == row["point"]["coverage"]
        assert point.grashof_class == row["point"]["grashof"]
        assert point.assembly_class == row["point"]["assembly"]
        assert math.dist(point.normalized, row["point"]["x"]) < 1e-12
        assert math.dist(point.contrasts, row["point"]["uvw"]) < 1e-12
        joints = row["pose"]["joints"]
        assert joints[0] == [0, 0] and joints[-1] == [r, 0]
        wrist = (r - l3 * math.cos(phi), -l3 * math.sin(phi))
        solved = solve_planar_2r(wrist, l1, l2, tol=point.tol * point.perimeter)
        assert solved is not None
        # The two implementations form the singular cosine in different order.
        tolerance = 6e-8
        max_error = max(max_error, math.dist(solved[0], joints[1]))
        assert math.dist(solved[0], joints[1]) <= tolerance
        assert math.dist(wrist, joints[2]) < 1e-12
        assert (
            max(
                abs(math.dist(a, b) - length)
                for a, b, length in zip(joints[:-1], joints[1:], (l1, l2, l3), strict=True)
            )
            < 1e-12
        )
    print(f"{len(rows)} frames independently verified; max elbow discrepancy {max_error:.3g} m")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
