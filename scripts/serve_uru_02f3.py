#!/usr/bin/env python3
"""Serve the original Pointing Lab and the pointwise Work 02F.3 endpoints."""
from __future__ import annotations

import argparse
import json
import threading
from urllib.parse import urlsplit
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded

from serve_uru_02f2 import Laboratory, LaboratoryHandler
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy
from grashof_workspace.pointing_families.uru_02f3.transfers import (
    COMPACT_STUDY, canonical as open_canonical, check_study, compact_point, same_display, selected_ray,
)

ROOT = Path(__file__).resolve().parents[1]


def canonical(record):
    # JSON numbers passed through browser objects can lose their signed proof bytes.
    return encoded(record).decode("utf-8")


def point_wire(record):
    return {**record, "point_record_json":canonical(record),
            "effective_full_json":canonical(record["effective_full"]),
            "study_point_json":canonical(compact_point(record))}


class Handler(LaboratoryHandler):
    timeout = 15

    def is_point_route(self, path):
        return path.startswith("/api/02f3/")

    def point_engine(self, path):
        return self.server.pointwise

    def do_POST(self):
        path = urlsplit(self.path).path
        if not (self.is_point_route(path) and path.endswith("/evidence")):
            return super().do_POST()
        if not self.admitted_origin():
            self.send_error(403)
            return
        if not self.server.slots.acquire(blocking=False):
            self.reply(429,{"error":"Evidence verification queue is busy"})
            return
        try:
            size=int(self.headers.get("Content-Length","0"))
            if size>2*1024*1024:
                self.close_connection=True
                self.reply(413,{"error":"Evidence exceeds the 2 MiB live transfer limit."})
                return
            if size<=0:
                raise ValueError("empty evidence transfer")
            if self.headers.get("Content-Type","").split(";",1)[0]!="application/json":
                raise ValueError("expected an application/json evidence attachment")
            body=self.rfile.read(size)
            if len(body)!=size:
                self.close_connection=True
                raise ValueError("incomplete evidence transfer")
            data=json.loads(body)
            if not isinstance(data,dict) or set(data) not in (
                    {"numeric","study"},{"request","numeric","evidence"},{"request","numeric","evidence","study"}):
                raise ValueError("invalid evidence attachment fields")
            numeric=data["numeric"]
            if numeric not in {"binary64","exact"}:
                raise ValueError("invalid numeric convention")
            request=data.get("request")
            attachment=data.get("evidence")
            association="absent"
            if "study" in data:
                checked=check_study(data["study"],grids=getattr(self.server,"atlas_grids",None),
                                    binary64=numeric=="binary64")
                actual=checked["physical"]
                if "request" in data:
                    physical=lambda r:{k:v for k,v in r.items() if k!="heading"}
                    if (data["study"]["schema"]==COMPACT_STUDY
                            or not same_display(physical(actual),physical(request))
                            or selected_ray(actual)!=selected_ray(request)
                            or attachment!=data["study"]["evidence"].get("sphere_json")):
                        raise ValueError("study and import request differ")
                request=actual
                attachment=checked["sphere"]
                association=checked["atlas_scope"]
            elif isinstance(attachment,str):
                attachment=open_canonical(attachment)
            answer=self.point_engine(path).import_evidence(request,numeric=="binary64",attachment)
            self.reply(200, {"record": {**answer, "effective_full_json": canonical(answer)}, "atlas_scope":association})
        except (ArithmeticError, AttributeError, KeyError, OSError, RecursionError, TypeError, ValueError):
            self.reply(400,{"error":"Physical identity or attached proof did not reopen."})
        finally:
            self.server.slots.release()

    def solve(self, path, data):
        if not self.is_point_route(path):
            return super().solve(path,data)
        revision = data.get("revision")
        if type(revision) is not int or not 0<=revision<=2**53-1:
            raise ValueError("supply the current integer revision")
        binary64 = data.get("numeric")=="binary64"
        source = data["request"]
        engine = self.point_engine(path)
        route = path.rsplit("/",1)[1]
        output = {"revision":revision,"selection":data.get("selection")}
        if route=="point":
            answer,bare = engine.point(source,binary64)
            output["record"] = point_wire(answer)
            if bare is not None:
                output["position_record"] = point_wire(bare)
        elif route=="map":
            job = data.get("job")
            if not isinstance(job,str) or not 1<=len(job)<=64:
                raise ValueError("invalid pointwise map job")
            if not self.server.map_slot.acquire(blocking=False):
                output["record"] = {"status":"UNCOMPUTED","reason":"Another sphere map is being checked."}
                self.reply(200,output)
                return
            event = threading.Event()
            with self.server.job_lock:
                if job in self.server.jobs:
                    self.server.map_slot.release()
                    raise ValueError("pointwise map job already active")
                self.server.jobs[job] = event
            try:
                output["record"] = engine.map(source,binary64,data.get("branch","union"),
                                              {"cells":data.get("cells",192),"depth":data.get("depth",5)},
                                              interrupted=event.is_set)
            finally:
                with self.server.job_lock:
                    self.server.jobs.pop(job,None)
                self.server.map_slot.release()
        elif route=="circle":
            from grashof_workspace.pointing_families.uru_02f3.circles import circle, verify_circle

            authored,q = engine.problem(source,binary64)
            full = engine.effective(q,engine.position_packet(authored))
            if data.get("effective_id") is not None and full["calculation_id"]!=data["effective_id"]:
                raise ValueError("circle request no longer has the active sphere identity")
            output["effective_id"]=full["calculation_id"]
            alpha = data["azimuth"]
            record = circle(q,alpha,full)
            if not verify_circle(q,alpha,record,full):
                raise ValueError("section proof did not reopen")
            output["record"] = record
        else:
            self.reply(404,{"error":"Unknown pointwise endpoint"})
            return
        if route in {"map", "circle"}:
            record = output["record"]
            output["record"] = {**record, "record_json": canonical(record)}
        self.reply(200,output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int, default=8765)
    parser.add_argument("--lab",type=Path,default=ROOT/"docs/paper/interactive/pointing_lab")
    parser.add_argument("--cells",type=int,default=192,help="initial sphere-cover cell budget")
    parser.add_argument("--general-cover",action="store_true",help="disable analytical full-sphere shortcuts")
    parser.add_argument("--no-refine",action="store_true",help="keep the 192-cell stage")
    parser.add_argument("--no-probes",action="store_true",help="disable proposed directional probes")
    args = parser.parse_args()
    if not (args.lab/"index.html").is_file():
        raise ValueError("select the existing Pointing Lab directory")
    with Laboratory(("127.0.0.1",args.port),args.lab) as service:
        service.RequestHandlerClass = Handler
        service.pointwise = Pointwise(FullPolicy(cells=args.cells, use_family=not args.general_cover,
                                                  use_obstructions=not args.general_cover,
                                                  auto_refine=not args.no_refine, use_probes=not args.no_probes))
        service.map_slot = threading.BoundedSemaphore(1)
        print(f"http://127.0.0.1:{service.server_port}/index.html?lab=v2&family=A&workspace=limited&experiment=02f3",flush=True)
        try:
            service.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=="__main__":
    main()
