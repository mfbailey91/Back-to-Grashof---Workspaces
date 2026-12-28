"""Verify use of stored endpoint cut vectors and preserve uncapped signed sites."""
from __future__ import annotations

import argparse
import copy
import json
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from run_uru_02f import request

from grashof_workspace.pointing_families.uru_02f.request import FIVE_STOP_DEGREES, Request, encoded
from grashof_workspace.pointing_families.uru_02f1 import atlas
from grashof_workspace.pointing_families.uru_02f1.atlas_verify import verify_site
from grashof_workspace.pointing_families.uru_02f1.endpoints import prepare_atlas, reopen_prepared


def exercise_cache() -> dict:
    abc = 1., 1., .25
    points = (Request.create(abc, (0., 0., 1.0)), Request.create(abc, (0., 0., 1.2)))
    builder_count = Counter()

    def instrument(request_):
        artifact = prepare_atlas(request_)
        builder_count["calls"] += 1
        builder_count["computed_vectors"] += len(artifact.rows)
        return artifact

    def forbidden(_request):
        raise RuntimeError("endpoint rebuild on a declared warm execution")

    with patch.object(atlas, "prepare_atlas", instrument):
        disabled = [atlas.search_atlas(q, prepared=None) for q in points]
    disabled_counters = dict(builder_count)
    builder_count.clear()
    cold = instrument(points[0])
    wire = encoded(cold.as_dict())
    reopened = reopen_prepared(points[1], json.loads(wire))
    with patch.object(atlas, "prepare_atlas", forbidden):
        warm = [atlas.search_atlas(q, prepared=cold) for q in points]
        from_wire = [atlas.search_atlas(q, prepared=reopened) for q in points]
    if not disabled == warm == from_wire:
        raise ValueError("semantic divergence between independent and reused endpoint cuts")
    changes = {
        "stop": Request.create(abc, (0,0,1.2), stops=((-59,60), *FIVE_STOP_DEGREES[1:])),
        "sign": Request.create(abc, (0,0,1.2), signs=(-1,1,1,1,1)),
        "offset": Request.create(abc, (0,0,1.2), offsets=(1,0,0,0,0)),
        "angle_unit": Request.create(abc, (0,0,1.2), units="radians",
                                      stops=((-.9,.9),(-2,2),(.2,2.3),(-2,2),(-2,2))),
        "link": Request.create((1,1,.26), (0,0,1.2)),
    }
    stale = {}
    for name, req in changes.items():
        try:
            reopen_prepared(req, cold.as_dict())
        except ValueError as exc:
            stale[name] = str(exc)
        else:
            raise ValueError(f"stale {name} cache passed")
    altered = copy.deepcopy(cold.as_dict())
    altered["cut_vectors"][0][2] = "0"
    try:
        reopen_prepared(points[0], altered)
    except ValueError as exc:
        stale["substituted vector"] = str(exc)
    else:
        raise ValueError("substituted endpoint vector passed")
    return {"schema":"uru.02f1.used-endpoint-cache.v1", "artifact":cold.as_dict(),
            "points":[q.as_dict() for q in points], "disabled":disabled_counters,
            "cold":dict(builder_count), "warm_search_rebuilds":0, "reopened_search_rebuilds":0,
            "bytes_loaded":len(wire), "avoided_direction_vectors_per_warm_query":len(cold.rows),
            "all_records_identical":True, "stale_rejected":stale, "target_geometry":"projected coefficients and event order per point"}


def inventory(row: dict) -> dict:
    physical = request(row)
    actual = atlas.search_atlas(physical, inventory=True)
    kept = Counter()
    for found in actual["inventory"]:
        packet = {**actual, **found}
        verify_site(physical, packet)
        kept[tuple(found["site"]["signs"])] += 1
    displayed = Counter(tuple(r["site"]["signs"]) for r in actual["alternatives"])
    def labels(c):
        return {"".join({-1:"-",0:"0",1:"+"}[i] for i in sig):n for sig,n in sorted(c.items())}
    return {"schema":"uru.02f1.uncapped-signed-inventory.v1", "physical":physical.as_dict(),
            "patterns_independently_checked":labels(kept), "patterns_displayed":labels(displayed),
            "evidence":actual}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    for name, value in (("cache", exercise_cache()),
                        ("inventory", inventory(json.loads(args.input.read_bytes())))):
        (args.output / f"{name}.json").write_bytes(encoded(value))


if __name__ == "__main__":
    main()
