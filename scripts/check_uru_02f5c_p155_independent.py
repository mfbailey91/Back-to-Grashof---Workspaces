#!/usr/bin/env python3
"""Independently reopen the three scoped P155 geometric claims and compare domains."""
from argparse import ArgumentParser
from pathlib import Path
from grashof_workspace.pointing_families.uru_02f5c.boundary import domain, profile
from grashof_workspace.pointing_families.uru_02f5c.independent_p155 import replay_scope
from uru_02f5b_spatial import write

p=ArgumentParser(description=__doc__)
p.add_argument("--out",required=True,type=Path)
a=p.parse_args()
q=profile()
out = []
for label in ("positive-X","negative-X-strip","negative-X-infimum"):
    first = domain(q,label)
    second = replay_scope(q,label)
    if first is None or second is None or first["scope"]!=second["scope"] or first["profile"]!=second["physical_profile"]:
        raise ValueError("independent physical scope mismatch")
    out.append({"scope":label,"primary":first["sha256"],"independent":second})
write(a.out,out)
print("Reopened three P155 scalar domains with an independent geometric derivation.")
