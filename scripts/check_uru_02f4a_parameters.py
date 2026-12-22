#!/usr/bin/env python3
"""Generate from physical inputs and independently grade versioned parameter proofs."""
import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f4.bank import read
from grashof_workspace.pointing_families.uru_02f4.parameters import (
    SCHEMA, parameter_tile, verify_parameter_tile,
)

FIELDS = {"id", "yaw", "finger_ratio", "second_elbow"}


def roster(inputs):
    result = {}
    for x in inputs:
        if set(x) != FIELDS or not isinstance(x["id"], str) or x["id"] in result:
            raise ValueError("parameter inputs have invalid or duplicate identifiers")
        result[x["id"]] = x
    return result


def solve(inputs):
    rows = [
        {"id": name, "proof": parameter_tile(r["yaw"], r["finger_ratio"], r["second_elbow"])}
        for name, r in roster(inputs).items()
    ]
    body = {"input_sha256": digest(inputs), "rows": rows}
    return {**body, "sha256": digest(body)}


def score(inputs, expectations, candidate):
    wanted = roster(inputs)
    body = {k: v for k, v in candidate.items() if k != "sha256"}
    if (set(body) != {"input_sha256", "rows"} or candidate["sha256"] != digest(body)
            or body["input_sha256"] != digest(inputs) or set(expectations) != set(wanted)):
        raise ValueError("parameter roster or candidate seal changed")
    seen = set()
    results = {}
    for row in body["rows"]:
        name, proof = row["id"], row["proof"]
        if set(row) != {"id", "proof"} or name in seen or name not in wanted:
            raise ValueError("parameter candidate has unknown or duplicate identifiers")
        seen.add(name)
        fixed = wanted[name]
        if (proof["schema"] != SCHEMA or proof["scale"] != "1"
                or any(proof[key] != fixed[key] for key in FIELDS - {"id"})
                or not verify_parameter_tile(proof)):
            raise ValueError(f"parameter proof did not reopen for {name}")
        expected = expectations[name]["grade"]
        if proof["status"] != expected:
            raise ValueError(f"parameter grade at {name} is {proof['status']}, expected {expected}")
        results[name] = {
            "grade": expected, "tile_proof_id": proof["sha256"],
            "corners": {key: {field: c[field] for field in ("yaw", "finger_ratio", "proof_id", "request")}
                        for key, c in proof["corners"].items()},
            "unresolved": proof["unresolved"],
        }
    if seen != set(wanted):
        raise ValueError("parameter candidate omitted the requested mechanisms")
    return {
        "tile_counts": dict(Counter(r["grade"] for name, r in results.items() if name.startswith("T"))),
        "challenge_grades": {name: r["grade"] for name, r in results.items() if name.startswith("C")},
        "verified": len(results), "results": results,
    }


def mutations(candidate):
    """Reseal deliberate substitutions and measure semantic rejection."""
    mixed = [row["proof"] for row in candidate["rows"] if row["proof"]["status"] == "MIXED"]
    if len(mixed) < 2 or not all(verify_parameter_tile(row) for row in mixed):
        raise ValueError("mutation replay requires two authentic mixed controls")
    proof, unrelated = mixed[:2]
    cases = {}
    # Each wrong contribution retains the outer canonical digest on replay.
    def change(label, edit):
        copy = deepcopy(proof)
        edit(copy)
        altered = {k: v for k, v in copy.items() if k != "sha256"}
        copy["sha256"] = digest(altered)
        cases[label] = {"rejected": not verify_parameter_tile(copy), "resealed": copy["sha256"]}

    change("corner outside physical box", lambda x: x["corners"]["empty"].update(yaw="12"))
    change("incompatible elbow sign", lambda x: x.update(second_elbow=False))
    change("changed tip", lambda x: x["corners"]["nonempty"]["request"].update(p=["100","0","0"]))
    change("invalid proof identity", lambda x: x["corners"]["nonempty"].update(proof_id="0"*64))
    change("double empty outcome", lambda x: x["corners"].update(nonempty=x["corners"]["empty"]))
    change("valid proof from unrelated mechanism", lambda x: x["corners"].update(nonempty=unrelated["corners"]["nonempty"]))
    if not all(result["rejected"] for result in cases.values()):
        raise ValueError("a resealed substitution unexpectedly reopened")
    return {"neighboring_authentic_proofs": [p["sha256"] for p in mixed], "mutations": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--expect", type=Path)
    parser.add_argument("--mutation-output", type=Path)
    args = parser.parse_args()
    inputs = read(args.inputs)
    if bool(args.candidate) != bool(args.expect):
        parser.error("--candidate and --expect must be supplied together for independent scoring")
    if args.mutation_output and not args.expect:
        parser.error("--mutation-output runs after independent scoring")
    candidate = read(args.candidate) if args.candidate else None
    answer = score(inputs, read(args.expect), candidate) if args.expect else solve(inputs)
    with args.output.open("xb") as output:
        output.write(encoded(answer))
    if args.mutation_output:
        with args.mutation_output.open("xb") as output:
            output.write(encoded(mutations(candidate)))


if __name__ == "__main__":
    main()
