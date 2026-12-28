"""Read verified grid shards for matching live queries."""
from __future__ import annotations

import json
from collections import OrderedDict
from pathlib import Path
from threading import Lock

from ..uru_02f.request import digest, encoded
from .engine import Grid


def read(path):
    return json.loads(path.read_bytes())


class GridBank:
    def __init__(self, root: Path):
        self.root = root.resolve()
        reg, seal = read(self.root/"registration.json"), read(self.root/"seal.json")
        if digest(reg["specs"]) != seal["registry"] or set(reg["specs"]) != set(seal["datasets"]):
            raise ValueError("unsealed grid bank")
        self.by_grid = {}
        for name,spec in reg["specs"].items():
            g = Grid.create(spec)
            m = g.metadata()
            if g.axis != "volume" or not name.replace("-", "").isalnum():
                raise ValueError("invalid volume bank case")
            recorded = reg["metadata"][name]
            if recorded.get("grid_calculation_id") != m["grid_calculation_id"]:
                raise ValueError("stale volume calculation version; use the frozen bank only as historical evidence")
            if encoded(m) != encoded(recorded) or g.total != seal["datasets"][name]["rows"]:
                raise ValueError("volume bank metadata changed")
            self.by_grid[m["grid_id"]] = (name,g,m,seal["datasets"][name]["shards"])
        self.memo = OrderedDict()
        self.lock = Lock()

    def _chunk(self, source, start):
        name, grid, meta, ledger = source
        tag = f"{start:06d}.json"
        with self.lock:
            key=(name,tag)
            if key in self.memo:
                self.memo.move_to_end(key)
                return self.memo[key]
            item=read(self.root/name/tag)
            rows=item["rows"]
            if (item["grid_id"] != meta["grid_id"] or item["start"] != start
                    or len(rows) != min(grid.n**2,grid.total-start)
                    or digest(rows) != item["sha256"] or ledger[tag] != item["sha256"]):
                raise ValueError("changed volume bank shard")
            if any(r["index"] != i or r["profile_id"] != meta["profile_id"]
                   or encoded(r["p"]) != encoded(grid.point(i)["p"]) for i,r in enumerate(rows,start)):
                raise ValueError("misplaced volume bank record")
            self.memo[key]=rows
            if len(self.memo)>48:
                self.memo.popitem(last=False)
            return rows

    def select(self, query, start, count):
        if type(start) is not int or type(count) is not int or not 0 <= start < query.total or not 1 <= count <= 4096 or start+count>query.total:
            raise ValueError("invalid grid chunk")
        volume=Grid.create({**query.source, "axis":"volume","n":query.n,"span":query.span})
        source=self.by_grid.get(volume.metadata()["grid_id"])
        if source is None:
            return None
        axis=query.axis
        if axis!="volume" and type(query.offset) is not float:
            return None
        fixed=query.values.index(query.offset) if axis!="volume" and query.offset in query.values else None
        if axis!="volume" and fixed is None:
            return None
        n=query.n
        response=[]
        for i in range(start,start+count):
            index=i
            if axis!="volume":
                coords=[i%n, i//n]
                coords.insert("xyz".index(axis),fixed)
                index=coords[0]+n*(coords[1]+n*coords[2])
            remainder=index%(n*n)
            row=self._chunk(source,index-remainder)[remainder]
            if encoded(row["p"]) != encoded(query.point(i)["p"]):
                raise ValueError("section and volume coordinates differ")
            response.append(row if axis=="volume" else {**row,"index":i})
        return response
