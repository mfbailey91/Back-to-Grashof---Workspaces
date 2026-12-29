#!/usr/bin/env python3
"""Build the stand-alone scientific payload and reopen offline inspection receipts."""

import argparse
import csv
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path

from uru_02h2_plot import horizontal, meridian
from uru_02h5_comparisons import FORMATS, VARIANTS

from grashof_workspace.pointing_families.uru_02f._predicate_math import trig
from grashof_workspace.pointing_families.uru_02f5e.model import pose_receipt
from grashof_workspace.pointing_families.uru_02f5e.typical_verify import constants, read_point
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g5 import patches
from grashof_workspace.pointing_families.uru_02h.brep import arm02, arm_support, coverage, sections
from grashof_workspace.pointing_families.uru_02h.point import verify_point

DATA_SCHEMA = "uru.02h5.science.v1"
LEGACY_EXPORT_SCHEMA = "uru.02h5.inspection.v1"
EXPORT_SCHEMA = "uru.02h5.inspection.v2"
PARENT = "f75ff5e482f069d5b555056b1c8a7a6c26b4d1f5"
G5_PIN = "d7ce17c10a07fa215bfff8fc77bac016732630f32cfb088ba045136302682c7f"
DIRECTORY = "science.json"
JAVASCRIPT = "science.js"
RECEIPT = "receipt.json"
POSE = [0, -70, 125, 0, -55, 0]
INITIAL = ["17/10", "0", "0"]
METHODS = {"analytical", "V", "C", "C1", "B"}
AXIS_NORMALS = {"XY":(0,0,1), "XZ":(0,1,0), "YZ":(1,0,0)}
SELECTION_FIELDS = {"case", "physical_id", "section_id", "section_sha256", "method", "variant", "level",
                    "layer", "format", "mesh_sha256"}
WIRE_FIELDS = ("source_stage", "physical_id", "candidate", "method", "variant", "level", "format")


class Sources:
    """Select archived bytes by path and require their frozen SHA-256 inventory."""

    def __init__(self, roots):
        self.roots = roots
        self.provenance = {}
        self.inventories = {}

    def path(self, stage, member):
        root = self.roots[stage]
        if stage not in self.inventories:
            path = records.member(root, "SHA256SUMS")
            manifest_sha = records.sha(path)
            if stage == "02G.5" and manifest_sha != G5_PIN:
                raise ValueError("changed immutable 02G.5 source inventory")
            inventory = {}
            for row in path.read_text().splitlines():
                key, name = row.split("  ", 1)
                if name in inventory:
                    raise ValueError("duplicate path in the historical manifest")
                inventory[name] = key
            self.inventories[stage] = inventory
            self.provenance[stage] = {"manifest_sha256":manifest_sha, "members":{}}
        path = records.member(root, member)
        digest = self.inventories[stage].get(member)
        if digest is None or records.sha(path) != digest:
            raise ValueError(f"changed or unarchived evidence: {stage} {member}")
        self.provenance[stage]["members"][member] = digest
        return path

    def data(self, stage, member, *, sealed=False):
        packet = records.read(self.path(stage, member))
        return records.unseal(packet) if sealed else packet


def point_row(case, physical, blocks=()):
    profile = arm_support.bind(physical)
    a, b, c = profile.lengths
    cosine, sine = trig(Q(10), True)
    radius, _, join_h, join_z, *_ = constants(a, b, c)
    chart = {"kind":"typical90", "abc":list(map(str, (a,b,c))), "sin":sine.json(),
             "cos":cosine.json(), "fold":radius.json(), "join_h":join_h.json(), "join_z":join_z.json()}
    chart["floats"] = {"abc":list(map(float, (a,b,c))),
                       **{name:float(sum(map(Q, interval))/2) for name, interval in chart.items()
                          if name not in {"kind", "abc"}}}
    return {"case":case, "physical":physical, "physical_id":profile.identity, "chart":chart,
            "chart_evidence":patches.describe(physical), "blocked":list(blocks)}


def _slice_outline(profile, axes, offset, dimension):
    if dimension == 0:
        return [[0.0, 0.0]]
    if dimension != 2:
        return []
    a, b, c = map(float, profile.lengths)
    ri = float((profile.inner.lo+profile.inner.hi)/2)
    ro = float(profile.outer)
    values = meridian(a, b, c, ri, ro) if axes == "XZ" else horizontal(a, b, c, ri, ro, float(offset))
    return values[::5].tolist()


def named_sections(graph, profile):
    outer = profile.outer
    depth = sum(profile.lengths)/300
    results = []
    for name, label, axes, normal, offset in (
            ("equator","Equator", "XY", (0,0,1), Q(0)),
            ("meridian","Central meridian", "XZ", (0,1,0), Q(0)),
            ("shoulder-p","Shoulder height +", "XY", (0,0,1), profile.a),
            ("shoulder-n","Shoulder height −", "XY", (0,0,1), -profile.a),
            ("cap-p","Near north pole", "XY", (0,0,1), outer-depth),
            ("cap-n","Near south pole", "XY", (0,0,1), -(outer-depth)),
            ("pole-p","North pole contact", "XY", (0,0,1), outer),
            ("pole-n","South pole contact", "XY", (0,0,1), -outer)):
        packet = sections.plane(graph, normal, offset)
        body = records.unseal(sections.reopen(graph, packet))
        if body["status"] != "ACCEPT":
            raise ValueError("named axis-aligned section must reopen their exact scoped region")
        results.append({"id":name, "label":label, "axes":axes, "normal":list(normal), "offset":str(offset),
                        "status":body["status"], "dimension":body["dimension"], "request_id":body["request_id"],
                        "proof_sha256":packet["sha256"], "outline":_slice_outline(profile, axes, offset, body["dimension"]),
                        "arrangement":body["arrangement"],
                        "outline_authority":"Finite display samples of admitted analytical curves"})
    return results


def tips(row):
    physical = row["physical"]
    outer = patches.bind(physical).outer
    roster = (
        ("Reach and full pointing", INITIAL),
        ("Reach at full extension", ["3","0","0"]),
        ("Outside all reach", ["3000001/1000000","0","0"]),
        ("North pole contact", ["0","0",str(outer)]),
        ("South pole contact", ["0","0",str(-outer)]),
        ("Rear yaw test", ["-11/10","0","0"]),
    )
    result = []
    for label, tip in roster:
        reach, full = read_point(physical, tuple(map(Q, tip)))
        result.append({"label":label, "tip":tip, "reach":reach, "full_pointing":full})
    return result


def read_case(sources, case, old):
    member = f"results/graphs/{case}.json"
    graph_path = sources.path("02H.4", member)
    graph_body = records.unseal(records.read(graph_path))
    graph = graph_body["graph"]
    physical = graph["model"]["physical"]
    profile = arm_support.bind(physical)
    if arm_support.physical_case(physical) != case:
        raise ValueError("graph detached from its calibrated physical model")
    check = arm02.reopen(graph, physical)
    if graph_body["coverage"] != coverage.certify_transfer(physical):
        raise ValueError("admitted graph coverage disagrees with the calibrated reader")
    if old is not None and old["physical_id"] != profile.identity:
        raise ValueError("legacy heading proof or display model changed physical identity")
    row = point_row(case, physical, old["blocked"] if old else ())
    return {"pointRow":row, "initialTip":INITIAL, "representativeTips":tips(row),
            "referencePose":pose_receipt(physical, POSE),
            "boundary":{"file_sha256":records.sha(graph_path), "graph_sha256":records.digest(graph),
                        "inner_radius":graph["model"]["inner_radius"], "outer_radius":graph["model"]["outer_radius"],
                        "supports":graph["supports"], "coedges":check["directed_uses"], "contacts":graph["strata"],
                        "coverage":graph_body["coverage"], "authority":"Exact clipped supports and closed incidence",
                        "equations":{
                            "signed":"Z=|z|, Y=|y|, h=−cos(10°)x+sin(10°)Y, d=sin(10°)x+cos(10°)Y",
                            "radius":"r²=x²+y²+z²; rᵢ=√(a²+b²−√2 ab)+c; rₒ=a+b−c",
                            "middle":"t₀=(r²+a²−b²−c²)/(2a); u=a(Z−t₀)/b; d²+u²=c²",
                            "rear":"x²+y²+(Z−a)²=(b−c)²",
                            "low":"d=c",
                        }},
            "sections":named_sections(graph, profile),
            "reach":{"status":"ANALYTIC_POINT_READER", "qualified_3d_solid":"UNAVAILABLE",
                     "authority":"Calibrated positional cap, yaw and meridian predicate",
                     "display":"Finite binary64 display sampling. Exact point queries use the outward reader."}}


def _observation(stage, physical, request_id, candidate, row, fmt, wire, measured, grade):
    if not isinstance(wire, str) or len(wire) != 64 or any(c not in "0123456789abcdef" for c in wire):
        raise ValueError("line observation does not identify its exact wire bytes")
    intervals = measured.get("intervals") or {}
    return {"source_stage":stage, "physical_id":physical, "request_id":request_id,
            "candidate":candidate, "method":row["method"], "variant":row["variant"], "level":row["level"],
            "format":fmt, "wire_sha256":wire, "mesh_status":intervals.get("status", "UNAVAILABLE"),
            "span_count":intervals.get("span_count"), "gaps_model_units_estimate":intervals.get("gap_width_model_unit_estimates"),
            "grade":grade}


def _segment_key(start, finish):
    return tuple(tuple(map(Q, point)) for point in (start, finish))


def _current_onset_observations(sources):
    stage, case = "02H.4", "02-typical90"
    refs_member = "requests/holdout-references.json"
    refs = sources.data(stage, refs_member, sealed=True)
    refs_sha = sources.provenance[stage]["members"][refs_member]
    case_refs = refs["cases"][case]
    indexed = {}
    by_request = {}
    for lane in ("historical_lines", "unseen_lines"):
        for item in case_refs[lane]:
            req = item["request"]
            if item["eligibility"] == "DUPLICATE":
                continue
            key = _segment_key(req["start"], req["finish"])
            identity = req["request_id"]
            if key in indexed or identity in by_request:
                raise ValueError("duplicate physical line or request ID in the scored roster")
            indexed[key] = identity
            by_request[identity] = []
    summary = sources.data(stage, "results/holdout-summary.json", sealed=True)
    selected = {}
    for row in summary["representations"]:
        if (row["case"] == case and VARIANTS.get(row["method"]) == row["variant"]
                and row["format"] in FORMATS):
            group = selected.setdefault(row["candidate"], {})
            if row["format"] in group:
                raise ValueError("duplicate format observation for this candidate")
            group[row["format"]] = row
    for label, scores in selected.items():
        member = f"results/holdout/{label}.json"
        packet = sources.data(stage, member, sealed=True)
        candidate = packet["candidate"]
        if ((packet["stage"], packet["label"], packet["references_file_sha256"], candidate["case"]) !=
                (stage, label, refs_sha, case)):
            raise ValueError("line observations bind a different candidate or reference roster")
        for fmt, score in scores.items():
            if any(score[field] != candidate[field] for field in ("method", "variant", "level")):
                raise ValueError("line observations disagree with their scored candidate identity")
            if score["score_file_sha256"] != sources.provenance[stage]["members"][member]:
                raise ValueError("line observations do not bind the scored archive member")
            measured = packet["formats"][fmt]
            seen = set()
            for lane in ("historical_lines", "unseen_lines"):
                for row in measured[lane]:
                    identity = row["request_id"]
                    if identity not in by_request or identity in seen:
                        raise ValueError("line observation substitutes or repeats a physical request")
                    seen.add(identity)
                    by_request[identity].append(_observation(
                        stage, candidate["physical_id"], identity, label, candidate, fmt,
                        candidate["format_sha256"][fmt], row.get("observed") or {}, row["grade"],
                    ))
    return indexed, by_request


def onset(sources):
    stage = "02H.3"
    historical = sources.data(stage, "results/comparison/section-comparison.json", sealed=True)
    selected = [row for row in (*historical["baseline"], *historical["boundary_meshes"])
                if row["level"] == 3 and row["method"] in {"C", "B"} and row["variant"] not in {"RP", "RLP"}]
    requests, observations = _current_onset_observations(sources)
    probes = []
    for descriptor in historical["line_requests"]:
        name = descriptor["tag"]
        start, finish = descriptor["direction"]
        analytical = historical["analytical_lines"][name]
        exact = analytical["brep"]
        physical, request_id = exact["physical_id"], exact["request_id"]
        archive = []
        for row in selected:
            for fmt, score in row["measurements"].items():
                measured = score["lines"][name]
                wire = (row.get("candidate_file_sha256") if fmt == "binary64" else
                        row.get("format_sha256", {}).get(fmt) or score.get("wire_sha256"))
                archive.append(_observation(stage, physical, request_id, row["id"], row, fmt, wire,
                                            measured, measured["score"].get("grade")))
        current_request = requests.get(_segment_key(start, finish))
        current = [obs for obs in observations.get(current_request, []) if obs["physical_id"] == physical]
        probes.append({"id":name, "family":descriptor["family"], "start":start, "finish":finish,
                       "physical_id":physical, "request_id":request_id, "proof_sha256":exact["sha256"],
                       "analytical_span_count":analytical["span_count"],
                       "gap_model_unit_estimates":analytical["gap_model_unit_estimates"],
                       "current_request_id":current_request, "current_observations":current,
                       "historical_observations":archive})
    return probes


def caps(sources):
    root = sources.data("02H.4", "requests/holdout-references.json", sealed=True)
    result = []
    for case, reference in root["cases"].items():
        available = reference["unseen_planes"]
        for sign in (-1,1):
            possible = [row for row in available if row["request"]["family"] == "polar-axial-plane"
                        and row["request"]["geometry_draw"]["sign_z"] == sign]
            first = min(possible, key=lambda row: Q(row["request"]["geometry_draw"]["relative_depth"]))
            result.append({"case":case, "sign":sign, "request":first["request"],
                           "status":first["eligibility"], "evidence":first["independent_area"]})
    polar = sources.data("02H.4", "verification/smallest-polar-mismatch.json", sealed=True)
    return {"paired_planes":result, "smallest_polar_mismatch":polar}


def crossings(sources):
    frozen = sources.data("02H.0", "verification/clean-geometry.json")
    if frozen["detected_per_format"] != 6 or len(frozen["cases"]) != 6:
        raise ValueError("the archived exact intersection roster differs")
    return [{"id":key, "case":f"{key[:2]}-typical90", "physical_id":row["physical_id"],
             "face_pair":row["face_pair"], "vertex_ids":row["vertex_ids"],
             "ancestry":row["face_ancestry"], "stage":row["pre_export"]["first_observed_defect_on_selected_ancestry"],
             "JS":row["JS"], "OBJ":row["OBJ"]} for key,row in frozen["cases"].items()]


def coupled(sources):
    path = sources.path("02G.5", "topology/topology.csv")
    with path.open(newline="") as f:
        rows = [row for row in csv.DictReader(f) if row["decision"] == "PARTIAL"]
    if len(rows) != 5:
        raise ValueError("the frozen coupled-profile hold count differs")
    return rows


def collect(sources):
    handoff = sources.data("02H.4", "handoff.json")
    if (handoff["stage"], handoff["head_commit"], handoff["decision"]) != ("02H.4", PARENT, "PARTIAL"):
        raise ValueError("scientific payload needs the verified scoped 02H.4 handoff")
    data = sources.data("02G.5", "delivery/atlas/research-data.json")
    old = next(row for row in data["cases"] if row["case"] == "02-typical90")
    cases = {case:read_case(sources, case, old if case == "02-typical90" else None)
             for case in arm_support.CASES}
    failures = {"onset":onset(sources), "caps":caps(sources), "crossings":crossings(sources),
                "coupled":coupled(sources)}
    return {"schema":DATA_SCHEMA, "parent_head":PARENT, "cases":cases, "failures":failures,
            "provenance":sources.provenance, "default_case":"02-typical90",
            "default_method":"analytical", "mesh_overlays_default":False}


def contents(data):
    payload = records.encoded(data)
    browser = b"window.Uru02h5Science = " + payload.strip() + b";\n"
    members = {DIRECTORY:payload, JAVASCRIPT:browser}
    receipt = {"schema":"uru.02h5.science-receipt.v1", "ordered_cases":list(data["cases"]),
               "source_inputs":data["provenance"], "files":{
                   name:sha256(blob).hexdigest() for name, blob in members.items()}}
    members[RECEIPT] = records.encoded(records.sealed(receipt))
    return members


def write_or_read(output, data, *, build):
    expected = contents(data)
    if build:
        output.mkdir()
        for name, value in expected.items():
            with (output/name).open("xb") as f:
                f.write(value)
    else:
        for name, value in expected.items():
            if records.member(output, name).read_bytes() != value:
                raise ValueError(f"changed verified scientific delivery member: {name}")


def _bundle(output):
    receipt = records.unseal(records.read(records.member(output, RECEIPT)))
    for name in (DIRECTORY, JAVASCRIPT):
        if records.sha(records.member(output, name)) != receipt["files"][name]:
            raise ValueError("offline reader cannot bind its scientific data")
    data = records.read(records.member(output, DIRECTORY))
    if data["schema"] != DATA_SCHEMA or data["parent_head"] != PARENT:
        raise ValueError("download does not bind the admitted scientific payload")
    return data


def _read_selected_section(entry, selection, display):
    if not isinstance(display, dict):
        raise TypeError("display reports must remain separate from the exact readback")
    plane = display.get("plane")
    offset = display.get("offset")
    if plane not in AXIS_NORMALS or not isinstance(offset, str):
        raise ValueError("the section requires an axis plane and exact decimal/rational offset")
    try:
        value = Q(offset)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("the authored plane offset is not exact") from exc
    if str(value) != offset or abs(value) > 10**6:
        raise ValueError("the authored plane offset is noncanonical or outside the calibrated display domain")
    known = next((r for r in entry["sections"] if (r["axes"], r["offset"]) == (plane, offset)), None)
    identity = (known["id"], known["proof_sha256"]) if known else (None, None)
    if (selection["section_id"], selection["section_sha256"]) != identity:
        raise ValueError("download changes the analytical section request or proof")
    graph = arm02.build(entry["pointRow"]["physical"])
    if records.digest(graph) != entry["boundary"]["graph_sha256"]:
        raise ValueError("download cannot reconstruct the selected analytical graph")
    receipt = sections.plane(graph, AXIS_NORMALS[plane], value)
    body = records.unseal(sections.reopen(graph, receipt))
    if known and (receipt["sha256"] != known["proof_sha256"] or body["request_id"] != known["request_id"]):
        raise ValueError("independent section replay differs from the known proof")
    return {"section_id":identity[0], "section_sha256":receipt["sha256"],
            "section_request_id":body["request_id"], "section_status":body["status"],
            "section_dimension":body["dimension"], "section_unresolved":body["unresolved"]}


def _failure_inspection(science, selection, failure_id):
    failure = next((item for item in science.get("failures", {}).get("onset", ())
                    if failure_id == item["id"]), None)
    if failure is None:
        return None
    current_request = failure.get("current_request_id")
    matches = [row for row in failure.get("current_observations", ())
               if current_request and row["request_id"] == current_request
               and row["wire_sha256"] == selection["mesh_sha256"]
               and all(row[key] == selection[key] for key in WIRE_FIELDS)]
    if len(matches) > 1:
        raise ValueError("multiple line observations match the selected wire and request")
    if matches:
        observation, = matches
    else:
        observation = None
    return {"id":failure_id, "physical_id":failure["physical_id"], "request_id":failure["request_id"],
            "current_request_id":current_request, "status":"MATCHED" if observation else "UNAVAILABLE",
            "observation":observation}


def verify_download(packet, science, catalog=None):
    schema = packet.get("schema")
    current = schema == EXPORT_SCHEMA
    fields = {"schema", "point", "selection", "presentation"}
    if current:
        fields.add("failure_inspection")
    if set(packet) != fields or schema not in {EXPORT_SCHEMA, LEGACY_EXPORT_SCHEMA}:
        raise ValueError("unexpected offline inspection schema or fields")
    selection = packet["selection"]
    expected_fields = SELECTION_FIELDS | ({"source_stage", "candidate"} if current else set())
    if not isinstance(selection, dict) or set(selection) != expected_fields:
        raise ValueError("unexpected or missing offline selection fields")
    entry = science["cases"].get(selection.get("case"))
    if entry is None or selection.get("physical_id") != entry["pointRow"]["physical_id"]:
        raise ValueError("download selection changes the physical mechanism")
    row = entry["pointRow"]
    checked = verify_point(packet["point"], row)
    section = _read_selected_section(entry, selection, packet["presentation"])
    method = selection.get("method")
    if method not in METHODS:
        raise ValueError("download references an unavailable comparison method")
    files = selection.get("mesh_sha256")
    if method == "analytical":
        if any(selection.get(key) is not None for key in ("mesh_sha256", "format", "variant", "level",
                                                          "source_stage", "candidate")):
            raise ValueError("analytical authority cannot carry a mesh wire identity")
    else:
        if catalog is None or catalog["schema"] != "uru.02h5.research-comparisons.v1":
            raise ValueError("numerical inspection requires the independently bound comparison catalog")
        if catalog["parent_handoff_sha256"] != science["provenance"]["02H.4"]["members"]["handoff.json"]:
            raise ValueError("comparison catalog does not bind the same archived handoff")
        entry = catalog["rows"][row["case"]][method].get(str(selection["level"]))
        if entry is None or (entry["variant"], entry["level"]) != (selection["variant"], selection["level"]):
            raise ValueError("comparison method is not identified in the archived catalog")
        fmt = entry["formats"].get(selection["format"])
        if (entry["physical_id"] != row["physical_id"] or fmt is None
                or fmt["wire_sha256"] != files or files is None):
            raise ValueError("download changed the published numerical wire identity")
        if current:
            identity = entry.get("source_stage"), entry.get("candidate")
            if None in identity or (selection["source_stage"], selection["candidate"]) != identity:
                raise ValueError("download changed the source stage or candidate of the selected wire")
    if selection.get("layer") not in {"both", "reach", "full"}:
        raise ValueError("invalid display layer")
    result = {"scientific_readback":checked, **section,
              "method":method, "mesh_sha256":files, "presentation_authority":"display only"}
    if current:
        failure = _failure_inspection(science, selection, packet["presentation"].get("failure_id"))
        if packet["failure_inspection"] != failure:
            raise ValueError("download changed the failure observation or its physical request and wire identity")
        result.update(source_stage=selection["source_stage"], candidate=selection["candidate"], failure_inspection=failure)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify", "verify-download"))
    for stage in ("h0","h3","h4","g5"):
        parser.add_argument(f"--{stage}", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--download", type=Path)
    parser.add_argument("--catalog", type=Path)
    args = parser.parse_args()
    if args.action == "verify-download":
        if not args.download:
            parser.error("--download is required")
        catalog = records.unseal(records.read(args.catalog)) if args.catalog else None
        result = verify_download(records.read(args.download), _bundle(args.output), catalog)
        print(records.encoded(result).decode().strip())
        return
    if any(path is None for path in (args.h0,args.h3,args.h4,args.g5)):
        parser.error("building or reopening requires all four frozen source roots")
    data = collect(Sources({"02H.0":args.h0, "02H.3":args.h3, "02H.4":args.h4, "02G.5":args.g5}))
    write_or_read(args.output, data, build=args.action == "build")
    summary = {"cases":len(data["cases"]), "sections":sum(len(c["sections"]) for c in data["cases"].values()),
               "onset_requests":len(data["failures"]["onset"]),
               "polar_planes":len(data["failures"]["caps"]["paired_planes"]),
               "crossings":len(data["failures"]["crossings"]), "coupled_holds":len(data["failures"]["coupled"])}
    print(records.encoded(summary).decode().strip())


if __name__ == "__main__":
    main()
