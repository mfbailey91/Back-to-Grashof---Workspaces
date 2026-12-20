#!/usr/bin/env python3
"""Serve the opt-in ordered-link investigation alongside the original Lab routes."""
from __future__ import annotations

import argparse
from pathlib import Path
import threading

from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, _pack
from grashof_workspace.pointing_families.uru_02f5.spatial import evaluate
from grashof_workspace.pointing_families.uru_02f5.verify import verify

from serve_uru_02f4 import AtlasPointwise, Handler as AtlasHandler, Laboratory


class OrderedPointwise(AtlasPointwise):
    def calculate_full(self,q):
        if self.policy.use_family and self.policy.use_obstructions:
            proof=evaluate(q)
            if not verify(q,proof):
                raise ValueError("ordered-link certificate did not reopen")
            if proof["status"] in {"YES","NO"}:
                return _pack(q,self.policy,proof["status"],"ordered-link-geometry",proof,
                             proof["missing_ray"],proof["missing_direction"])
        return super().calculate_full(q)


class Handler(AtlasHandler):
    def point_engine(self,path):
        if path.startswith("/api/02f5/"):
            return self.server.ordered_points
        return super().point_engine(path)

    def is_point_route(self,path):
        return path.startswith("/api/02f5/") or super().is_point_route(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab",type=Path,required=True)
    parser.add_argument("--grids",type=Path)
    parser.add_argument("--port",type=int,default=0)
    args=parser.parse_args()
    if not (args.lab/"index.html").is_file():
        parser.error("select the prepared native Lab with its replay assets")
    with Laboratory(("127.0.0.1",args.port),args.lab) as service:
        service.RequestHandlerClass=Handler
        service.pointwise=Pointwise()
        service.atlas_points=AtlasPointwise()
        service.ordered_points=OrderedPointwise(FullPolicy())
        service.atlas_grids=args.grids
        service.map_slot=threading.BoundedSemaphore(1)
        print(f"http://127.0.0.1:{service.server_port}/index.html?lab=v2&family=A&workspace=limited&experiment=02f4&research=02f5",
              flush=True)
        try:
            service.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=="__main__":
    main()
