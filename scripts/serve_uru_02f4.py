#!/usr/bin/env python3
"""Serve the native 02F.4 atlas and retain the inherited pointwise routes."""
from __future__ import annotations

import argparse
import threading
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy
from grashof_workspace.pointing_families.uru_02f4 import spatial

from serve_uru_02f3 import Handler as PointwiseHandler, Laboratory


class AtlasPointwise(Pointwise):
    def derived_claims(self, q):
        checked = spatial.evaluate(q)
        if not spatial.verify(q, checked):
            raise ValueError("spatial evidence did not reopen")
        if checked["status"] in {"YES", "NO"}:
            return [{"kind": "spatial", "proof": checked}]
        return []


class Handler(PointwiseHandler):
    def point_engine(self, path):
        if path.startswith("/api/02f4/"):
            return self.server.atlas_points
        return super().point_engine(path)

    def is_point_route(self, path):
        return path.startswith("/api/02f4/") or super().is_point_route(path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lab", type=Path, required=True)
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--grids",type=Path,help="reopen exact atlas associations on study import")
    p.add_argument("--cells",type=int,default=192)
    p.add_argument("--general-cover",action="store_true")
    p.add_argument("--no-refine",action="store_true")
    p.add_argument("--no-probes",action="store_true")
    args = p.parse_args()
    policy=FullPolicy(cells=args.cells,use_family=not args.general_cover,use_obstructions=not args.general_cover,
                      use_probes=not args.no_probes,auto_refine=not args.no_refine)
    if not (args.lab/"index.html").is_file():
        raise ValueError("select the prepared Pointing Lab with its atlas assets")
    with Laboratory(("127.0.0.1", args.port), args.lab) as service:
        service.RequestHandlerClass = Handler
        service.pointwise = Pointwise()
        service.atlas_points = AtlasPointwise(policy)
        inferred=args.lab.resolve().parent.parent/"grids"
        service.atlas_grids=args.grids or (inferred if inferred.is_dir() else None)
        service.map_slot = threading.BoundedSemaphore(1)
        print(f"http://127.0.0.1:{service.server_port}/index.html?lab=v2&family=A&workspace=limited&experiment=02f4",
              flush=True)
        try:
            service.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
