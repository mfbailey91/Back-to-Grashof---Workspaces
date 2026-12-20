#!/usr/bin/env python3
"""Serve the opt-in 02F.5A investigation and the existing Pointing Lab routes."""
from __future__ import annotations

import argparse
from pathlib import Path
import threading

from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise
from grashof_workspace.pointing_families.uru_02f3.full import _pack
from grashof_workspace.pointing_families.uru_02f5.spatial import evaluate
from grashof_workspace.pointing_families.uru_02f5.verify import verify
from grashof_workspace.pointing_families.uru_02f5a import contact, reversal
from grashof_workspace.pointing_families.uru_02f5a.independent import verify_reversal

from serve_uru_02f4 import AtlasPointwise
from serve_uru_02f5 import Handler as OrderedHandler, Laboratory, OrderedPointwise


class SuccessorPointwise(OrderedPointwise):
    def calculate_full(self,q):
        if self.policy.use_family and self.policy.use_obstructions:
            previous=evaluate(q)
            if not verify(q,previous):
                raise ValueError("ordered-link proof did not reopen")
            obstruction=reversal.point(q)
            if obstruction is not None:
                if not verify_reversal(q,obstruction) or previous["status"]=="YES":
                    raise ValueError("reversal proof did not reopen or contradicts ordered-link evidence")
                return _pack(q,self.policy,"NO","reversal-obstruction",obstruction,
                             obstruction["missing_ray"],obstruction["missing_direction"])
            if previous["status"] in {"YES","NO"}:
                return _pack(q,self.policy,previous["status"],"ordered-link-geometry",previous,
                             previous["missing_ray"],previous["missing_direction"])
            obstruction=contact.find(q) if self.policy.use_probes else None
            if obstruction is not None:
                if not contact.verify(q,obstruction):
                    raise ValueError("contact exclusion did not reopen")
                return _pack(q,self.policy,"NO","contact-ray-exclusion",obstruction,
                             obstruction["missing_ray"],obstruction["missing_direction"])
        return AtlasPointwise.calculate_full(self,q)


class Handler(OrderedHandler):
    def point_engine(self,path):
        if path.startswith("/api/02f5a/"):
            return self.server.successor_points
        return super().point_engine(path)

    def is_point_route(self,path):
        return path.startswith("/api/02f5a/") or super().is_point_route(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab",type=Path,required=True)
    parser.add_argument("--grids",type=Path)
    parser.add_argument("--port",type=int,default=0)
    args=parser.parse_args()
    if not (args.lab/"index.html").is_file():
        parser.error("select the prepared native Lab")
    with Laboratory(("127.0.0.1",args.port),args.lab) as service:
        service.RequestHandlerClass=Handler
        service.pointwise=Pointwise()
        service.atlas_points=AtlasPointwise()
        service.ordered_points=OrderedPointwise()
        service.successor_points=SuccessorPointwise()
        service.atlas_grids=args.grids
        service.map_slot=threading.BoundedSemaphore(1)
        print(f"http://127.0.0.1:{service.server_port}/index.html?lab=v2&family=A&workspace=limited&experiment=02f4&research=02f5a",
              flush=True)
        try:
            service.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=="__main__":
    main()
