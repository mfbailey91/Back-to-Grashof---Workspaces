"""Read-only probes for the 16 December 2026 Work 01A–05 review.

Run from the implementation worktree with the project's Python and Node on PATH.
    python -B /path/to/review_pointing_01a_05.py
An optional argument supplies the worktree root. Exit 1 means a discrepancy was
observed. Run on the uncommitted implementation or a descendant containing it.
This is an independent diagnostic. It launches no browsers or research campaigns.
"""

import itertools
import json
import math
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(root / "src"))

from grashof_workspace.parameter_atlas.planar import classify_planar
from grashof_workspace.pointing_families import (
    b_atlas as b,
    c_sections as c,
    limited_a as a,
    limited_a_inverse as ai,
    limited_b as lb,
    limited_c as lc,
    planar_slice as ps,
)
from grashof_workspace.pointing_families.limits import (
    LiftedInterval,
    LiftedIntervalSet,
    LimitProfile,
    PhysicalJointLimit,
    Unrestricted,
)
from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_program import PointingExperimentRecord, PointingLimitRecord

results = root / "results/pointing_program"
lab = root / "docs/paper/interactive/pointing_lab"
checks = []


def check(name, passed, detail):
    checks.append(bool(passed))
    print("PASS" if passed else "FAIL", name, "|", detail)


def profile(family, first):
    domains = [first] + [Unrestricted() for _ in range(4)]
    joints = tuple(PhysicalJointLimit(f"q{i}", i, d) for i, d in enumerate(domains, 1))
    return LimitProfile("review-" + family, family, joints)


def rejected(fn):
    try:
        fn()
    except (ValueError, TypeError, KeyError):
        return True
    return False


# Node calls production math and mimics the lab's Cartesian conversion and copy.
js = r"""
const m=require('./pointing_math.js'), b=require('./families_b_atlas_exact.js');
const rot=[2*Math.cos(Math.PI/2),2*Math.sin(Math.PI/2),0];
const args=[1,.25,1,[-.75,0,0]], d=m.direction(Math.PI/2,Math.PI/4);
const edge=m.circleCoverage(.5,.25,.25,[-.75,0,.25],0);
const tiny=[1,1,2**-54,[2,0,0]];
let jsTotal=0, jsFound=0;
for(let i=1;i<=12;i++) for(let j=1;j<=12;j++) for(let k=1;k<=12;k++) {
  const s=i*i+k*k-j*j;
  if (s<=0 || s>=Math.min(i*i,k*k)) continue;
  jsTotal++;
  if(b.rayAtlas([i,j,k],0).fullPoints.some(
     e=>Math.abs(e.radius-Math.sqrt(s))<=1e-13*Math.sqrt(s))) jsFound++;
}
console.log(JSON.stringify({
  jsTotal, jsFound,
  rotation:[[2,0,0],rot].map(p=>m.directionCoverage(1,1,0,p).status),
  copy:[d,d.slice()].map(v=>m.shell(...args,v).decision),
  seam:[0,2*Math.PI].map(x=>m.contains(edge,x)),
  bounds:m.directionCoverage(1,.5,.5,['1.99',0,0]).fractionInterval,
  free:[m.directionCoverage(...tiny).status,m.shell(...tiny,[-1,0,0]).decision],
  rings:[[5,7,5],[.5,.7,.5]].map(s=>b.rayAtlas(s,0).fullPoints.map(e=>e.radius))
}));
"""
node = json.loads(subprocess.check_output(["node", "-e", js], cwd=lab, text=True))
check("01A fixed-radius rotation", node["rotation"] == ["full", "full"], node["rotation"])
check("01A rotated contact after copying", node["copy"] == ["yes", "yes"], node["copy"])
check("01A closed seam", all(node["seam"]), node["seam"])
lo, hi = node["bounds"]
check(
    "01A area enclosure",
    Fraction(lo) <= Fraction(299, 39800) <= Fraction(hi),
    (lo, hi, "exact 299/39800"),
)

data = results / "01a_uru_hardening/2026-12-16_work01a/data"
record = json.loads((data / "uru-hardening-v2.json").read_text())
PointingExperimentRecord.from_mapping(record).validate_artifacts(data)
for category in ["reference_calculations", "new_numerical_estimates"]:
    entries = record[category]["decisions"]
    d = {row["query_id"]: row["support"] for row in entries}
    original = d["opening-request-plus-y"]["witness"]
    other = d["c1-request-plus-x"]["witness"]
    for key in ("id", "artifact_ref"):
        original[key] = other[key]
check(
    "01A rejects mismatched pose",
    rejected(lambda: PointingExperimentRecord.from_mapping(record).validate_artifacts(data)),
    "C1 +x witness substituted for opening +y in memory",
)

free = (-math.pi, math.pi)
x, y, z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
lengths, p, yaw = (1, 1, 0.25), (1, 0.25, 0), (-0.5, 0)
seam = [
    a.classify(lengths, p, yaw, free).kind,
    a.direction(lengths, p, y, yaw, free).decision,
    a.direction(lengths, p, (0, -1, 0), yaw, free).decision,
]
check("02 closed yaw seam", seam == ["PARTIAL", "YES", "NO"], seam)
lengths, p, d = (1, 1, 2**-54), (2, 0, 0), (-1, 0, 0)
tiny = [
    a.classify(lengths, p, free, free).kind,
    a.direction(lengths, p, d, free, free).decision,
    ai.direction(lengths, p, d, LimitProfile.unrestricted_family_a()).decision,
]
check(
    "02 unrestricted recovery", tiny == ["PARTIAL", "NO", "NO"], {"01A": node["free"], "02": tiny}
)
stops = profile("A", LiftedIntervalSet.one(1e-12, 0.5))
test = ai.direction((1, 1, 0.25), (1.25, 0, 0), x, stops)
w = test.witness
check(
    "02 literal yaw stop",
    test.decision != "YES",
    (
        test.decision,
        w.source_angles[0] if w else None,
        stops.admits_literal(w.source_angles) if w else None,
    ),
)
elbow = (math.pi - 2e-9, math.pi - 1e-10)
fold = a.classify((1, 1, 1e-10), (1e-9, 0, 0), free, elbow)
check("02 folded radial image", fold.kind == "FULL", (fold.kind, fold.radial_intervals))
domains = LiftedIntervalSet((LiftedInterval(0, 1), LiftedInterval(3, 4)))
joint = PhysicalJointLimit("q1", 1, domains, calibration_sign=-1)
lift = joint.select_lift(math.tau - 1)
check(
    "02 negative calibration",
    lift is not None and lift.component_index == 0 and lift.active_upper,
    lift,
)
record_path = results / "02_uru_limits/2026-12-16_work02_release/data/work02-record.json"
empty = json.loads(record_path.read_text())
PointingLimitRecord.from_json(json.dumps(empty))
for key in ("reference_calculations", "new_numerical_estimates"):
    empty[key]["cases"] = []
check(
    "02 rejects empty evidence",
    rejected(lambda: PointingLimitRecord.from_json(json.dumps(empty))),
    "removed both case arrays in memory",
)


# Strict 0 < r^2 < min(a^2,c^2) excludes the origin and branch switch.
def rings(lengths):
    return [e.radius for e in b.ray_atlas(lengths, 0).full_points]


scaled = [rings(s) for s in [(5, 7, 5), (0.5, 0.7, 0.5)]]
expected = [[1, 7], [0.1, 0.7]]
check(
    "03 B isolated rings under unit scaling",
    all(
        len(row) == len(want)
        and all(math.isclose(r, w, rel_tol=1e-13) for r, w in zip(row, want, strict=True))
        for source in (scaled, node["rings"])
        for row, want in zip(source, expected, strict=True)
    ),
    {"Python": scaled, "Node": node["rings"]},
)
found, total, misses = 0, 0, []
for first, second, terminal in itertools.product(range(1, 13), repeat=3):
    square = first**2 + terminal**2 - second**2
    if not 0 < square < min(first**2, terminal**2):
        continue
    total += 1
    values = rings((first, second, terminal))
    if any(math.isclose(v, math.sqrt(square), rel_tol=1e-13) for v in values):
        found += 1
    else:
        misses.append((first, second, terminal, square))
irrational = sum(math.isqrt(s) ** 2 != s for *_, s in misses)
check(
    "03 B strict interior rings, integer lengths 1..12",
    found == total == node["jsFound"] == node["jsTotal"] == 81,
    {
        "Python found": found,
        "JS found": node["jsFound"],
        "expected": total,
        "irrational_misses": irrational,
    },
)
bs = [
    b.classify((0.1, 0.2, 0.1), (0.2, 0, 0)).kind,
    b.direction((0.1, 0.2, 0.1), (0.2, 0, 0), (-1, 0, 0)).decision,
]
check("03 B full set implies contact heading", bs == ["FULL", "YES"], bs)
axial = c.axial_classify((1, 1, 0.5), (0, 0, 1.50000000000001))
check("03 C outer exclusion", axial.kind != "FULL", axial.kind)
try:
    contact = c.classify_exact_section((0.2, 0.3, 0), (0, 0, 0.5)).kind
except ValueError as exc:
    contact = str(exc)
check("03 C zero-tool vertical contact", contact == "FULL", contact)

lengths, p = (1, 1, 0.5), (2.5, 0, 1e-8)
unreachable = [
    b.classify(lengths, p).kind,
    lb.direction(lengths, p, x, lb.unrestricted_profile()).decision,
    lc.direction(lengths, p, x, PhysicalJointLimit("q5", 5, Unrestricted())).decision,
]
check(
    "04 global reach upper bound",
    unreachable[0] == "NONE" and "YES" not in unreachable,
    unreachable,
)

# Construct independent in-plane witnesses. The offset half-angle is evaluated
# from factored squared distances, preserving a positive gap near tangency.
lengths = (1, 0.5, 0.25)
r = math.nextafter(1.5, 0.0)
alpha = 2 * math.asin(math.sqrt((1.5 - r) * (r - 0.5) / (4 * r)))
gamma = math.atan2(-math.sin(alpha), r - math.cos(alpha))
stops = profile("B", LiftedIntervalSet.one(1e-9, 1e-7))
hinge = PhysicalJointLimit("q5", 5, LiftedIntervalSet.one(-math.pi / 2 + 1e-8, -math.pi / 2 + 5e-8))
for family, p, d, q in [
    ("B", (r + 0.25, 0, 0), x, (alpha, gamma - alpha, 0, -gamma, 0)),
    ("C", (r, 0, 0.25), z, (0, alpha, 0, gamma - alpha, -math.pi / 2 - gamma)),
]:
    if family == "B":
        decision = lb.direction(lengths, p, d, stops).decision
        admitted = stops.admits_literal(q)
    else:
        decision = lc.direction(lengths, p, d, hinge).decision
        admitted = hinge.admits_literal(q[4])
    pose = fk(family, lengths, q)
    ep, ed = math.dist(pose.position, p), math.dist(pose.direction, d)
    if not admitted or max(ep, ed) > 1e-14:
        raise RuntimeError("Independent witness did not pass the physical checks")
    check(
        "04 " + family + " distinct roots",
        decision != "NO",
        {"decision": decision, "q_rad": q, "position_error": ep, "direction_error": ed},
    )

# Exercise the actual record API, beyond the separate closed-form fixture.
count = full = mismatches = illegal_cranks = nonassembly = 0
for row in itertools.product(range(1, 13), repeat=4):
    record05 = ps.marked_grashof_record(*row)
    oracle = classify_planar(*row).terminal_coverage != "incomplete"
    count += 1
    full += int(record05.designated_full)
    mismatches += int(record05.designated_full != oracle)
    if not oracle and record05.inversion in {"TERMINAL_CRANK", "GROUND_DOUBLE_CRANK"}:
        illegal_cranks += 1
        nonassembly += int(not record05.assembly)
check(
    "05 full-heading predicate",
    count == 20736 and full == 6084 and mismatches == 0,
    {"tested": count, "full": full, "disagreements": mismatches},
)
check(
    "05 inversion labels",
    illegal_cranks == 0,
    {"false_crank_labels": illegal_cranks, "unassemblable": nonassembly},
)
lengths = (1, 0.8, 0.3)
record05 = ps.marked_grashof_record(*lengths, 2)
turns = {
    family: [u.planar_winding for u in ps.planar_lifts(family, lengths, (2, 0, 0), 0)]
    for family in "ABC"
}
check(
    "05 local lifts do not imply a circuit",
    all(len(values) == 2 and all(turn is None for turn in values) for values in turns.values()),
    {
        "designated_full": record05.designated_full,
        "record_winding": record05.planar_winding,
        "lift_windings": turns,
    },
)
interval = ps.tilted_circle_wrist_interval((1e-10, 0.75, 0), 1, y)
check(
    "05 tilted plane spans both sides",
    interval.minimum_wrist_squared < 1.5625 < interval.maximum_wrist_squared,
    interval,
)
lifts = ps.planar_lifts("A", (1, 0.5, 0.5), (math.nextafter(2.0, 0.0), 0, 0), 0)
check(
    "05 just inside outer contact",
    len(lifts) == 2 and all(u.contact is None for u in lifts) and lifts[0].elbow != lifts[1].elbow,
    [u.contact for u in lifts],
)
pose_count, maximum = 0, 0.0
for family, degree in itertools.product("ABC", range(361)):
    for u in ps.planar_lifts(family, lengths, (0.7, 0, 0), math.radians(degree)):
        pose_count += 1
        maximum = max(maximum, u.position_residual, u.direction_residual)
check(
    "05 strict interior lifts",
    pose_count == 2166 and maximum < 1e-12,
    {"poses": pose_count, "max_position_or_direction_residual": maximum},
)
print("Passed", sum(checks), "of", len(checks), "targeted diagnostic groups.")
sys.exit(0 if all(checks) else 1)
