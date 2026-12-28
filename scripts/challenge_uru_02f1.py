"""Freeze and generate the disjoint 02F1 transfer challenge."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import secrets
import shutil
import subprocess
import sys
import zipfile
from fractions import Fraction as Q
from pathlib import Path
from typing import Any

from run_uru_02f1 import read, save
from uru_02f1_challenge_contacts import contact_cases

from grashof_workspace.pointing_families.uru_02f.request import FIVE_STOP_DEGREES, digest
from grashof_workspace.pointing_families.uru_02f1.request import physical_input, physical_key

ROOT = Path(__file__).resolve().parents[1]
GEOMETRIES = [
    ("1", "1", "1/4"), ("1", "99/100", "7/20"), ("17/10", "7/10", "3/5"),
    ("7/10", "17/10", "2/5"), ("31/20", "7/5", "1/20"), ("1", "5/4", "1/200"),
    ("9/10", "3/5", "7/5"), ("13/10", "4/5", "0"),
]


def source_inventory():
    modules = sorted((ROOT / "src/grashof_workspace/pointing_families/uru_02f1").glob("*.py"))
    scripts = [ROOT / "scripts" / name for name in (
        "run_uru_02f1.py", "challenge_uru_02f1.py", "uru_02f1_challenge_contacts.py", "score_uru_02f1.py")]
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (*modules, *scripts)}


def freeze(contract, output):
    gates = read(contract)
    if gates["new_holdout"]["unlabelled"]["abc"] != [list(a) for a in GEOMETRIES] or gates["new_holdout"]["size"] != 6528:
        raise ValueError("challenge contract differs from registered geometry and total")
    output.mkdir()
    shutil.copyfile(contract, output / "acceptance.json")
    record = {"schema": "uru.02f1.preseed-freeze.v1", "specification": digest(gates),
              "source": source_inventory(), "counts": {"YES": 1024, "NO": 1024,
                  "unlabeled": 4096, "contacts": 384},
              "case_order": "block-stratified physical generation then opaque shuffle"}
    save(output / "freeze.json", record)
    with zipfile.ZipFile(output / "frozen-solver.zip", "x", zipfile.ZIP_DEFLATED) as archive:
        for name, expected in record["source"].items():
            raw = (ROOT / name).read_bytes()
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError("solver edited during source freeze")
            archive.writestr(name, raw)
    print(output / "freeze.json", flush=True)


def rational_fk(lengths, tangents):
    """Generate positives with exact rational rotations and link translations."""
    result = [Q(), Q(), Q()]
    cols = [tuple(Q(i == j) for i in range(3)) for j in range(3)]
    for i, ((j, k), t) in enumerate(zip(((0, 1), (2, 0), (2, 0), (0, 1), (2, 0)), tangents, strict=True)):
        c, s = (1-t*t)/(1+t*t), 2*t/(1+t*t)
        old_j, old_k = cols[j], cols[k]
        cols[j] = tuple(c*a+s*b for a, b in zip(old_j, old_k, strict=True))
        cols[k] = tuple(c*b-s*a for a, b in zip(old_j, old_k, strict=True))
        if i in (1, 2, 4):
            for k, coordinate in enumerate(cols[0]):
                result[k] += coordinate*lengths[{1: 0, 2: 1, 4: 2}[i]]
    return result


def pose_case(rng, block, index):
    abc = tuple(map(Q, GEOMETRIES[(index+rng.randrange(7)) % 7]))
    intervals = ((-130, 130), (-138, 107), (19, 153), (-149, 146), (-151, 149))
    desired = [rng.uniform(a, b) for a, b in intervals]
    if block == "signed-singular":
        desired[(0, 2, 3, 4)[index % 4]] = (0, 90, -90, 0)[index % 4]
    t = [Q(round(math.tan(math.radians(x)/2)*100000), 100000) for x in desired]
    target = rational_fk(abc, t)
    realized = [math.degrees(2*math.atan(float(x))) for x in t]
    signs = [1]*5
    offsets = [0]*5
    turns = [0]*5
    if block == "reflected-lifted":
        signs = [rng.choice((-1, 1)) for _ in t]
        signs[index % 5] = -1
        offsets = [rng.randrange(-40, 42) for _ in t]
        turns = [rng.choice((-1, 0, 1)) for _ in t]
        turns[(index+1) % 5] = 1 if index % 2 == 0 else -1
    stops: list[Any] = []
    for j, theta in enumerate(realized):
        center = offsets[j]+signs[j]*(theta+360*turns[j])
        if block == "thin-near-stop":
            near = 10**(-rng.uniform(3, 5))
            far = rng.uniform(.06, .5)
            left, right = (near, far) if (index+j) % 2 else (far, near)
        else:
            left = rng.uniform(.13, 14)
            right = rng.uniform(.21, 21)
        stop = [round(center-left, 10), round(center+right, 10)]
        if block == "reflected-lifted":
            shift = rng.choice((-1, 1))*rng.uniform(43, 74)
            other = [round(v+shift, 10) for v in stop]
            stops.append(sorted((stop, other)))
        elif block == "signed-singular" and j == 4 and t[j] in {Q(-1), Q(0), Q(1)} and index % 2:
            named = {Q(-1): -90, Q(0): 0, Q(1): 90}[t[j]]
            stops.append([named, named])
        else:
            stops.append(stop)
    row = {"abc": list(map(str, abc)), "p": list(map(str, target)), "stops": stops,
           "angles": {"signs": signs, "offsets": offsets}}
    return row, {"population": "YES", "block": block, "expected": "YES", "tangents": list(map(str, t)),
                 "source_turns": turns}


def exclusion_case(rng, block, index):
    from grashof_workspace.pointing_families.uru_02f._predicate_math import sqrt_bounds, trig

    abc = tuple(map(Q, GEOMETRIES[(index+rng.randrange(7)) % 7]))
    a, b, c = abc
    L = sum(abc)
    noise = Q(rng.randrange(0, 1000000), 1000000)
    stops = [list(x) for x in FIVE_STOP_DEGREES]
    if block in {"strict-lateral", "separated-components"}:
        y = c+(L-c)*(Q("0.21")+noise/4)
        p = (Q(), y if index % 2 else -y, (L-y)*(noise-Q("0.5"))/3)
        width = 1 + rng.randrange(1, 8)
        stops[0] = [-width, width] if block == "strict-lateral" else [
            [-width, width], [180-width, 180+width]]
    else:
        elbow = 115+rng.randrange(0, 20)
        stops[2] = [elbow, 159]
        extent = b
        if block == "locked-wrist":
            stops[3:] = [[0, 0], [0, 0]]
            extent += c
        upper = sqrt_bounds(a*a+extent*extent+2*a*extent*trig(Q(elbow), True)[0].hi).hi
        bound = upper + (c if block == "elbow-radius" else 0)
        r = bound+(L-bound)*(Q("0.39")+noise/3)
        p = (r, Q(), Q())
    return {"abc": list(map(str, abc)), "p": list(map(str, p)), "stops": stops}, {
        "population": "NO", "block": block, "expected": "NO"}


def unlabeled_case(rng, geometry, profile, index):
    abc = tuple(map(Q, geometry))
    lower = float(max(Q(), 2*max(abc)-sum(abc)))
    upper = float(sum(abc))
    scale = (index % 16+rng.random())/16
    radius = lower + (upper-lower)*(.00001+.99998*scale)
    azimuth = math.tau*((index//16+rng.random())/8)
    zdir = (2*((index*17 % 128)+rng.random())/128)-1
    r = radius*math.sqrt(max(0., 1-zdir*zdir))
    row = {"abc": list(geometry), "p": [r*math.cos(azimuth), r*math.sin(azimuth), radius*zdir]}
    if profile == "default":
        row["stops"] = FIVE_STOP_DEGREES
    elif profile == "asymmetric":
        row["stops"] = [[rng.randrange(-130, -24), rng.randrange(25, 97)],
                        [rng.randrange(-163, -48), rng.randrange(37, 133)],
                        [rng.randrange(4, 39), rng.randrange(102, 175)],
                        [rng.randrange(-173, -88), rng.randrange(59, 169)],
                        [rng.randrange(-176, -84), rng.randrange(74, 170)]]
    elif profile == "calibrated-disconnected":
        offsets = [rng.randrange(-35, 35) for _ in range(5)]
        signs = [rng.choice((-1, 1)) for _ in range(5)]
        row["angles"] = {"signs": signs, "offsets": offsets}
        stops = []
        for j, (lo, hi) in enumerate(FIVE_STOP_DEGREES):
            zero = offsets[j]
            ranges = [[a+zero, b+zero] for a, b in
                      ((lo, (lo+hi)//2-rng.randrange(3, 15)), ((lo+hi)//2+rng.randrange(3, 15), hi))]
            if signs[j] < 0:
                ranges = sorted([[2*zero-b, 2*zero-a] for a, b in ranges])
            stops.append(ranges if j == index % 5 else [ranges[0][0], ranges[-1][1]])
        row["stops"] = stops
    else:
        row["stops"] = [[-166, 156], [-175, 167], [-158, 169], [-187, 166], [-169, 187]]
    return row, {"population": "unlabeled", "block": ",".join(geometry), "profile": profile, "expected": None}


def universe(previous):
    keys = set()
    for path in previous:
        rows = read(path)
        if isinstance(rows, dict):
            rows = rows["requests"]
        for row in rows:
            # Do not pass old answers, experiment names or checksum fields to the parser.
            copy = {k: v for k, v in row.items() if k in {"abc", "p", "stops", "angles", "heading"}}
            keys.add(physical_key(physical_input(copy)))
    return keys


def generate(freeze_dir, destination, previous):
    frozen = read(freeze_dir / "freeze.json")
    if frozen["source"] != source_inventory() or frozen["specification"] != digest(read(freeze_dir / "acceptance.json")):
        raise ValueError("source changed after freeze")
    destination.mkdir()
    seed = secrets.token_hex(32)
    evidence = destination / "scoring"
    evidence.mkdir()
    save(evidence / "seed.json", {"seed": seed, "freeze": digest(frozen)})
    rng = random.Random(int(seed, 16))
    old_keys = universe(previous)
    seen = set()
    pairs = []
    redraws = 0

    def register(factory, *, fixed=None):
        nonlocal redraws
        for _ in range(128):
            row, expected = factory()
            q = physical_input(row)
            key = physical_key(q)
            if key not in old_keys and key not in seen:
                seen.add(key)
                join = f"{rng.getrandbits(128):032x}"
                pairs.append(({"id": join, **row}, {"id": join, **expected, "physical_key": key}))
                return
            redraws += 1
            if fixed is not None:
                raise ValueError(f"duplicate exact contact for {fixed}")
        raise ValueError("challenge physical key redraw limit reached")

    for block in ("off-center", "thin-near-stop", "reflected-lifted", "signed-singular"):
        for i in range(256):
            register(lambda: pose_case(rng, block, i))
    for block in ("strict-lateral", "elbow-radius", "locked-wrist", "separated-components"):
        for i in range(256):
            register(lambda: exclusion_case(rng, block, i))
    for geometry in GEOMETRIES:
        for profile in ("default", "asymmetric", "calibrated-disconnected", "wide"):
            for i in range(128):
                register(lambda: unlabeled_case(rng, geometry, profile, i))
    for row, expected in contact_cases(rng):
        register(lambda: (row, {"population": "contacts", **expected}), fixed=expected)
    rng.shuffle(pairs)
    physical, labels = map(list, zip(*pairs, strict=True))
    if len(physical) != 6528 or len({row["id"] for row in physical}) != 6528:
        raise ValueError("challenge inventory is incomplete")
    from score_uru_02f1 import verify_generator

    midpoint = 0
    for physical_row, label in zip(physical, labels, strict=True):
        midpoint += bool(verify_generator(physical_input(physical_row), label))
    if midpoint >= 1024:
        raise ValueError("the independent midpoint audit duplicated the entire positive bank")
    save(evidence / "generator-audit.json", {"checked": 6528, "constructed_positive": 1024,
         "midpoint_accepted": midpoint, "before_solver": True})
    save(destination / "requests.json", physical)
    save(evidence / "expected.json", labels)
    manifest = {"schema": "uru.02f1.fresh-inventory.v1", "freeze": digest(frozen),
                "rows": len(physical), "inputs_sha256": digest(physical), "expected_sha256": digest(labels),
                "historical_keys": len(old_keys), "duplicate_keys": 0, "redraws": redraws,
                "previous_sha256": [hashlib.sha256(p.read_bytes()).hexdigest() for p in previous]}
    save(destination / "manifest.json", manifest)


def challenge(freeze_dir, destination, previous, workers):
    root = Path(__file__).resolve().parent
    subprocess.run([sys.executable, str(root / "challenge_uru_02f1.py"), "--freeze", str(freeze_dir),
                    "--output", str(destination), "--previous", *map(str, previous)], check=True)
    subprocess.run([sys.executable, str(root / "run_uru_02f1.py"), "regress",
                    "--inputs", str(destination / "requests.json"), "--output", str(destination / "candidates"),
                    "--workers", str(workers)], check=True)
    subprocess.run([sys.executable, str(root / "score_uru_02f1.py"), "--manifest", str(destination / "manifest.json"),
                    "--expected", str(destination / "scoring/expected.json"), "--candidates",
                    str(destination / "candidates"), "--inputs", str(destination / "requests.json"),
                    "--output", str(destination / "score.json")], check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--freeze", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--previous", type=Path, nargs="+", required=True)
    args = p.parse_args()
    generate(args.freeze, args.output, args.previous)


if __name__ == "__main__":
    main()
