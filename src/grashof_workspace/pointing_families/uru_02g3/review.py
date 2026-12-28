"""Recover the two reviewed 02G.2 failures and compare the serialized successor."""
import csv
from dataclasses import dataclass
from fractions import Fraction as Q
import json
from pathlib import Path

from ..uru_02f5e.registry import physical_id
from ..uru_02f5g.scope import ARMS, admits, profile
from ..uru_02g2 import dependencies, records
from ..uru_02g2.geometry_readback import edge_rows, observe_layer
from ..uru_02g2.topology_reader import read_coupled

BASE = "c9719c1900a5fbffc39cb4061fdc1cd30c74589a"
BRANCH = "codex/uru-02g3-rear-seam-topology"
CASE = "02-typical90"
LAYER = "FL"
PROFILE = "G-02-160-150-150"
ADVERSE = (
    "81c6d859d4e951de342f5a23d20b1b9f6ed51802f6f85883f8b3224316c9ed4e",
    "72b14ab5698b8eb1f0f1e17889b752f2cae818622b8d77be1d457b918c21d905",
)
PARENT_STAGES = {
    "D05": "c18e5c44cee318025d075077c7759d50d022e850b88916c8cea1b691033ab18c",
    "D07": "f2107807fde52fe326f216f2f30d009b4c6ed833abaa68500af1db856d275e30",
    "D08": "85ed8e21ec23cb24422202537d68e08f5f99fab98b1103aa6d7c5f335443a841",
}


@dataclass(frozen=True)
class Review:
    previous: Path
    kit: Path
    pins: dict
    physical: dict

    def member(self, stage, name):
        path = records.member(self.previous / "stages" / stage, name)
        if self.pins[stage]["files"].get(name) != records.sha(path):
            raise ValueError(f"02G.2 {stage} evidence member changed: {name}")
        return path

    def parent_wires(self, level):
        key = f"{CASE}-{LAYER}-L{level}"
        return key, {fmt: self.member("D05", f"assets/{key}.{suffix}")
                     for fmt, suffix in (("JS", "js"), ("OBJ", "obj"))}

    def registered_edges(self):
        rows = [row for row in edge_rows(self.kit) if (row["case"], row["layer"]) == (CASE, LAYER)]
        if len(rows) != 118 or any(row["physical_id"] != physical_id(self.physical) for row in rows):
            raise ValueError("review edge roster detached from the physical mechanism")
        return rows


def open_review(previous, kit):
    checksum = records.sha(records.member(kit, "SHA256SUMS"))
    if checksum != dependencies.KIT_LEDGER:
        raise ValueError("wrong 02G.2 review kit")
    dependencies.ledger(kit)
    pins = {}
    for stage, expected in PARENT_STAGES.items():
        file = records.member(previous / "stages" / stage, "stage.json")
        if records.sha(file) != expected:
            raise ValueError(f"incorrect verified 02G.2 stage identity: {stage}")
        pins[stage] = records.unseal(records.read(file))
        if records.digest(pins[stage]["science"]) != pins[stage]["science_sha256"]:
            raise ValueError(f"incorrect 02G.2 science digest: {stage}")
    row = records.read(kit / "contracts/atlas_profiles.json")[CASE]
    physical = row["physical"]
    if physical_id(physical) != row["physical_id"]:
        raise ValueError("wrong physical model")
    return Review(previous, kit, pins, physical)


def mesh_screen(review, paths, key):
    """Reuse the exact serialized edge reader and keep finite scoring separate."""
    rows = review.registered_edges()
    observations, audits = observe_layer((rows, review.physical, paths, key))
    expected = {row["edge_id"]: row for row in rows}
    if any(physical != frozen or physical == "OPEN"
           for row in audits for _, physical, frozen in row["grades"]):
        raise ValueError("independent physical reference conflicts with the preregistered controls")
    result = {}
    for fmt, wire in observations.items():
        failures, opened, additional = [], [], []
        for record in wire:
            row = expected[record["edge_id"]]
            observed = [grade for _, grade in record["samples"]]
            probes = row["probes"]
            grades = [p["grade"] for p in probes]
            t = [Q(p["t"]) for p in probes]
            roots = list(map(Q, record["crossings"]))
            crossing_counts = [sum(lo < root < hi for root in roots)
                               for lo, hi in zip(t[:-1], t[1:], strict=True)]
            signs = [int(a != b) for a, b in zip(grades[:-1], grades[1:], strict=True)]
            if any(a != b and a != "OPEN" for a, b in zip(observed, grades, strict=True)):
                failures.append(record["edge_id"])
            elif record["status"] == "OPEN" or "OPEN" in observed or set(t).intersection(roots):
                opened.append(record["edge_id"])
            elif any(count % 2 != sign for count, sign in zip(crossing_counts, signs, strict=True)):
                failures.append(record["edge_id"])
            elif sum(crossing_counts) > sum(signs):
                additional.append(record["edge_id"])
        result[fmt] = {"checked": len(wire), "pass": len(wire) - len(failures) - len(opened),
                       "fail": failures, "open": opened, "extra_crossings": additional}
    return {"results": result, "observations": observations, "physical_checks": audits}


def adverse_edges(review):
    items = {row["edge_id"]: row for row in review.registered_edges()}
    return [items[key] for key in ADVERSE]


def reopen_baseline(review):
    model = admits(profile(ARMS["02"], (160, 150, 150)))
    with review.member("D07", "topology.csv").open(newline="") as stream:
        entry = next(row for row in csv.DictReader(stream) if row["profile"] == PROFILE)
    if entry["physical_id"] != model.identity or entry["decision"] != "PARTIAL":
        raise ValueError("baseline topology scope changed")
    packets = (records.unseal(json.loads(line)) for line in
               review.member("D07", "bands.jsonl").read_text().splitlines())
    blocked = next(row for row in packets if row["physical_id"] == model.identity)
    topology = read_coupled(model, blocked["packet"])

    key, paths = review.parent_wires(3)
    screen = mesh_screen(review, paths, key)
    if any(set(row["fail"]) != set(ADVERSE) or row["open"] for row in screen["results"].values()):
        raise ValueError("did not reproduce both registered defects on the reviewed wires")
    for fmt, leaf in (("JS", "edges_js.jsonl"), ("OBJ", "edges_obj.jsonl")):
        historical = [row for line in review.member("D08", leaf).read_text().splitlines()
                      if (row := json.loads(line))["case"] == CASE and row["layer"] == LAYER]
        if any(records.encoded(a) != records.encoded(b) for a, b in
               zip(historical, screen["observations"][fmt], strict=True)):
            raise ValueError(f"baseline wire replay differs from D08: {fmt}")
    return {"schema": "uru.02g3.baseline.v1", "source": BASE, "parent_stage_files": PARENT_STAGES,
            "seam": screen, "topology": {"profile": PROFILE, "physical_id": model.identity,
                                        "decision": "PARTIAL", "reader": topology}}
