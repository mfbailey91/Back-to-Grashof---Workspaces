#!/usr/bin/env python3
"""Publish and reopen the standalone 02G.4 research atlas from checked inputs."""

from argparse import ArgumentParser
import csv
from fractions import Fraction as Q
from pathlib import Path
from shutil import copy2
import os
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from grashof_workspace.pointing_families.uru_02f._predicate_math import trig
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading, parse_ray, verify_heading
from grashof_workspace.pointing_families.uru_02f5d.balanced import five_axis
from grashof_workspace.pointing_families.uru_02f5e import typical_verify
from grashof_workspace.pointing_families.uru_02f5e.registry import physical_id
from grashof_workspace.pointing_families.uru_02g1.archives import entries, recover
from grashof_workspace.pointing_families.uru_02g1.dependencies import ledger
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2.sections import positive, typical
from grashof_workspace.pointing_families.uru_02g3 import arm02_family, reach
from grashof_workspace.pointing_families.uru_02g4 import boundary, boundary_reader

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "docs/paper/interactive/uru_joint_workspace_atlas_02g4"
INHERITED_ATLAS = "de9c81112f9a7c9cdb66cea9d7506519bf212b35dda098019ee42c229d0f7f68"
CLEAR_PACKET = "ce0b2f73acf6d2f0e0fac686cdeeb7332178773e3645c53f21084edf7444b714"
PREVIOUS_STAGE = "b74dfa4ea65f1aee1588d664d54933899fdc74c8145675ed7ba92201032debfc"
KIT_LEDGER = "d048891399fdce15006b1be989602eb49be63272ae85564ff93cd08803c17129"
ZIP = "URU_02G4_Offline_Atlas.zip"
NARROW_PACKET = "family/G-02-170-150-165.json"
SCOPE = ("02-typical90", "02-narrow", "10-narrow")

TIP_SEEDS = {
    "02-typical90": ["-1", "0", "8/5"],
    "02-narrow": ["6/5", "0", "0"],
    "10-narrow": ["-4/5", "0", "0"],
}

SECTION_LINES = (
    ("Positive rear singleton", ("-1", "0", "3/2"), ("-1", "0", "17/10")),
    ("Negative rear singleton", ("-1", "0", "-17/10"), ("-1", "0", "-3/2")),
    ("Positive thin interval", ("-62499/62500", "3/125000", "158337/100000"),
     ("-62499/62500", "3/125000", "104169/62500")),
    ("Negative thin interval", ("-62499/62500", "3/125000", "-52083/31250"),
     ("-62499/62500", "3/125000", "-791661/500000")),
    ("Exterior to both rear contacts", ("-101/100", "0", "3/2"), ("-101/100", "0", "17/10")),
)


def chart_config(name, physical, clear_wire):
    lengths = tuple(map(Q, physical["abc"]))
    a, b, c = lengths
    deg = 10 if name == "02-typical90" else 13
    co, si = trig(Q(deg), True)
    wire = {"abc": list(map(str, lengths)), "sin": si.json(), "cos": co.json()}
    if name == "02-typical90":
        chart = typical.bind(physical)
        if chart.shell != "NONEMPTY":
            raise ValueError("the Typical90 atlas expects a proved nonempty radial shell")
        m, _, h, z, *_ = typical_verify.constants(a, b, c)
        wire.update(kind="typical90", fold=m.json(), join_h=h.json(), join_z=z.json())
        evidence = boundary.describe(physical)
        label = "Typical90 typed radial, rear-cap and lateral patches"
    else:
        chart = reach.Chart.bind(physical)
        if not chart.shell_exact:
            raise ValueError("Narrow reach guards do not admit this physical profile")
        guards = chart.guards()
        wire.update(fold=guards["wrist_min"], wrist_max=guards["wrist_max"])
        if name == "02-narrow":
            source = arm02_family.target((170, 150, 165))
            checked = arm02_family.read((170, 150, 165), clear_wire)
            widened = {**source.physical, "stops_deg": list(source.physical["stops_deg"])}
            widened["stops_deg"][3] = ["-165", "165"]
            if physical_id(widened) != physical_id(physical) or not checked["cap_clearance"]:
                raise ValueError("clear-cap profile differs by more than the proved swivel widening")
            wire["kind"] = "narrow-clear"
            evidence = {"scope": "widened swivel preserves the proved clipped shell",
                        "source_physical_id": source.identity, "proof_sha256": clear_wire["sha256"],
                        "target_physical_id": physical_id(physical), "wrist_bounds": guards}
            label = "Arm 02 clipped shell and independently verified swivel inclusion"
        else:
            chart = positive.admit(physical)
            wire.update(kind="narrow-positive", full_lower=chart.lower.json(), full_upper=chart.upper.json())
            evidence = {"scope": "positive-X full pointing only", "physical_id": chart.physical_id,
                        "radial_lower": chart.lower.json(), "radial_upper": chart.upper.json(),
                        "wrist_bounds": guards}
            label = "Calibrated positive-X signed Narrow chart"
    floats = {key: float(sum(map(Q, value)) / 2) for key, value in wire.items() if key not in {"kind", "abc"}}
    wire["floats"] = {"abc": list(map(float, lengths)), **floats}
    return wire, evidence, label


def exact_cut(profile, label, start, finish):
    cut = boundary.cut(profile, start, finish)
    return {"label": label, "packet": boundary_reader.reopen(profile, cut)}


def blocked_sample(physical):
    tip, ray = ["-101/100", "0", "8/5"], [1, 0, 0]
    request = physical_input({**five_axis(physical), "p": tip})
    proof = heading(request, ray)
    if proof["strict_status"] != "NO" or not verify_heading(request, ray, proof):
        raise ValueError("no verified all-branch heading exclusion for the rear demonstration")
    if typical_verify.read_point(physical, tip) != ("YES", "NO"):
        raise ValueError("rear demonstration must separate reach from full pointing")
    return {"tip": tip, "ray": ray, "proof": proof}


def copied_file(src, out, name, expected):
    file = records.member(src, name)
    if records.sha(file) != expected:
        raise ValueError(f"source atlas member checksum mismatch: {name}")
    target = out / name
    target.parent.mkdir(parents=True, exist_ok=True)
    copy2(file, target)


def legacy_atlas(previous, atlas):
    stage_dir = previous / "stages/D09"
    receipt = records.member(stage_dir, "stage.json")
    if records.sha(receipt) != PREVIOUS_STAGE:
        raise ValueError("wrong frozen 02G.2 atlas stage")
    stage = records.unseal(records.read(receipt))
    root = stage_dir / "atlas"
    original = records.member(root, "manifest.json")
    if records.sha(original) != stage["files"]["atlas/manifest.json"]:
        raise ValueError("inherited offline atlas is detached from its frozen stage")
    given = records.unseal(records.read(original))
    for name, checksum in given["files"].items():
        copied_file(root, atlas, name, checksum)
    (atlas / "index.html").rename(atlas / "mesh-atlas.html")
    for name in ("study.html", "plates.html"):
        page = atlas / name
        page.write_text(page.read_text().replace("index.html", "mesh-atlas.html"))
    copy2(original, atlas / "inherited-atlas-manifest.json")
    return records.read(root / "atlas.json")


def integration_evidence(integration, kit):
    if records.sha(records.member(kit, "SHA256SUMS")) != KIT_LEDGER:
        raise ValueError("wrong 02G.3 compact evidence ledger")
    pins = ledger(kit)
    names = (NARROW_PACKET, "family/topology.csv", "endpoints/endpoints.json", "signed/strips.json")
    checked = {}
    for name in names:
        candidate = records.member(integration, name)
        if records.sha(candidate) != pins[name]:
            raise ValueError(f"02G.3 input did not match the independent compact evidence: {name}")
        checked[name] = candidate
    return checked, pins


def successor_geometry(surface):
    manifest = records.unseal(records.read(records.member(surface, "manifest.json")))
    if manifest["stage"] != "surface" or manifest["science"]["qualification"] != "PARTIAL":
        raise ValueError("successor surface has a different stage or engineering qualification")
    seal, measurement = (records.member(surface, name) for name in
                         ("wire-seal.json", "surface-measurements.json"))
    if any(records.sha(file) != manifest["files"][file.name] for file in (seal, measurement)):
        raise ValueError("successor diagnostic wire or measurement seal is detached")
    inspected = records.unseal(records.read(measurement))["cases"]["02-typical90"]
    by_wire = records.unseal(records.read(seal))["sha256_by_wire"]
    key = "02-typical90-FL-L3"
    path = f"assets/{key}.js"
    expected = by_wire[key]["JS"]
    if (manifest["files"][path] != expected or inspected["engineering_export"]
            or inspected["levels"][-1]["mesh"] != key):
        raise ValueError("successor diagnostic wire seal conflicts with the measured scope")
    return surface, path, key, expected


def diagnostic_mesh(name, physical, legacy_case, integration, atlas, evidence, new_geometry):
    if name == "02-typical90" and new_geometry:
        root, wire, key, checksum = new_geometry
        scope = "02G.4 curvature-refined Typical90 diagnostic mesh"
    elif name == "02-typical90":
        report = records.read(evidence["endpoints/endpoints.json"])
        item = report["cases"][name][-1]
        if report["engineering_export"] or report["geometry"] != "PARTIAL":
            raise ValueError("unexpected engineering status of the inherited Typical90 wire")
        root, wire, key, checksum = integration / "endpoints", f"assets/{item['key']}.js", item["key"], item["js_sha256"]
        scope = "02G.3 refined Typical90 mesh"
    elif name == "10-narrow":
        item = records.unseal(records.read(evidence["signed/strips.json"]))["cases"][name]
        if item["physical_id"] != physical_id(physical) or item["solid_export"]:
            raise ValueError("signed diagnostic mesh has wrong physical scope or export status")
        last = item["levels"][-1]
        root, wire, key, checksum = integration / "signed", last["mesh"], last["key"], last["hashes"]["mesh"]
        scope = "02G.3 negative-sheet diagnostic mesh"
    else:
        layer = legacy_case["layers"]["FL"]
        return {"path": layer["mesh"], "key": layer["key"], "sha256": layer["mesh_sha256"],
                "scope": "02G.2 diagnostic mesh", "engineering_export": False}
    asset = records.member(root, wire)
    if records.sha(asset) != checksum:
        raise ValueError("wrong diagnostic geometry bytes")
    path = "diagnostic/" + asset.name
    target = atlas / path
    target.parent.mkdir(exist_ok=True)
    copy2(asset, target)
    return {"path": path, "key": key, "sha256": checksum, "scope": scope, "engineering_export": False}


def assemble(previous, integration, kit, output, surface=None):
    evidence, pins = integration_evidence(integration, kit)
    new_geometry = successor_geometry(surface) if surface else None
    atlas = output / "atlas"
    atlas.mkdir(parents=True)
    legacy = legacy_atlas(previous, atlas)
    for file in WEB.iterdir():
        if file.is_file():
            copy2(file, atlas / file.name)
    copy2(ROOT / "docs/paper/interactive/pointing_lab/uru_inverse.js", atlas / "uru_inverse.js")
    copy2(evidence["family/topology.csv"], atlas / "reviewed-topology.csv")
    copy2(evidence[NARROW_PACKET], atlas / "clear-cap.json")
    rows = {row["case"]: row for row in legacy["cases"]}
    clear_wire = records.read(evidence[NARROW_PACKET])
    cases = []
    for name in SCOPE:
        old = rows[name]
        physical = old["physical"]
        identity = physical_id(physical)
        if identity != old["physical_id"]:
            raise ValueError("legacy case physical ID mismatch")
        chart, proof, label = chart_config(name, physical, clear_wire)
        cuts = [exact_cut(physical, title, start, finish) for title, start, finish in SECTION_LINES] if name == "02-typical90" else []
        cases.append({
            "case": name, "arm": old["arm"], "physical": physical, "physical_id": identity,
            "chart": chart, "chart_evidence": proof, "chart_label": label, "span": 1.06 * sum(chart["floats"]["abc"]),
            "reference_q": old["poses"][0]["q_deg"], "initial_tip": TIP_SEEDS[name], "cuts": cuts,
            "blocked": [blocked_sample(physical)] if name == "02-typical90" else [],
            "diagnostic": diagnostic_mesh(name, physical, old, integration, atlas, evidence, new_geometry),
        })
    model = {"schema": "uru.02g4.research-atlas.v1", "cases": cases, "parent_stage": PREVIOUS_STAGE,
             "input_evidence_sha256": {name: pins[name] for name in evidence}}
    records.write(atlas / "research-data.json", model)
    (atlas / "research-data.js").write_bytes(b"UruResearch(" + records.encoded(model).strip() + b");\n")
    records.write(atlas / "manifest.json", records.sealed({
        "schema": "uru.02g4.research-atlas.assets.v1", "files": records.inventory(atlas),
        "model": records.sha(atlas / "research-data.json")}))
    with ZipFile(output / ZIP, "x", compression=ZIP_DEFLATED, compresslevel=2) as zipped:
        for name in records.inventory(atlas):
            zipped.write(atlas / name, name)
    return atlas


def reopened_model(atlas):
    packet = records.unseal(records.read(atlas / "manifest.json"))
    if packet["files"] != records.inventory(atlas, exclude=("manifest.json",)):
        raise ValueError("research atlas asset inventory changed")
    raw = (atlas / "research-data.json").read_bytes()
    if (atlas / "research-data.js").read_bytes() != b"UruResearch(" + raw.strip() + b");\n":
        raise ValueError("browser and machine-readable atlas case ledgers differ")
    data = records.read(atlas / "research-data.json")
    if packet["model"] != records.sha(atlas / "research-data.json") or tuple(r["case"] for r in data["cases"]) != SCOPE:
        raise ValueError("research atlas model scope changed")
    inherited = records.member(atlas, "inherited-atlas-manifest.json")
    clear = records.member(atlas, "clear-cap.json")
    if records.sha(inherited) != INHERITED_ATLAS or records.sha(clear) != CLEAR_PACKET:
        raise ValueError("reference profile ledger or narrow clear-cap proof changed")
    inherited_doc = records.unseal(records.read(inherited))
    if records.sha(records.member(atlas, "atlas.json")) != inherited_doc["atlas"]:
        raise ValueError("inherited atlas physical registry changed")
    old = {row["case"]: row for row in records.read(atlas / "atlas.json")["cases"]}
    clear_wire = records.read(clear)
    for row in data["cases"]:
        physical = row["physical"]
        if row["physical_id"] != physical_id(physical) or old[row["case"]]["physical"] != physical:
            raise ValueError("atlas analytical physical identity changed")
        chart, proof, label = chart_config(row["case"], physical, clear_wire)
        if records.encoded([chart, proof, label]) != records.encoded(
                [row["chart"], row["chart_evidence"], row["chart_label"]]):
            raise ValueError("atlas analytical chart or certificate did not independently reopen")
        for cut in row["cuts"]:
            boundary_reader.reopen(physical, cut["packet"])
        for missing in row["blocked"]:
            req = physical_input({**five_axis(physical), "p": missing["tip"]})
            if missing["proof"]["strict_status"] != "NO" or not verify_heading(req, missing["ray"], missing["proof"]):
                raise ValueError("atlas blocked direction did not verify")
        wire = row["diagnostic"]
        if wire["engineering_export"] or records.sha(records.member(atlas, wire["path"])) != wire["sha256"]:
            raise ValueError("diagnostic wire changed or acquired export status")
    return data


def offline(output, browser, verify=False):
    with TemporaryDirectory(prefix="URU offline 02G4 ") as tmp:
        atlas = Path(tmp) / "Standalone research atlas"
        with ZipFile(output / ZIP) as archive:
            names = entries(archive)
            source = output / "atlas"
            if set(names) != set(records.inventory(source)):
                raise ValueError("offline archive membership differs from assembled atlas")
            recover(archive, atlas)
            if records.inventory(atlas) != records.inventory(source):
                raise ValueError("offline archive bytes differ from assembled atlas")
        model = reopened_model(atlas)
        browser_status = "NOT_RUN"
        if browser:
            target = Path(tmp) if verify else output
            with (target / "browser.log").open("wb") as log:
                completed = subprocess.run(["node", str(ROOT / "scripts/check_uru_02g4_atlas.cjs"),
                                            str(atlas), str(target / "browser")], stdout=log, stderr=log,
                                           timeout=240, check=False, env=os.environ.copy())
            if completed.returncode:
                if verify:
                    raise ValueError((target / "browser.log").read_text())
                raise ValueError("offline browser or export readback failed. See browser.log")
            review_browser(target / "browser", model)
            browser_status = "PASS"
        elif verify and (output / "browser/browser.json").is_file():
            review_browser(output / "browser", model)
            browser_status = "PASS"
        return {"schema": "uru.02g4.atlas-verification.v1", "archive_sha256": records.sha(output / ZIP),
                "zip_reopened": True, "scope": list(SCOPE), "browser": browser_status,
                "files": len(names), "physical_cut_packets": sum(len(row["cuts"]) for row in model["cases"]),
                "engineering_solid_export": False}


def verify_downloaded_pose(physical, tip, witness):
    from grashof_workspace.pointing_families.uru_02f5e.model import pose_receipt

    checked = pose_receipt(physical, witness["q_deg"])
    pairs = ((checked["tip"], tip), (checked["tip"], witness["tip"]),
             (checked["tool_axis"], witness["axis"]), (checked["tool_axis"], witness["direction"]))
    if any(abs(v - float(Q(t))) > 1e-9 for aa, bb in pairs for v, t in zip(aa, bb, strict=True)):
        raise ValueError("downloaded pose or heading failed independent FK")


def verify_downloaded_heading(physical, tip, sample):
    """Restore the display vector's float encoding after browser JSON round trips."""
    proof = sample["proof"]
    received = proof["normalized"]
    _, _, expected = parse_ray(sample["ray"])
    if (proof["strict_status"] != "NO" or type(received) is not list
            or any(type(value) not in (int, float) for value in received)
            or tuple(received) != tuple(expected)):
        return False
    typed = {**proof, "normalized": list(map(float, expected))}
    request = physical_input({**five_axis(physical), "p": tip})
    return verify_heading(request, sample["ray"], typed)


def review_browser(folder, model):
    receipt = records.read(folder / "browser.json")
    if (receipt["status"] != "PASS" or receipt["external_attempts"] or receipt["errors"]
            or len(receipt["checks"]) != 7 or len(set(receipt["normal_routes"])) != 40
            or receipt["normal_routes"] != receipt["fallback_routes"]):
        raise ValueError("offline browser emitted errors, tried an external resource or lost a route")
    point = records.read(folder / "point.json")
    row = next(row for row in model["cases"] if row["case"] == "02-typical90")
    physical = row["physical"]
    if (point["physical_id"] != row["physical_id"] or point["physical"] != physical or point["tip"] != TIP_SEEDS["02-typical90"]
            or (point["reach"], point["full_pointing"]) != typical_verify.read_point(physical, point["tip"])
            or point["full_certificate"] != row["chart_evidence"]):
        raise ValueError("downloaded point detached from its certified profile")
    verify_downloaded_pose(physical, point["tip"], point["position_witness"])
    excluded = records.read(folder / "exclusion.json")
    sample = row["blocked"][0]
    if (excluded["physical_id"] != row["physical_id"] or excluded["missing_heading"] != sample
            or excluded["tip"] != sample["tip"] or excluded["reach"] != "YES" or excluded["full_pointing"] != "NO"):
        raise ValueError("downloaded directional exclusion differs from the certified query")
    if not verify_downloaded_heading(physical, excluded["tip"], excluded["missing_heading"]):
        raise ValueError("actual exported exclusion did not independently reopen")
    verify_downloaded_pose(physical, excluded["tip"], excluded["position_witness"])
    section = records.read(folder / "section.json")
    display = section["displayed_mesh"]
    if (section["physical_id"] != row["physical_id"] or display["engineering_export"]
            or display["sha256"] != row["diagnostic"]["sha256"]):
        raise ValueError("downloaded section changed identity or export status")
    reopened = boundary_reader.reopen(physical, section["analytic_cut"])
    if reopened != row["cuts"][0]["packet"]:
        raise ValueError("downloaded section did not retain its singleton receipt")
    with (folder / "section.csv").open(newline="") as stream:
        csv_rows = list(csv.reader(stream))
    expected_csv = ["CONTACT", row["physical_id"], "0", "true", *(reopened["contacts"][0]["parameter"] * 2)]
    if len(csv_rows) != 2 or csv_rows[1] != expected_csv:
        raise ValueError("downloaded CSV lost its exact singleton or physical identity")
    unresolved = records.read(folder / "open.json")
    narrow = model["cases"][-1]
    if (unresolved["full_pointing"] != "OPEN" or unresolved["physical_id"] != narrow["physical_id"]
            or unresolved["tip"] != narrow["initial_tip"] or unresolved["full_certificate"] is not None
            or reach.Chart.bind(narrow["physical"]).point(unresolved["tip"]) != unresolved["reach"]):
        raise ValueError("downloaded negative-sheet OPEN record changed scope")
    verify_downloaded_pose(narrow["physical"], unresolved["tip"], unresolved["position_witness"])
    clicked = records.read(folder / "clicked.json")
    selected = model["cases"][1]
    if (clicked["physical_id"] != selected["physical_id"] or clicked["tip"][1] != "0"
            or reach.Chart.bind(selected["physical"]).point(clicked["tip"]) != clicked["reach"]):
        raise ValueError("clicked query grade or identity did not independently replay")
    verify_downloaded_pose(selected["physical"], clicked["tip"], clicked["position_witness"])


def main():
    cli = ArgumentParser(description=__doc__)
    for arg in ("previous", "integration", "kit", "output"):
        cli.add_argument("--"+arg, required=True, type=Path)
    cli.add_argument("--geometry", type=Path, help="admit only stage-sealed 02G.4 diagnostic JS")
    cli.add_argument("--browser", action="store_true", help="run live offline browser and export checks")
    cli.add_argument("--verify", action="store_true", help="reopen an existing archive")
    args = cli.parse_args()
    previous, integration, kit = (p.resolve(strict=True) for p in (args.previous, args.integration, args.kit))
    output = args.output.resolve()
    surface = args.geometry.resolve(strict=True) if args.geometry else None
    inputs = (previous, integration, kit, ROOT) + ((surface,) if surface else ())
    if any(output.is_relative_to(p) or p.is_relative_to(output) for p in inputs):
        raise ValueError("choose an output independent of source and all frozen inputs")
    if not args.verify:
        assemble(previous, integration, kit, output, surface)
    report = offline(output, args.browser, args.verify)
    receipt = output / "atlas-verification.json"
    if args.verify:
        saved = records.read(receipt)
        comparable = {**report, "browser": saved["browser"]} if args.browser else report
        if saved != comparable:
            raise ValueError("preserved offline verification record differs")
    else:
        records.write(receipt, report)
    print(report)


if __name__ == "__main__":
    main()
