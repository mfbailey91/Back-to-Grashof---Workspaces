"""Evaluate one exact tip in the variable-stop Narrow URU family."""
import argparse
import json

from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5f.scope import vector
from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS, BASE, admits, profile
from grashof_workspace.pointing_families.uru_02g3 import point_query, reach


def answer(arm, half_ranges, xyz, include_proof=False):
    physical = profile(ARMS[arm], vector(half_ranges))
    tip = vector(xyz)
    query = point_query.solve(physical, tip)
    full = point_query.read(physical, tip, query)
    # The separate positional chart is calibrated at the original Narrow stops.
    if vector(half_ranges) == BASE:
        positional = reach.Chart.bind(physical).point(tip)
        if positional == "NO" and full == "YES":
            raise ValueError("contradictory pointing and reach certificates")
    else:
        positional = "OPEN"
    proof = None
    if full != "YES" and positional == "OPEN":
        request = admits(physical).query(tip)
        for ray in ([1,0,0], [-1,0,0], [0,0,1], [0,0,-1], [0,1,0], [0,-1,0]):
            packet = heading(request, ray)
            if packet["strict_status"] == "YES" and verify_heading(request, ray, packet):
                positional = "YES"
                proof = {"ray": ray, "heading": packet}
                break
    result = {"arm": arm, "physical_id": query["task"]["physical_id"],
              "half_ranges_deg": list(map(str, vector(half_ranges))), "tip": list(map(str, tip)),
              "full_pointing": full, "reach": "YES" if full == "YES" else positional,
              "reach_basis": "full-pointing" if full == "YES" else
                             "reach-chart" if vector(half_ranges) == BASE else "no-witness-found",
              "pointing_basis": query["method"] if query["prior"] is None else "earlier-solver"}
    if proof is not None:
        result.update(reach_basis="verified-heading", reach_ray=proof["ray"])
    if include_proof:
        result["reach_heading"] = proof
        result["record"] = query
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arm", choices=sorted(ARMS), required=True)
    p.add_argument("--stops", nargs=3, metavar=("SHOULDER", "SWIVEL", "BEND"), default=BASE)
    p.add_argument("--tip", nargs=3, metavar=("X", "Y", "Z"), required=True)
    p.add_argument("--proof", action="store_true")
    args = p.parse_args()
    try:
        result = answer(args.arm, args.stops, args.tip, args.proof)
    except (ValueError, ArithmeticError) as error:
        p.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
