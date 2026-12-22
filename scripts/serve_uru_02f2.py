#!/usr/bin/env python3
"""Serve the existing Pointing Lab and checked URU 02F2 calculations on loopback."""
from __future__ import annotations

import argparse
import errno
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f2.bank import GridBank
from grashof_workspace.pointing_families.uru_02f2.engine import Engine, Grid, grid_rows

ROOT = Path(__file__).resolve().parents[1]
API = "/api/02f2/"


class Laboratory(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, root, *, cache=True, volumes=None):
        self.engine = Engine(cache)
        self.lab = root.resolve()
        self.bank = GridBank(volumes) if volumes is not None else None
        self.jobs = {}
        self.job_lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(4)
        super().__init__(address, LaboratoryHandler)


class LaboratoryHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(args[2].lab), **kwargs)

    def translate_path(self, raw):
        path = unquote(urlsplit(raw).path)
        # Both the repository-relative Lab URL and the short local URL keep the
        # same document and asset links.
        prefix = "/docs/paper/interactive/pointing_lab/"
        if path.startswith(prefix):
            path = "/" + path[len(prefix):]
        candidate = Path(super().translate_path(path))
        return str(candidate if candidate.resolve().is_relative_to(self.server.lab)
                   else self.server.lab / ".unavailable")

    def list_directory(self, path):
        del path
        self.send_error(404)
        return None

    def admitted_origin(self):
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        return self.headers.get("Host") in hosts and self.headers.get("Origin") in (
            None, *(f"http://{host}" for host in hosts))

    def reply(self, status, item):
        raw = encoded(item)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        if not self.admitted_origin():
            self.send_error(403)
            return
        path = urlsplit(self.path).path
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16384 or self.headers.get_content_type() != "application/json":
                raise ValueError("send a JSON request of at most 16 KB")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("expected a JSON object")
            if path == API + "cancel":
                with self.server.job_lock:
                    job = self.server.jobs.get(data.get("job"))
                    if job:
                        job.set()
                self.reply(200, {"canceled": bool(job)})
                return
            if not self.server.slots.acquire(blocking=False):
                self.reply(429, {"error": "Calculation queue is busy"})
                return
            try:
                self.solve(path, data)
            finally:
                self.server.slots.release()
        except (ValueError, TypeError, KeyError, ArithmeticError) as error:
            self.reply(400, {"error": str(error)})
        except OSError as error:
            if error.errno not in {errno.EPIPE, errno.ECONNRESET}:
                raise

    def solve(self, path, data):
        revision = data.get("revision")
        if type(revision) is not int or not 0 <= revision <= 2**53-1:
            raise ValueError("supply the current integer revision")
        engine = self.server.engine
        if path == API + "point":
            record, bare = engine.point_pair(data["request"], binary64=data.get("numeric") == "binary64")
            self.reply(200, {"revision": revision, "selection": data.get("selection"), "record": record,
                             **({"position_record": bare} if bare is not None else {})})
            return
        if path != API + "grid":
            self.reply(404, {"error": "Unknown calculation endpoint"})
            return
        grid = Grid.create(data)
        start = data.get("start", 0)
        if type(start) is not int:
            raise ValueError("chunk start must be an integer")
        count = data.get("count", min(4096, grid.total - start))
        name = data.get("job")
        if name is not None and (not isinstance(name, str) or not 1 <= len(name) <= 64):
            raise ValueError("invalid calculation job")
        event = threading.Event()
        if name is not None:
            with self.server.job_lock:
                if name in self.server.jobs:
                    raise ValueError("calculation job already active")
                self.server.jobs[name] = event
        try:
            cached = self.server.bank.select(grid,start,count) if self.server.bank else None
            rows = grid_rows(engine, grid, start, count, event.is_set) if cached is None else cached
        finally:
            with self.server.job_lock:
                if name is not None:
                    self.server.jobs.pop(name, None)
                canceled = event.is_set()
        self.reply(200, {"revision": revision, "job": name, "grid": grid.metadata(), "start": start,
                         "rows": rows, "complete": start+len(rows) == grid.total, "canceled": canceled,
                         "source": "live" if cached is None else "sealed-grid"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--lab", type=Path, default=ROOT/"docs/paper/interactive/pointing_lab")
    parser.add_argument("--uncached", action="store_true")
    parser.add_argument("--volumes", type=Path, help="optional sealed grid bank")
    args = parser.parse_args()
    if not (args.lab/"index.html").is_file():
        raise ValueError("select the existing Pointing Lab directory")
    with Laboratory(("127.0.0.1", args.port), args.lab, cache=not args.uncached, volumes=args.volumes) as server:
        port = server.server_port
        print(f"http://127.0.0.1:{port}/index.html?lab=v2&family=A&workspace=limited&experiment=02f2", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
