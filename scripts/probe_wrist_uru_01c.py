"""Replay the recovered 01B near-singularity cohort through both inverse charts."""

import argparse
import hashlib
import inspect
import json
from collections import Counter
from dataclasses import replace
from math import cos, hypot, pi, remainder, sin, tau
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_ideal_atlas.arm import primary_lifts
from grashof_workspace.pointing_families.uru_ideal_atlas.model import (
    Angles,
    Lift,
    Query,
    validate_lift,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.wrist import lift_wrist, wrist_lifts

THRESHOLD = 1e-9
REGIMES = ("fold", "exact-pole", "near-pole", "aligned-yaw")


def error(known: Angles, poses: tuple[Lift, ...]) -> float | None:
    return min((max(abs(remainder(a-b, tau)) for a, b in zip(known, pose.angles, strict=True))
                for pose in poses), default=None)


def family_match(query: Query, known: Angles, poses: tuple[Lift, ...]) -> bool:
    for pose in poses:
        if 4 not in pose.free:
            continue
        if all(validate_lift(query, replace(pose, angles=(*pose.angles[:3], q4, pose.angles[4])))
               for q4 in (known[3], -pi/2, 0., pi/2, pi)):
            posed = replace(pose, angles=(*pose.angles[:3], known[3], pose.angles[4]))
            if (matched := error(known, (posed,))) is not None and matched <= THRESHOLD:
                return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    case_path = Path("docs/paper/interactive/pointing_lab/workspace_cases.json")
    records = json.loads(case_path.read_text())["cases"]
    arms = [(str(item["id"]), tuple(item["lengths_decimal"])) for item in records]
    arms.append(("W", ("1", "1", ".25")))
    rng = np.random.default_rng(1201801)
    source_identity = []
    rows = []
    summaries = {name: Counter() for name in REGIMES}
    maxima = {name: {"primary": 0., "wrist": 0.} for name in REGIMES}
    supports_hint = "wrist_pitch" in inspect.signature(primary_lifts).parameters
    for arm, lengths in arms:
        for i in range(64):
            sign = 1 if i % 2 == 0 else -1
            for tag in REGIMES:
                a, b, c, d, e = (float(x) for x in rng.uniform(-pi, pi, 5))
                if tag == "fold":
                    c = sign * (pi - 1e-7)
                elif tag == "exact-pole":
                    e = sign * pi/2
                elif tag == "near-pole":
                    e = sign * (pi/2 - 1e-6)
                else:
                    d = 0. if sign > 0 else pi
                known = a, b, c, d, e
                target = tuple(float(x) for x in fk("A", tuple(map(float, lengths)), known).position)
                query = Query(lengths, target)
                source_identity.append((arm, i, tag, known, target))
                if not validate_lift(query, Lift(known, "source", "recorded")):
                    raise ValueError("The original source pose did not replay.")
                primary = primary_lifts(query, a, c, shoulder=b, wrist_yaw=d)
                wrist = wrist_lifts(query, d, e)
                first, second = error(known, primary), error(known, wrist)
                count = summaries[tag]
                count["trials"] += 1
                for role, value in (("primary", first), ("wrist", second)):
                    if value is None:
                        count[role + "_no_pose"] += 1
                    else:
                        count[role + "_coordinate_discrepancy"] += int(value > THRESHOLD)
                        maxima[tag][role] = max(maxima[tag][role], value)
                primary_family = None
                wrist_family = None
                if tag == "exact-pole":
                    families = primary
                    if supports_hint:
                        families = primary_lifts(query, a, c, shoulder=b, wrist_yaw=d, wrist_pitch=e)
                    primary_family = family_match(query, known, families)
                    wrist_family = family_match(query, known, lift_wrist(query, 5, e))
                    count["primary_exact_family"] += int(primary_family)
                    count["wrist_exact_family"] += int(wrist_family)
                rows.append({
                    "arm": arm, "index": i, "regime": tag, "lengths": lengths, "target": target,
                    "angles": known, "primary_coordinate_error": first, "wrist_coordinate_error": second,
                    "primary_exact_family": primary_family, "wrist_exact_family": wrist_family,
                    "shoulder_diagonal_over_scale": hypot(query.a + query.b*cos(c), query.b*sin(c)),
                    "wrist_horizontal_over_scale": 0. if tag == "exact-pole" else abs(query.c*cos(e)),
                })
    encoded = json.dumps(source_identity, separators=(",", ":")).encode()
    result = {
        "generator": f"NumPy {np.__version__} PCG64", "seed": 1201801,
        "query_sha256": hashlib.sha256(encoded).hexdigest(),
        "coordinate_threshold_rad": THRESHOLD, "explicit_source_pole_hint": supports_hint,
        "archived_primary_discrepancies": {"fold": 60, "exact-pole": 57, "near-pole": 225},
        "summaries": {tag: dict(summaries[tag], max_coordinate_error=maxima[tag]) for tag in REGIMES},
        "rows": rows,
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
