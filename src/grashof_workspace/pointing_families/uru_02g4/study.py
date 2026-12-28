"""Bindings and independent stage reports for the analytical 02G.4 study."""
from dataclasses import dataclass
from fractions import Fraction as Q
import json
from pathlib import Path

from ..uru_02f5e.typical_verify import read_point
from ..uru_02g2 import dependencies, records, triangles as V
from ..uru_02g3 import endpoints
from . import boundary, boundary_reader, fidelity, fresh

BASE = "079441db4357c4877be750c6aeea2ae6153aeafd"
BRANCH = "codex/uru-02g4-analytical-boundaries"
BRIEF_LEDGER = "d048891399fdce15006b1be989602eb49be63272ae85564ff93cd08803c17129"
PARENT_FILES = ("endpoints/endpoints.json", "endpoints/regressions.json", "verification/holdout.json",
                "family/topology.csv", "family/summary.json", "points/query-results.json", "reach_v2/reach.json")


@dataclass(frozen=True)
class Study:
    previous: Path
    integration: Path
    kit: Path
    brief: Path
    hashes: dict

    @property
    def units(self):
        return tuple(endpoints.inputs(self.previous, self.kit))

    @property
    def holdout(self):
        return records.unseal(records.read(self.integration / "verification/holdout.json"))


def open_study(previous, integration, kit, brief):
    if records.sha(records.member(brief, "SHA256SUMS")) != BRIEF_LEDGER:
        raise ValueError("02G.3 package ledger changed")
    hashes = dependencies.ledger(brief)
    for name in PARENT_FILES:
        if records.sha(records.member(integration, name)) != hashes[name]:
            raise ValueError(f"local 02G.3 release differs from the reviewed archive: {name}")
    return Study(previous, integration, kit, brief, {name: hashes[name] for name in PARENT_FILES})


def parent_events(pinned):
    values = [json.loads(line) for line in pinned.member("D05", "event_brackets.jsonl").read_text().splitlines()]
    rows = {v["edge_id"]: v for v in values}
    if len(rows) != len(values) or len(rows) != 396:
        raise ValueError("historical event roster changed")
    return rows


def requests(study):
    for pinned, case, physical, group in study.units:
        events = parent_events(pinned)
        for row in group:
            cut = endpoints.physical_cut(physical, row, events[row["edge_id"]])
            yield case, physical, "registered", row["edge_id"], cut
        for row, cut in fidelity.holdout_rows(study.holdout, case, physical):
            yield case, physical, "frozen-holdout", row["edge_id"], cut
    for _, case, physical, _ in study.units:
        for key, cut in contact_controls(case, physical):
            yield case, physical, "rear-singleton", key, cut


def contact_controls(case, physical):
    if case not in ("02-typical90", "06-typical90"):
        return
    a, b, c = map(Q, physical["abc"])
    for sign in (-1, 1):
        point = (c-b, Q(0), sign*a)
        p = V.subtract(point, (0, 0, c/2))
        q = V.add(point, (0, 0, c/2))
        probes = {Q(0): "NO", Q(1, 2): "YES", Q(1): "NO"}
        if any(read_point(physical, V.segment_point(p, q, t))[1] != grade for t, grade in probes.items()):
            raise ValueError("independent physical contact control failed")
        yield f"reflection:{sign}", (p, q, probes, [(Q(1, 2), Q(1, 2))])


def root_intersections(packet):
    roots = []
    for row in packet["intervals"]:
        if row["dimension"] != 1 or not row["closed"]:
            raise ValueError("unsupported physical interval")
        for kind in ("start", "finish"):
            bounds = tuple(map(Q, row[kind]))
            if bounds not in ((0, 0), (1, 1)):
                roots.append(bounds)
    return sorted(set(roots))


def evaluate_cut(physical, case, stratum, key, cut, saved=None):
    p, q, probes, expected = cut
    packet = boundary.cut(physical, p, q) if saved is None else saved
    if V.vector(packet["start"]) != p or V.vector(packet["finish"]) != q:
        raise ValueError("detached direction or coordinates in cut record")
    checked = boundary_reader.reopen(physical, packet)
    if checked["status"] != "ACCEPT":
        raise ValueError(f"{case} {stratum} {key}: incomplete analytical cut")
    if stratum == "rear-singleton":
        contacts = checked["contacts"]
        if checked["intervals"] or len(contacts) != 1 or contacts[0]["parameter"] != ["1/2", "1/2"]:
            raise ValueError("lost or thickened exact contact")
    else:
        brackets = root_intersections(checked)
        if len(brackets) != len(expected) or any(max(a, c)>min(b, d)
                                                  for (a, b), (c, d) in zip(brackets, expected, strict=True)):
            raise ValueError(f"{case} {stratum} {key}: ordered roots disagree")
    return {"case": case, "stratum": stratum, "request": key, "packet": packet,
            "physical_probes": [[str(t), grade] for t, grade in probes.items()]}


def analytical_study(study, out, create):
    cases = {case: physical for _, case, physical, _ in study.units}
    descriptors = {case: boundary.describe(physical) for case, physical in cases.items()}
    path = out / "boundary-patches.json"
    if create:
        records.write(path, descriptors)
    elif records.read(path) != descriptors:
        raise ValueError("boundary domains or shared features changed")
    path = out / "boundary-cuts.jsonl"
    checked = {}
    mode = "xb" if create else "rb"
    with path.open(mode) as stream:
        for case, physical, stratum, key, cut in requests(study):
            saved = None if create else json.loads(next(stream).decode())
            row = evaluate_cut(physical, case, stratum, key, cut, None if saved is None else saved["packet"])
            if create:
                stream.write(records.encoded(row))
            elif row != saved:
                raise ValueError("cut scope or exact probe identity changed")
            checked[stratum] = checked.get(stratum, 0) + 1
        if not create and stream.read(1):
            raise ValueError("uncalled cut packet at the end of the wire")
    return {"schema": "uru.02g4.analytical-summary.v1", "status": "ACCEPT",
            "scope": "typed Typical90 physical cuts, intervals and sealed contacts",
            "checked": checked, "artifact_sha256": {path.name: records.sha(path) for path in
                                                    (out/"boundary-patches.json", out/"boundary-cuts.jsonl")}}


def surface_study(study, out, create):
    units = study.units
    freeze = out / "wire-seal.json"
    if create:
        fidelity.make_assets(units, out)
        records.write(freeze, records.sealed({"sha256_by_wire": fidelity.wire_hashes(out)}))
    sealed = records.unseal(records.read(freeze))["sha256_by_wire"]
    if sealed != fidelity.wire_hashes(out):
        raise ValueError("a frozen candidate mesh changed")
    result, fresh_rosters, comparisons = {}, {}, {}
    for pinned, case, physical, group in units:
        frozen = parent_events(pinned)
        registered = [endpoints.physical_cut(physical, row, frozen[row["edge_id"]]) for row in group]
        held_jobs, held_cuts = zip(*fidelity.holdout_rows(study.holdout, case, physical), strict=True)
        excluded = {fresh.segment_id(physical, p, q) for p, q, _, _ in [*registered, *held_cuts]}
        fresh_rosters[case] = fresh.roster(physical, case, sealed[f"{case}-FL-L3"], excluded)
        comparisons[case] = registered, held_jobs, held_cuts
    records_wire(out / "fresh-roster.json", records.sealed(fresh_rosters), create)
    for _, case, physical, group in units:
        registered, held_jobs, held_cuts = comparisons[case]
        scale = sum(map(Q, physical["abc"]))
        roster = fresh_rosters[case]
        levels = []
        for level in (1, 2, 3):
            key, _, wires = fidelity.read_wires(out, case, level)
            inherited, reg_summary = endpoints.score(wires, group, registered, scale)
            holdout, hold_summary = endpoints.score(wires, held_jobs, held_cuts, scale)
            levels.append({"mesh": key, "triangles": len(wires["JS"].faces),
                           "registered": {"summary": reg_summary, "observations": inherited},
                           "holdout": {"summary": hold_summary, "observations": holdout}})
            V.TriangleMesh.vertex.cache_clear()
        contacts = [{"id": name, "exact_t": "1/2", "dimension": 0,
                     "formats": {fmt: wire.edge(p, q, probes) for fmt, wire in wires.items()}}
                    for name, (p, q, probes, _) in contact_controls(case, physical)]
        result[case] = {"levels": levels, "fresh": fidelity.measure_fresh(physical, roster, wires),
                        "singleton_measurements": contacts,
                        "fidelity": fidelity.section_and_shape(physical, out, case, 3),
                        "relative_surface": fidelity.rear_distances(physical, wires),
                        "containment": fidelity.containment(physical, roster["rows"], wires),
                        "engineering_export": False}
        print(case, "registered/holdout/fresh",
              [levels[-1][lane]["summary"]["JS"]["pass"] for lane in ("registered", "holdout")],
              result[case]["fresh"]["oblique_rear"]["summary"]["JS"]["pass"],
              flush=True)
        V.TriangleMesh.vertex.cache_clear()
    return {"schema": "uru.02g4.numerical-fidelity.v1", "qualification": "PARTIAL", "cases": result,
            "candidate_meshes_frozen_before_fresh_roster": True,
            "fresh_roster_sha256": records.sha(out / "fresh-roster.json")}


def records_wire(path, value, create):
    wire = records.encoded(value)
    if create:
        with path.open("xb") as stream:
            stream.write(wire)
    elif path.read_bytes() != wire:
        raise ValueError(f"semantic readback differs: {path.name}")
