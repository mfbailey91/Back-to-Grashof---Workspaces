#!/usr/bin/env python3
"""Generate and independently read back a disjoint 02F.2 point challenge."""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import secrets
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from functools import partial
from itertools import batched
from pathlib import Path
from typing import Any

SOURCE = Path(__file__).resolve().parent.parent
POSITIVE = ("off-center", "thin-near-stop", "reflected-lifted", "signed-singular")
NEGATIVE = ("strict-lateral", "elbow-radius", "locked-wrist", "separated-components")
PROFILES = ("default", "asymmetric", "calibrated-disconnected", "wide")
REQUIRED = {"YES": 128, "NO": 128, "unlabeled": 128, "contacts": 384, "transformed": 12}
N = sum(REQUIRED.values())


def require(test: bool, why: str) -> None:
    if not test:
        raise ValueError(why)


def read(path: Path) -> Any:
    return json.loads(path.read_bytes())


def write(path: Path, data: Any) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory() -> dict[str, str]:
    backend = SOURCE / "src/grashof_workspace/pointing_families"
    paths = list(backend.rglob("*.py"))
    paths.extend(SOURCE / "scripts" / f"{name}.py" for name in (
        "challenge_uru_02f1", "uru_02f1_challenge_contacts", "score_uru_02f1",
        "check_uru_02f2_transfer",
    ))
    return {p.relative_to(SOURCE).as_posix(): sha(p) for p in sorted(paths)}


def physical_rows(path: Path) -> list[dict]:
    loaded = read(path)
    if isinstance(loaded, dict):
        require(set(loaded) >= {"abc", "profiles", "x", "y", "z"}, "unknown physical comparison bank")
        return [{"abc": loaded["abc"], "p": [loaded["x"], y, z], "stops": p["stops"]}
                for p in loaded["profiles"] for z in loaded["z"] for y in loaded["y"]]
    require(isinstance(loaded, list) and bool(loaded), "empty historical physical bank")
    return loaded


def key(row: dict) -> str:
    from grashof_workspace.pointing_families.uru_02f1.request import physical_input, physical_key

    return physical_key(physical_input(row))


def freeze(args: argparse.Namespace) -> None:
    source = inventory()
    require(any(k.endswith("/uru_02f2/engine.py") for k in source), "position adapter unavailable")
    args.output.mkdir()
    write(args.output / "freeze.json", {"schema": "uru.02f2.challenge-freeze.v1",
                                      "counts": REQUIRED, "no_assistance": True,
                                      "source": source, "prior_request_hashes": [sha(p) for p in args.prior]})


def transformation_cases(rng: random.Random):
    for i in range(3):
        a = Fraction(32 + rng.randrange(1, 20), 32) + Fraction(i, 1009)
        b = Fraction(48 + rng.randrange(1, 20), 32)
        c = Fraction(8 + rng.randrange(1, 10), 32)
        for kind, multiplier, authored_elbow, offset, sign, truth in (
            ("zero", 1, [0, 12], 0, 1, "YES"),
            ("disjoint", 1, ["0.00000001", 12], 0, 1, "NO"),
            ("calibrated-turn", 3, [708, 720], 360, -1, "YES"),
            ("scaled-calibrated-turn", 3, [708, "719.99999999"], 360, -1, "NO"),
        ):
            lengths = [str(multiplier*v) for v in (a, b, c)]
            row = {"abc": lengths, "p": [str(multiplier*(a+b+c)), 0, 0],
                   "stops": [None, None, authored_elbow, None, None],
                   "angles": {"units": "degrees", "signs": [1, 1, sign, 1, 1],
                              "offsets": [0, 0, offset, 0, 0]}}
            label = {"population": "transformed", "block": kind, "expected": truth,
                     "scale": multiplier, "same_arm": i}
            yield row, label


def generate(args: argparse.Namespace) -> None:
    from challenge_uru_02f1 import GEOMETRIES, exclusion_case, pose_case, unlabeled_case
    from score_uru_02f1 import verify_generator
    from uru_02f1_challenge_contacts import contact_cases

    frozen = read(args.freeze)
    require(frozen["source"] == inventory(), "challenge code changed after pre-seed freeze")
    require(frozen["prior_request_hashes"] == [sha(p) for p in args.prior],
            "challenge historical physical inputs changed")
    prior = set()
    for path in args.prior:
        prior.update(map(key, physical_rows(path)))
    rng = random.Random(seed := secrets.randbits(256))
    items = []
    seen = set()
    collision_redraws = 0

    def append(factory, fixed=False):
        nonlocal collision_redraws
        for _ in range(128):
            physical, label = factory()
            identity = key(physical)
            if identity not in prior and identity not in seen:
                seen.add(identity)
                opaque = f"{rng.getrandbits(128):032x}"
                items.append(({"id": opaque, **physical}, {"id": opaque, **label,
                                                          "physical_key": identity}))
                return
            require(not fixed, "registered contact or transformed challenge collides")
            collision_redraws += 1
        raise ValueError("unable to generate a disjoint replacement")

    for factory, blocks in ((pose_case, POSITIVE), (exclusion_case, NEGATIVE)):
        for block in blocks:
            for i in range(32):
                append(partial(factory, rng, block, i))
    for geometry in GEOMETRIES:
        for profile in PROFILES:
            for n in (9, 38, 75, 117):
                append(partial(unlabeled_case, rng, geometry, profile, n))
    triplets = Counter()
    for _ in range(8):
        for batch in batched(contact_cases(rng), 3, strict=True):
            block = batch[0][1]["block"]
            if triplets[block] >= 16:
                continue
            keys = {key(row) for row, _ in batch}
            if len(keys) != 3 or keys & (prior | seen):
                collision_redraws += 3
                continue
            for row, label in batch:
                details = {**label, "population": "contacts", "triplet": triplets[block]}
                append(partial(tuple, (row, details)), fixed=True)
            triplets[block] += 1
        if len(triplets) == 8 and all(total == 16 for total in triplets.values()):
            break
    for row, label in transformation_cases(rng):
        append(partial(tuple, (row, label)), fixed=True)
    rng.shuffle(items)
    require(len(items) == N and len({a["id"] for a, _ in items}) == N,
            "incorrect generated physical population")
    require(dict(Counter(b["population"] for _, b in items)) == REQUIRED,
            "incorrect challenge stratum counts")
    midpoint = 0
    from grashof_workspace.pointing_families.uru_02f1.request import physical_input

    for row, grade in items:
        if grade["population"] in {"YES", "NO", "unlabeled"}:
            midpoint += bool(verify_generator(physical_input(row), grade))
        elif grade["population"] == "transformed":
            check_transformed(row, grade)
    require(midpoint < REQUIRED["YES"], "positive construction leaked through the midpoint shortcut")
    args.output.mkdir()
    physical = args.output / "physical"
    scoring = args.output / "scoring"
    physical.mkdir()
    scoring.mkdir()
    write(physical / "requests.json", [a for a, _ in items])
    write(scoring / "withheld.json", [b for _, b in items])
    write(scoring / "seed.json", {"seed": str(seed), "preseed_freeze_sha256": sha(args.freeze)})
    write(args.output / "manifest.json", {"schema": "uru.02f2.fresh-inventory.v1",
                                        "physical_sha256": sha(physical / "requests.json"),
                                        "label_sha256": sha(scoring / "withheld.json"),
                                        "source_freeze_sha256": sha(args.freeze),
                                        "rows": N, "counts": REQUIRED, "prior_distinct": len(prior),
                                        "duplicate_keys": 0, "redraws": collision_redraws,
                                        "midpoint_matches": midpoint})


def check_transformed(row: dict, label: dict) -> None:
    from grashof_workspace.pointing_families.uru_02f1.request import (
        calibrated_components,
        physical_input,
    )

    q = physical_input(row)
    length = sum(q.query.exact_lengths)
    require(q.query.exact_target == (length, 0, 0), "incorrect full extension geometry")
    components = tuple(calibrated_components(q))[2]
    require(components is not None, "full extension stratum lost its elbow condition")
    present = any(-((-lo)//360)*360 <= hi for lo, hi, *_ in components)
    require(present == (label["expected"] == "YES"), "transformed full extension label is wrong")


def scaled_extension_signature(row: dict, scale: int) -> tuple:
    from grashof_workspace.pointing_families.uru_02f1.request import (
        calibrated_components,
        physical_input,
    )

    q = physical_input(row)
    domains = tuple(calibrated_components(q))
    require(all(domains[i] is None for i in (0, 1, 3, 4)) and len(domains[2]) == 1,
            "unexpected transformed constraints")
    lower, upper, *_ = domains[2][0]
    return (tuple(v/scale for v in q.query.exact_lengths),
            tuple(v/scale for v in q.query.exact_target), (lower % 360, upper % 360))


def decide(row: dict) -> dict:
    from grashof_workspace.pointing_families.uru_02f2.engine import Engine

    return Engine(cache=False).point(row)


def worker_solve(row: dict) -> dict:
    try:
        return {"id": row["id"], "record": decide(row)}
    except (ValueError, ArithmeticError) as error:
        return {"id": row["id"], "error": str(error)}


def solve(args: argparse.Namespace) -> None:
    frozen = read(args.freeze)
    require(frozen["source"] == inventory() and frozen["no_assistance"], "frozen solver source changed")
    rows = read(args.inputs)
    require(len(rows) == N and len({r["id"] for r in rows}) == N, "non-canonical challenge input population")
    args.output.mkdir()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        records = list(pool.map(worker_solve, rows, chunksize=4))
    write(args.output / "candidates.json", records)
    write(args.output / "seal.json", {"requests_sha256": sha(args.inputs), "rows": N,
                                      "candidates_sha256": sha(args.output / "candidates.json"),
                                      "source_freeze_sha256": sha(args.freeze),
                                      "workers": args.workers})


def worker_replay(item: tuple[dict, dict, dict]) -> dict:
    from grashof_workspace.pointing_families.uru_02f2.engine import reopen_position

    row, label, candidate = item
    result = {"id": row["id"], "population": label["population"], "block": label["block"],
              "expected": label.get("expected")}
    if "error" in candidate:
        return {**result, "error": candidate["error"]}
    try:
        require(row["id"] == label["id"] == candidate["id"], "changed correspondence")
        require(key(row) == label["physical_key"], "changed physical input")
        if label["population"] == "transformed":
            check_transformed(row, label)
        view = reopen_position(row, candidate["record"])
        return {**result, **{k: view[k] for k in ("status", "strict_status", "method", "evidence_hash")}}
    except (ValueError, ArithmeticError, KeyError) as error:
        return {**result, "error": str(error)}


def score(args: argparse.Namespace) -> None:
    source, cohort, scores = read(args.inputs), read(args.labels), read(args.candidates / "candidates.json")
    index = read(args.manifest)
    seal = read(args.candidates / "seal.json")
    require(sha(args.inputs) == index["physical_sha256"] == seal["requests_sha256"]
            and sha(args.labels) == index["label_sha256"]
            and index["source_freeze_sha256"] == seal["source_freeze_sha256"]
            and sha(args.candidates / "candidates.json") == seal["candidates_sha256"],
            "unsealed challenge evidence")
    require(len(source) == len(cohort) == len(scores) == index["rows"] == seal["rows"] == N,
            "incomplete challenge join")
    require(dict(Counter(r["population"] for r in cohort)) == REQUIRED,
            "incomplete roster")
    require(all(len({row["id"] for row in table}) == N for table in (source, cohort, scores)),
            "duplicate challenge join IDs")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        verified = list(pool.map(worker_replay, zip(source, cohort, scores, strict=True), chunksize=4))
    errors, wrong, unresolved = [], [], []
    for row in verified:
        if "error" in row or row.get("status") == "CONFLICT":
            errors.append(row["id"])
        elif row["status"] == "OPEN":
            unresolved.append(row["id"])
        elif row["expected"] is not None and row["status"] != row["expected"]:
            wrong.append(row["id"])
    transformations = []
    for mechanism in range(3):
        stages = {label["block"]: (scaled_extension_signature(row, label["scale"]), actual)
                  for row, label, actual in zip(source, cohort, verified, strict=True)
                  if label["population"] == "transformed" and label["same_arm"] == mechanism}
        require(set(stages) == {"zero", "disjoint", "calibrated-turn", "scaled-calibrated-turn"},
                "missing equivalent or nested physical transformation")
        checks = (
            ("zero", "calibrated-turn"),
            ("disjoint", "scaled-calibrated-turn"),
        )
        parity = {}
        for original, transformed in checks:
            first_signature, first = stages[original]
            second_signature, second = stages[transformed]
            parity[original] = (first_signature == second_signature and first.get("status") == second.get("status")
                                and first.get("strict_status") == second.get("strict_status"))
        wide, strict_wide = stages["zero"]
        narrow, strict_narrow = stages["disjoint"]
        nested = wide[:2] == narrow[:2] and wide[2][0] < narrow[2][0] <= narrow[2][1] == wide[2][1]
        narrower_no = strict_narrow.get("strict_status") == "NO"
        wider_yes = strict_wide.get("strict_status") == "YES"
        transformations.append({"mechanism": mechanism, "nested": nested,
                                "equivalent_after_rescale_and_calibration": parity,
                                "narrower_no": narrower_no, "wider_yes": wider_yes})
        if not (all(parity.values()) and nested and narrower_no and wider_yes):
            errors.append(f"transformation-{mechanism}")
    args.output.mkdir()
    write(args.output / "records.json", verified)
    write(args.output / "transformations.json", transformations)
    unknown = set(unresolved)
    write(args.output / "unresolved.json", [row for row in source if row["id"] in unknown])
    write(args.output / "summary.json", {
        "gate": "HELD" if errors or wrong else "PASS", "rows": N, "wrong_decisive": wrong,
        "errors": errors, "unresolved": unresolved,
        "denominators": dict(Counter(f"{r['population']}/{r['block']}" for r in verified)),
        "proof_grades": dict(Counter(f"{r.get('status','ERROR')}/{r.get('strict_status','ERROR')}"
                                     for r in verified)),
        "counts": dict(Counter(f"{r['population']}/{r['block']}/{r.get('status','ERROR')}/"
                               f"{r.get('strict_status','ERROR')}" for r in verified)),
    })
    if wrong or errors:
        raise SystemExit(1)


def history_replay(item: tuple[dict, dict, dict]) -> tuple[str, str, str]:
    from grashof_workspace.pointing_families.uru_02f1.request import physical_input
    from grashof_workspace.pointing_families.uru_02f1.verify import reopen
    from grashof_workspace.pointing_families.uru_02f2.extension import extension_exclusion

    row, candidate, reference = item
    require(row["id"] == candidate["id"] == reference["id"], "historical correspondence changed")
    q = physical_input(row)
    rec = candidate["receipt"]
    require(rec["request"]["physical_id"] == q.identity, "historical physical identity changed")
    require(rec["sha256"] == reference["receipt_sha256"], "historical receipt identity changed")
    view = reopen(rec)
    require(view["status"] == reference["lanes"]["combined"]["status"]
            and view["strict_status"] == reference["lanes"]["combined"]["strict_status"],
            "historical adjudication changed")
    guard = extension_exclusion(q)
    require(guard is None or view["strict_status"] == "NO",
            "02F2 outer extension proof conflicts with already published history")
    return view["status"], view["strict_status"], view["method"]


def history(args: argparse.Namespace) -> None:
    from grashof_workspace.pointing_families.uru_02f.request import digest

    source = read(args.trial / "requests.json")
    candidates = read(args.trial / "candidates.json")
    scorecard = read(args.trial / "score.json")
    receipts = scorecard["rows"]
    seal = read(args.trial / "candidate-seal.json")
    require(len(source) == len(candidates) == len(receipts) == 6528, "historical repaired inventory changed")
    require(digest(source) == seal["inputs_sha256"] and digest(candidates) == seal["candidates_sha256"],
            "historical repaired evidence was not sealed")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        grades = Counter(pool.map(history_replay, zip(source, candidates, receipts, strict=True), chunksize=16))
    write(args.output, {"gate": "PASS", "scope": "02F.1 historical readback, separate from fresh challenge",
                        "rows": 6528, "label_gate": scorecard["gate"],
                        "counts": {"/".join(k): v for k, v in sorted(grades.items())}})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="operation", required=True)
    for name, needed in (
        ("freeze", ()), ("generate", ("freeze",)), ("solve", ("inputs", "freeze")),
        ("score", ("inputs", "labels", "candidates", "manifest")), ("history", ("trial",)),
    ):
        cmd = subs.add_parser(name)
        for path in ("output", *needed):
            cmd.add_argument("--"+path, type=Path, required=True)
        if name in {"freeze", "generate"}:
            cmd.add_argument("--prior", type=Path, nargs="+", required=True)
        else:
            cmd.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    {"freeze": freeze, "generate": generate, "solve": solve, "score": score, "history": history}[args.operation](args)


if __name__ == "__main__":
    main()

