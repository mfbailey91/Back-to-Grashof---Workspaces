"""Physical-scoped interval preparation and independent table admission."""
from dataclasses import dataclass
from fractions import Fraction as Q
from json import loads
from pathlib import Path

from ..uru_02f.request import encoded
from ..uru_02f5e.registry import physical_id,read_registry
from ..uru_02f5f import scope,slabs,verify_edges,verify_topology
from ..uru_02f5f1 import point,verify_point
from ..uru_02g_atlas.run_state import inventory,read,reopen,seal,sha,write


SCHEMA="uru.02f5h.scoped-radial-table.v1"
POLICY={"basis":"radius-squared","atlas_units":"model","boundary":"closed-range-strict-open-failures",
        "sectors":[-1],"fallback":"exact-radius-then-independent"}
ROWS=20
PAD=Q(1,10**10)


def known_profiles(registry):
    return {r["arm"]:r["physical"] for r in read_registry(registry)["members"]
            if r["profile"]=="narrow" and r["arm"] in ("02","06","10")}


def code_digest():
    return sha(Path(__file__))


def prepare(registry,topology):
    rows=slabs.table_for(topology)
    profiles=known_profiles(registry)
    out={}
    for arm,physical in profiles.items():
        cover=topology["profiles"][arm]["cover"]
        metadata=verify_topology.reopen(physical,cover)
        out[arm]={"physical":physical,"physical_id":physical_id(physical),"topology":metadata["proof"],
                  "domain":metadata["radius"],"entries":rows["certified"][arm],"withheld":rows["withheld"][arm]}
    return seal({"schema":SCHEMA,"policy":POLICY,"source":code_digest(),"profiles":out})


@dataclass(frozen=True,slots=True)
class Table:
    arm: str
    physical_id: str
    wire: bytes

    def thaw(self):
        return loads(self.wire)


def load(table,registry,topology):
    body=reopen(table)
    if body["schema"]!=SCHEMA or body["policy"]!=POLICY or body["source"]!=code_digest():
        raise ValueError("wrong prepared evidence version, source or policy")
    physical=known_profiles(registry)
    if body["profiles"].keys()!=physical.keys():
        raise ValueError("prepared enrollment missing or moved")
    result={}
    for arm,rollback in physical.items():
        row=body["profiles"][arm]
        proof=verify_topology.reopen(rollback,topology["profiles"][arm]["cover"])
        if (physical_id(rollback)!=row["physical_id"] or physical_id(row["physical"])!=row["physical_id"]
                or row["topology"]!=proof["proof"] or row["domain"]!=proof["radius"]):
            raise ValueError("foreign geometry, stops or topology on prepared table")
        lower,upper=[tuple(map(Q,v)) for v in proof["radius"]]
        l,r=lower[1]**2+PAD,upper[0]**2-PAD
        knots=[l+(r-l)*Q(j,ROWS) for j in range(ROWS+1)]
        expected=set(zip(knots,knots[1:]))
        for gaps in row["withheld"]:
            window=tuple(map(Q,gaps))
            if window not in expected:
                raise ValueError("stale or overlapping prepared hold")
            expected.remove(window)
        entries=[]
        for candidate in row["entries"]:
            window=tuple(map(Q,candidate["radius_squared"]))
            if window not in expected:
                raise ValueError("duplicate, out of domain or shifted prepared interval")
            expected.remove(window)
            packet=candidate["edge_cover"]
            check=verify_edges.check(rollback["abc"],window,packet)
            shoulder=["0","3/10"] if arm=="06" else ["0","0"]
            if (check is None or (check["L"],check["U"])!=(candidate["L"],candidate["U"])
                    or candidate["B"]!=shoulder or candidate["topology_admission"]!=proof["proof"]):
                raise ValueError("invalid prepared interval envelope")
            entries.append(candidate)
        if expected:
            raise ValueError("prepared domain has undeclared gaps")
        result[arm]=Table(arm,row["physical_id"],encoded(entries))
    return result


def evaluate(query,table=None,*,topology=None):
    if table is not None and query.physical_id!=table.physical_id:
        raise ValueError("prepared interval cannot migrate to another physical profile")
    slabs=table.thaw() if table is not None and query.sector<0 else None
    receipt=point.classify(query,topology=topology,slabs=slabs)
    if not verify_point.verify(query,receipt,topology=topology):
        raise ValueError("prepared result failed independent exact-tip readback")
    return receipt


def batch(queries,table=None,*,topology=None):
    return [evaluate(q,table,topology=topology) for q in queries]


def run(destination,context):
    registry=context["release5e"]/"prepared/registry.json"
    top=read(context["release5f"]/"topology/topology_package.json")
    data=prepare(registry,top)
    table=load(data,registry,top)
    write(destination/"table.json",data)
    rows={key:len(value.thaw()) for key,value in table.items()}
    work={"profile_slabs":rows,"withheld":{arm:len(row["withheld"]) for arm,row in data["profiles"].items()}}
    return {"decision":"ACCEPT","summary":"Certified closed radius intervals on the original three physical profiles","work":work}


def verify(destination,context):
    registry=context["release5e"]/"prepared/registry.json"
    top=read(context["release5f"]/"topology/topology_package.json")
    reopened=load(read(destination/"table.json"),registry,top)
    return {"profiles":len(reopened),"intervals":sum(len(row.thaw()) for row in reopened.values())}
