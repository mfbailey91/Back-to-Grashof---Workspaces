#!/usr/bin/env python3
"""Emit every exact physical key and one-to-many registered destination map."""
import argparse
from fractions import Fraction
from functools import lru_cache
import hashlib
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from uru_02f5b_spatial import file_hash, physical, physical_windows, read_json, seal, write
from uru_02f5c_reach import inventory, physical_groups, raw_request


@lru_cache(maxsize=32000)
def position_token(tick, denominator):
    return encoded({"arithmetic":"exact","value":str(Fraction(int(tick),denominator))}).rstrip()


def group_ids(group, points):
    source = group["source"]
    template = physical(raw_request(source,(0,0,0))).payload()
    template["geometry"]["target"] = "EXACT_PHYSICAL_TARGET"
    prefix, suffix = encoded(template).split(b'"EXACT_PHYSICAL_TARGET"')
    denominator = source["denominator"]

    def identity(point):
        target = b"[" + b",".join(position_token(int(v),denominator) for v in point) + b"]"
        return hashlib.sha256(prefix + target + suffix).digest()

    buffer = b"".join(identity(point) for point in points)
    values = np.frombuffer(buffer,dtype="V32")
    for index in {0,len(points)//2,len(points)-1}:
        if values[index].tobytes().hex()!=physical(raw_request(source,points[index])).identity:
            raise ValueError("vectorized exact identities differ from source protocol")
    return values


def register(windows, target, verify=False):
    groups = physical_groups(physical_windows(windows))
    if not verify:
        target.mkdir()
    records, total, unique = {}, 0, 0
    for g in groups:
        points, maps = inventory(g)
        identifiers=group_ids(g,points)
        if len(np.unique(identifiers))!=len(points):
            raise ValueError("repeated physical ID in canonical registry")
        group_data={"point_numerators":points,"physical_ids":identifiers,
                    **{grid["id"]:view for grid,view in zip(g["windows"],maps,strict=True)}}
        file = target/(g["key"]+".npz")
        if verify:
            with np.load(file,allow_pickle=False) as archived:
                if (set(archived.files)!=set(group_data)
                        or any(not np.array_equal(archived[k],v) for k,v in group_data.items())):
                    raise ValueError("registry identity or destination changed")
        else:
            np.savez_compressed(file,**group_data)
        records[g["key"]]={"source":g["source"],"grids":{grid["id"]:digest(grid) for grid in g["windows"]},
                           "records":len(points),"destination_count":sum(len(v) for v in maps),
                           "archive":file.name,"sha256":file_hash(file)}
        total+=records[g["key"]]["destination_count"]
        unique+=len(points)
    manifest=seal({"schema":"uru.02f5c.registry.v1","physical":file_hash(windows),"groups":records,
                   "unique":unique,"registrations":total,"frame":"XYZ model length",
                   "identity":"canonical physical request SHA-256 as contiguous 32-byte records",
                   "mapping":"X-fastest window flat index -> canonical group row"})
    if (total,unique)!=(1862211,1856226):
        raise ValueError("expected exact 19-window registry")
    if verify:
        if read_json(target/"manifest.json")!=manifest:
            raise ValueError("registry manifest differs from all recomputed requests")
    else:
        write(target/"manifest.json",manifest)
    print(f"Registered {total} destinations for {unique} exact requests, verify={verify}.",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--windows",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--verify",action="store_true")
    a=p.parse_args()
    register(a.windows,a.out,a.verify)


if __name__=="__main__":
    main()
