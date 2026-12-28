"""Read back the B3 theorem on exact physical profiles from the published releases."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from grashof_workspace.pointing_families.limited_a_position import FiveStopFullPointingExclusion
from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.nominal import (
    display_ray,
    nominal_exclusion,
    verify_nominal,
    verify_nominal_profile,
)

SOURCE = Path(__file__).resolve().parents[1]


def read(path: Path):
    return json.loads(path.read_bytes())


def rows(parent_02f2: Path, parent_02f2a: Path):
    config = SOURCE / "configs/uru_02f2"
    for label, raw in sorted(read(config / "grids.json").items()):
        tip = (0, ".5", 1) if label.startswith("W") else ("6/5", "1/10", "1/2")
        yield f"grid:{label}", {**raw, "p": tip}
    for label, raw in sorted(read(SOURCE / "configs/uru_02f2a/position_regressions.json").items()):
        yield f"02f2a-named-position:{label}", raw
    for path, version in ((config / "studies.json", "02f2"), (parent_02f2a / "fixtures/study-controls.json", "02f2a")):
        for study in read(path):
            yield f"{version}-study:{study['label']}", study["input"]
    kit = parent_02f2 / "evidence/kit-inputs"
    for item in read(kit / "points.json"):
        yield f"02f2-public-probe:{item['id']}", item
    w = read(kit / "w_sections.json")
    for item in w["profiles"]:
        yield f"02f2-W-intervention:{item['id']}", {**item, "abc": w["abc"], "p": [w["x"], .5, 1]}


def audit(parent_02f2: Path, parent_02f2a: Path):
    evidence = []
    hypotheses = {}
    for label, authored in rows(parent_02f2, parent_02f2a):
        authored = {k:v for k,v in authored.items() if k in ("abc", "p", "stops", "angles")}
        q = physical_input(authored)
        previous = FiveStopFullPointingExclusion.from_profile(q.query.lengths, q.profile)
        proof = nominal_exclusion(q)
        if proof is not None:
            if not verify_nominal(q, proof):
                raise ValueError(f"new proof did not reopen for {label}")
            if not verify_nominal_profile(q, proof["profile"]):
                raise ValueError(f"mechanism-level proof did not reopen for {label}")
            signature = digest({"profile": q.physical_profile.key, "geometry": q.coordinates["lengths"]})
            hypotheses[signature] = {"geometry": authored["abc"], "proof": proof["profile"]}
        evidence.append({
            "case": label,
            "authored": authored,
            "physical_id": q.identity,
            "parent_five_stop_applicable": previous.applicable,
            "new_scope": "inherited-hypotheses-reverified" if proof and previous.applicable else
                         "proved-extension" if proof else "outside-nominal-theorem",
            "verdict": "NO" if proof else "OPEN",
            "exact_proof": proof,
            "display_ray": display_ray(proof["missing_ray"]) if proof else None,
        })
    return {"registered_controls": len(evidence),
            "readback_counts": dict(Counter(r["new_scope"] for r in evidence)),
            "mechanism_profiles": hypotheses,
            "records": evidence}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("parent-02f2", "parent-02f2a", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    evidence = audit(args.parent_02f2, args.parent_02f2a)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(evidence, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"rows": evidence["registered_controls"], "counts": evidence["readback_counts"],
                      "distinct_geometries_and_proven_profiles": len(evidence["mechanism_profiles"])}))
