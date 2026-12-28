#!/usr/bin/env python3
"""Serve the opt-in 02F.5B atlas and Pointing Lab without changing older routes."""
from __future__ import annotations

import argparse
from pathlib import Path
import threading

from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise as BasePointwise
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise
from serve_uru_02f4 import AtlasPointwise
from serve_uru_02f5 import OrderedPointwise
from serve_uru_02f5a import Handler as PreviousHandler, Laboratory, SuccessorPointwise


class Handler(PreviousHandler):
    def point_engine(self,path):
        if path.startswith("/api/02f5b/"):
            return self.server.spatial_points
        return super().point_engine(path)

    def is_point_route(self,path):
        return path.startswith("/api/02f5b/") or super().is_point_route(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab",type=Path,required=True)
    parser.add_argument("--grids",type=Path)
    parser.add_argument("--port",type=int,default=0)
    args=parser.parse_args()
    if not (args.lab/"index.html").is_file():
        parser.error("select the prepared native Lab root")
    with Laboratory(("127.0.0.1",args.port),args.lab) as service:
        service.RequestHandlerClass=Handler
        service.pointwise=BasePointwise()
        service.atlas_points=AtlasPointwise()
        service.ordered_points=OrderedPointwise()
        service.successor_points=SuccessorPointwise()
        service.spatial_points=Pointwise(coupled=True)
        service.atlas_grids=args.grids
        service.map_slot=threading.BoundedSemaphore(1)
        print(f"http://127.0.0.1:{service.server_port}/index.html?lab=v2&family=A&workspace=limited&experiment=02f4&research=02f5b",
              flush=True)
        try:
            service.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=="__main__":
    main()
