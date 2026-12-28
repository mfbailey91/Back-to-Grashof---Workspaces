#!/usr/bin/env python3
"""Assemble the 02G.5 research atlas and independently reopen its offline exports."""

from argparse import ArgumentParser
from base64 import b64encode
import csv
from fractions import Fraction as Q
from gzip import compress
from json import loads
from pathlib import Path
from shutil import copy2
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import uru_02g4_atlas as parent
from grashof_workspace.pointing_families.uru_02f._predicate_math import trig
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading
from grashof_workspace.pointing_families.uru_02f5d.balanced import five_axis
from grashof_workspace.pointing_families.uru_02f5e import typical_verify
from grashof_workspace.pointing_families.uru_02f5e.registry import physical_id
from grashof_workspace.pointing_families.uru_02g1.archives import entries, recover
from grashof_workspace.pointing_families.uru_02g2 import records, triangles
from grashof_workspace.pointing_families.uru_02g2.sections import positive
from grashof_workspace.pointing_families.uru_02g3 import reach

ROOT = parent.ROOT
WEB = ROOT / "docs/paper/interactive/uru_joint_workspace_atlas_02g5"
GALLERY = ROOT / "docs/paper/interactive/uru_joint_workspace_atlas_02g2/atlas.js"
ZIP = "URU_02G5_Offline_Atlas.zip"
SCOPE = parent.SCOPE
LINES = parent.SECTION_LINES + (
    ("Physical lateral gap at z = 8/5", ("-99/100", "0", "8/5"), ("-99/100", "3/10", "8/5")),
    ("False mesh gap at z = 8/5", ("-3927/4000", "1/100", "8/5"), ("-3927/4000", "3/10", "8/5")),
    ("Rear onset exterior", ("-98177/100000", "0", "8/5"), ("-98177/100000", "3/10", "8/5")),
    ("Rear onset interior", ("-981769/1000000", "0", "8/5"), ("-981769/1000000", "3/10", "8/5")),
)
BLOCKS = {
    "02-typical90": [(["-101/100", "0", "8/5"], [1, 0, 0]),
                     (["-99/100", "1/5", "8/5"], [1, 0, 0])],
    "10-narrow": [(["-23/100", "0", "0"], [-1, 0, 0])],
}
POINT_EXPORTS = {
    "point": "02-typical90", "exclusion": "02-typical90", "true-gap": "02-typical90",
    "false-gap": "02-typical90", "outer": "02-typical90", "outer-vertical": "02-typical90", "outer-side": "02-typical90",
    "outer-oblique": "02-typical90", "outer-interior": "02-typical90", "outer-exterior": "02-typical90",
    "outer-rear": "02-typical90", "clicked": "02-narrow", "open": "10-narrow", "inner": "10-narrow",
}

EXPECTED_TIPS = {
    "point": ["-1", "0", "8/5"],
    "exclusion": BLOCKS["02-typical90"][0][0],
    "true-gap": BLOCKS["02-typical90"][1][0],
    "false-gap": ["-3927/4000", "2609/12500", "8/5"],
    "outer": ["3", "0", "0"], "outer-vertical": ["0", "0", "3"],
    "outer-side": ["0", "3", "0"], "outer-oblique": ["9/5", "0", "12/5"],
    "outer-interior": ["2999999/1000000", "0", "0"],
    "outer-exterior": ["3000001/1000000", "0", "0"], "outer-rear": ["-3", "0", "0"],
    "open": parent.TIP_SEEDS["10-narrow"], "inner": BLOCKS["10-narrow"][0][0],
}


def ensure(condition, message):
    if not condition:
        raise ValueError(message)


def boundary_modules():
    from grashof_workspace.pointing_families.uru_02g5 import boundary, boundary_reader
    return boundary, boundary_reader


def chart_for(name, physical, clear):
    chart, evidence, label = parent.chart_config(name, physical, clear)
    if name == "02-typical90":
        boundary, _ = boundary_modules()
        evidence = boundary.describe(physical)
        label = "02G.5 Typical90 analytical patches"
    return chart, evidence, label


def prove_blocks(name, physical):
    packets = []
    for tip, ray in BLOCKS.get(name, []):
        request = physical_input({**five_axis(physical), "p": tip})
        packet = loads(records.encoded({"tip": tip, "ray": ray, "proof": heading(request, ray)}))
        ensure(parent.verify_downloaded_heading(physical, tip, packet), "strict heading exclusion failed")
        packets.append(packet)
    return packets


def read_grade(row, tip):
    physical = row["physical"]
    x, y, z = map(Q, tip)
    a, b, c = map(Q, physical["abc"])
    r2 = x*x + y*y + z*z
    if row["case"] == "02-typical90":
        position, full = typical_verify.read_point(physical, tip)
        if r2 > (a+b+c)**2:
            return "NO", "NO"
        if r2 == (a+b+c)**2:
            cosine, sine = trig(Q(10), True)
            clearance = sine.scale(x) + cosine.scale(abs(y))
            if clearance.lo >= 0:
                position = "YES"
            elif clearance.hi < 0:
                # At maximum length every link must be collinear with the tip.
                position = "NO"
        return position, full
    position = reach.Chart.bind(physical).point(tip)
    cosine, sine = trig(Q(13), True)
    wedge = sine.scale(abs(x)) - cosine.scale(abs(y))
    slack = a*a+b*b-a*b-r2-c*c
    upper_possible = slack >= 0 and slack*slack >= 4*c*c*r2
    fold_low = Q(reach.Chart.bind(physical).guards()["wrist_min"][0])
    # Compare the two squared endpoints of |sqrt(r²)-c| < fold_low.
    inner_impossible = r2 < (c+fold_low)**2 and (c < fold_low or r2 > (c-fold_low)**2)
    if inner_impossible or not upper_possible or wedge.hi < c:
        return position, "NO"
    if row["case"] == "02-narrow":
        full = "YES" if wedge.lo >= c else "OPEN"
    elif x > 0:
        chart = positive.admit(physical)
        full = ("NO" if r2 < chart.lower.lo**2 else
                "YES" if wedge.lo >= c and r2 >= chart.lower.hi**2 else "OPEN")
    else:
        full = "OPEN"
    return ("YES" if full == "YES" else position), full


def pack_obj(path, name, output, scope):
    mesh = triangles.obj_mesh(path, "FL")
    ensure(mesh is not None and len(mesh.faces), "diagnostic OBJ has no full-pointing faces")
    arrays = {"vertices": mesh.xyz.astype("<f8"), "faces": mesh.faces.astype("<u4"),
              "points": mesh.points.astype("<f8")}
    packed = {key: b64encode(compress(value.tobytes(), compresslevel=2, mtime=0)).decode()
              for key, value in arrays.items()}
    key = name + "-OBJ"
    output.write_bytes(b"UruObj(" + records.encoded(key).strip() + b"," + records.encoded(packed).strip() + b");\n")
    return {"path": "diagnostic/" + output.name, "key": key, "sha256": records.sha(path),
            "packed_sha256": records.sha(output), "scope": scope, "format": "OBJ", "engineering_export": False}


REFINED_KEY = "02-typical90-FL-L3"


def refined_sources(surface, physical):
    if surface is None:
        return None
    seal_file = records.member(surface, "wire-seal.json")
    key = f"RL/{REFINED_KEY}"
    packet = records.unseal(records.read(seal_file))[key]
    ensure(packet["physical_id"] == physical_id(physical) and packet["status"] == "FINISHED",
           "refinement has another physical scope or incomplete construction")
    from grashof_workspace.pointing_families.uru_02g5.surface_study import verify_focused

    focused = verify_focused(physical, surface)
    for fmt in ("JS", "OBJ"):
        lines = focused["formats"][fmt]["summary"]
        lateral, genuine = lines["lateral"], lines["genuine-gap"]
        ensure(lateral["passed"] == lateral["attempted"] == 32 and not lateral["proper_crossings"]
               and not lateral["unresolved_wire"] and genuine["passed"] == genuine["attempted"] == 4,
               "refinement did not close the false gap without losing the signed genuine controls")
    paths = {fmt: records.member(surface / "variants/RL", f"assets/{REFINED_KEY}.{fmt.lower()}")
             for fmt in ("JS", "OBJ")}
    ensure({fmt: records.sha(path) for fmt, path in paths.items()} == packet["format_sha256"],
           "refinement wire bytes changed")
    return paths


def refined_display(surface, physical, atlas):
    paths = refined_sources(surface, physical)
    if paths is None:
        return None
    target = atlas / "diagnostic/refined"
    target.mkdir()
    scope = "02G.5 RL · Arm 02 curvature-refined diagnostic mesh"
    js = paths["JS"]
    copy2(js, target / js.name)
    widget = pack_obj(paths["OBJ"], REFINED_KEY, target / f"{REFINED_KEY}-obj.js", scope)
    widget["path"] = f"diagnostic/refined/{Path(widget['path']).name}"
    return {"JS": {"path": f"diagnostic/refined/{js.name}", "key": REFINED_KEY, "scope": scope,
                   "sha256": records.sha(js), "format": "JS", "engineering_export": False},
            "OBJ": widget}


def assemble(previous, integration, brief, baseline, output, topology=None, figures=None, surface=None):
    atlas = output / "atlas"
    atlas.mkdir(parents=True)
    pinned, hashes = parent.integration_evidence(integration, brief)
    previous_rows = parent.legacy_atlas(previous, atlas)
    copy2(GALLERY, atlas / "atlas.js")
    for file in WEB.iterdir():
        if file.is_file():
            copy2(file, atlas / file.name)
    copy2(ROOT / "docs/paper/interactive/pointing_lab/uru_inverse.js", atlas / "uru_inverse.js")
    copy2(pinned["family/topology.csv"], atlas / "reviewed-topology.csv")
    copy2(pinned[parent.NARROW_PACKET], atlas / "clear-cap.json")
    copy2((topology or baseline / "topology") / "topology.csv", atlas / "topology.csv")
    label = "02G.5 topology ledger" if topology else "02G.4 topology ledger"
    index = atlas / "index.html"
    index.write_text(index.read_text().replace("02G.5 topology ledger", label))
    comparisons = []
    if figures:
        target = atlas / "comparisons"
        target.mkdir()
        for file in sorted(figures.glob("*.png")):
            choose = {"URU_02G5_Arm02_Onset.png": "Arm 02 mesh gap and physical onset",
                      "arm02-paired-lines.png": "Arm 02 paired physical line cuts",
                      "arm02-onset.png": "Arm 02 onset across refinement treatments",
                      "arm01-polar-area.png": "Arm 01 polar section across refinement treatments"}.get(file.name, file.stem.replace("-", " "))
            copy2(file, target / file.name)
            comparisons.append({"label": choose, "path": f"comparisons/{file.name}"})
    originals = {row["case"]: row for row in previous_rows["cases"]}
    geometry = parent.successor_geometry(baseline / "surface")
    (root, _, key, _) = geometry
    obj = records.member(root, f"assets/{key}.obj")
    sealed = records.unseal(records.read(records.member(root, "wire-seal.json")))
    ensure(records.sha(obj) == sealed["sha256_by_wire"][key]["OBJ"], "parent diagnostic OBJ changed")
    clear = records.read(atlas / "clear-cap.json")
    boundary, reader = boundary_modules()
    cases = []
    for name in SCOPE:
        old = originals[name]
        physical = old["physical"]
        identity = physical_id(physical)
        ensure(identity == old["physical_id"], "parent physical ID mismatch")
        chart, chart_evidence, caption = chart_for(name, physical, clear)
        diagnostic = parent.diagnostic_mesh(name, physical, old, integration, atlas, pinned, geometry)
        diagnostic["format"] = "JS"
        obj_wire = refined = None
        cuts = []
        if name == "02-typical90":
            obj_wire = pack_obj(obj, key, atlas / "diagnostic" / f"{key}-obj.js", diagnostic["scope"])
            refined = refined_display(surface, physical, atlas)
            for label, start, finish in LINES:
                packet = boundary.cut(physical, start, finish)
                cuts.append({"label": label, "packet": reader.reopen(physical, packet)})
        cases.append({
            "case": name, "arm": old["arm"], "physical": physical, "physical_id": identity,
            "chart": chart, "chart_evidence": chart_evidence, "chart_label": caption,
            "span": 1.06 * sum(chart["floats"]["abc"]), "reference_q": old["poses"][0]["q_deg"],
            "initial_tip": parent.TIP_SEEDS[name], "cuts": cuts, "blocked": prove_blocks(name, physical),
            "diagnostic": diagnostic, "obj_diagnostic": obj_wire, "refined": refined,
        })
    model = {"schema": "uru.02g5.research-atlas.v1", "cases": cases, "parent_stage": parent.PREVIOUS_STAGE,
             "input_evidence_sha256": {name: hashes[name] for name in pinned}, "figures": comparisons}
    records.write(atlas / "research-data.json", model)
    (atlas / "research-data.js").write_bytes(b"UruResearch(" + records.encoded(model).strip() + b");\n")
    records.write(atlas / "manifest.json", records.sealed({
        "schema": "uru.02g5.research-atlas.assets.v1", "files": records.inventory(atlas),
        "model": records.sha(atlas / "research-data.json")}))
    with ZipFile(output / ZIP, "x", compression=ZIP_DEFLATED, compresslevel=2) as archive:
        for name in records.inventory(atlas):
            archive.write(atlas / name, name)
    return atlas


def reopen(atlas, baseline, surface=None):
    manifest = records.unseal(records.read(atlas / "manifest.json"))
    ensure(manifest["files"] == records.inventory(atlas, exclude=("manifest.json",)), "atlas inventory changed")
    data_path = records.member(atlas, "research-data.json")
    model = records.read(data_path)
    ensure(manifest["model"] == records.sha(data_path) and
           (atlas / "research-data.js").read_bytes() == b"UruResearch(" + data_path.read_bytes().strip() + b");\n" and
           tuple(row["case"] for row in model["cases"]) == SCOPE, "analytical ledger changed")
    ensure(records.sha(atlas / "atlas.js") == records.sha(GALLERY), "gallery runtime differs from repaired source")
    inherited = records.member(atlas, "inherited-atlas-manifest.json")
    clear = records.member(atlas, "clear-cap.json")
    ensure(records.sha(inherited) == parent.INHERITED_ATLAS and records.sha(clear) == parent.CLEAR_PACKET,
           "frozen profile or clear-cap proof changed")
    ensure(records.sha(atlas / "atlas.json") == records.unseal(records.read(inherited))["atlas"],
           "frozen physical registry changed")
    originals = {item["case"]: item for item in records.read(atlas / "atlas.json")["cases"]}
    _, reader = boundary_modules()
    for row in model["cases"]:
        name, physical = row["case"], row["physical"]
        ensure(row["physical_id"] == physical_id(physical) and physical == originals[name]["physical"],
               "atlas physical identity changed")
        expect = chart_for(name, physical, records.read(clear))
        ensure(records.encoded([row[key] for key in ("chart", "chart_evidence", "chart_label")]) ==
               records.encoded(expect),
               "chart differs from independently bound physical expression")
        expected_lines = LINES if name == "02-typical90" else ()
        for call, (label, start, finish) in zip(row["cuts"], expected_lines, strict=True):
            typed = reader.reopen(physical, call["packet"])
            ensure(call["label"] == label and tuple(typed["start"]) == start and tuple(typed["finish"]) == finish,
                   "line packet changed endpoints or ordering")
        ensure([(b["tip"], b["ray"]) for b in row["blocked"]] == BLOCKS.get(name, []), "heading roster changed")
        for block in row["blocked"]:
            ensure(parent.verify_downloaded_heading(physical, block["tip"], block) and
                   read_grade(row, block["tip"]) == ("YES", "NO"), "blocked query did not replay")
        js, obj, refined = row["diagnostic"], row["obj_diagnostic"], row["refined"]
        ensure(js["format"] == "JS" and not js["engineering_export"] and
               records.sha(records.member(atlas, js["path"])) == js["sha256"], "diagnostic JS changed")
        if name == "02-typical90":
            ensure(obj is not None, "research atlas lost the paired OBJ")
            obj_file = records.member(baseline / "surface", f"assets/{js['key']}.obj")
            with TemporaryDirectory(prefix="URU OBJ wire ") as work:
                recreated = pack_obj(obj_file, js["key"], Path(work) / Path(obj["path"]).name, js["scope"])
            ensure(recreated == obj and records.sha(records.member(atlas, obj["path"])) == obj["packed_sha256"],
                   "browser OBJ wire did not reopen from the frozen numerical source")
            paths = refined_sources(surface, physical)
            if paths is not None:
                with TemporaryDirectory(prefix="URU refined preview ") as work:
                    standalone = Path(work)
                    (standalone / "diagnostic").mkdir()
                    recreated = refined_display(surface, physical, standalone)
                ensure(refined == recreated and all(records.sha(records.member(atlas, wire["path"])) ==
                       wire.get("packed_sha256", wire["sha256"]) for wire in refined.values()),
                       "refined atlas wires did not replay from sealed diagnostic inputs")
            else:
                ensure(refined is None, "refined display has no scientific receipts")
        else:
            ensure(obj is None and refined is None, "unexpected wire scope")
    return model


def same_request(artifact, row, schema):
    ensure(artifact["schema"] == schema and artifact["case"] == row["case"] and
           artifact["physical"] == row["physical"] and artifact["physical_id"] == physical_id(row["physical"])
           and artifact["task"] == "full-pointing" and artifact["frame"] == "shoulder-xyz"
           and artifact["units"] == "model", "export changed physical request or scope")


def verify_point(artifact, row):
    same_request(artifact, row, "uru.02g5.atlas-point.v1")
    tip = artifact["tip"]
    ensure(len(tip) == 3 and all(str(Q(value)) == value for value in tip), "export tip is not exact canonical XYZ")
    position, full = read_grade(row, tip)
    ensure((position, full) == (artifact["reach"], artifact["full_pointing"]), "wrong independent point grade")
    ensure(artifact["full_certificate"] == (row["chart_evidence"] if full == "YES" else None),
           "point lost or forged its universal pointing certificate")
    witness = artifact["position_witness"]
    if position == "YES":
        ensure(witness is not None, "reachable control has no independently checkable pose")
    if witness is not None:
        ensure(position != "NO", "position witness conflicts with proved exclusion")
        parent.verify_downloaded_pose(row["physical"], tip, witness)
    block = next((item for item in row["blocked"] if item["tip"] == tip), None)
    ensure(artifact["missing_heading"] == block and
           (block is None or parent.verify_downloaded_heading(row["physical"], tip, artifact["missing_heading"])),
           "missing direction detached from its independent strict proof")


def verify_section(artifact, row, expected_index, wire, variant="control"):
    same_request(artifact, row, "uru.02g5.atlas-section.v1")
    _, reader = boundary_modules()
    diagnostic = (row["refined"][wire] if variant == "refined" else
                  row["diagnostic"] if wire == "JS" else row["obj_diagnostic"])
    ensure(artifact["displayed_mesh"] == {"sha256": diagnostic["sha256"], "format": wire,
                                          "status": "diagnostic", "variant": variant, "engineering_export": False},
           "section display bytes or qualification changed")
    cut = reader.reopen(row["physical"], artifact["analytic_cut"])
    ensure(cut == row["cuts"][expected_index]["packet"], "section changed physical line or cut order")
    return cut


def verify_csv(path, cut, identity):
    expected = [["status", "physical_id", "dimension", "closed", "t_start_lo", "t_start_hi",
                 "t_finish_lo", "t_finish_hi"]]
    for r in cut["intervals"]:
        expected.append(["INTERVAL", identity, "1", "true", *r["start"], *r["finish"]])
    for r in cut["contacts"]:
        expected.append(["CONTACT", identity, "0", "true", *r["parameter"], *r["parameter"]])
    for r in cut["unresolved"]:
        lo, hi = r["range"]
        expected.append(["OPEN", identity, "", "", lo, lo, hi, hi])
    if len(expected) == 1:
        expected.append(["EMPTY", identity, "", "", "", "", "", ""])
    with path.open(newline="") as stream:
        ensure(list(csv.reader(stream)) == expected, "CSV changed cut identity, order or endpoints")


def verify_browser(folder, model, legacy):
    result = records.read(folder / "browser.json")
    names = [row["case"] for row in legacy["cases"]]
    empty = [row["case"] for row in legacy["cases"] if row["layers"]["FL"]["qualification"] == "exact-empty"]
    ensure(result["status"] == "PASS" and not result["external_attempts"] and not result["errors"]
           and result["normal_routes"] == names == result["fallback_routes"] and len(names) == len(set(names)) == 40
           and result["exact_empty"] == empty and len(empty) == 16, "offline routes or empty-case replay incomplete")
    rows = {row["case"]: row for row in model["cases"]}
    for name, case in POINT_EXPORTS.items():
        artifact = records.read(folder / f"{name}.json")
        verify_point(artifact, rows[case])
        if name == "clicked":
            ensure(artifact["tip"][1] == "0" and artifact["tip"] != parent.TIP_SEEDS[case],
                   "clicked receipt did not inspect the selected section")
        else:
            ensure(artifact["tip"] == EXPECTED_TIPS[name], "downloaded control used another tip")

    row = rows["02-typical90"]
    cut = verify_section(records.read(folder / "section.json"), row, 0, "JS")
    verify_csv(folder / "section.csv", cut, row["physical_id"])
    cut = verify_section(records.read(folder / "paired-js.json"), row, 5, "JS")
    verify_csv(folder / "paired.csv", cut, row["physical_id"])
    verify_section(records.read(folder / "paired-obj.json"), row, 5, "OBJ")
    refined_sections = 0
    if row["refined"]:
        verify_section(records.read(folder / "refined-js.json"), row, 6, "JS", "refined")
        verify_section(records.read(folder / "refined-obj.json"), row, 6, "OBJ", "refined")
        refined_sections = 2
    valid = records.read(folder / "point.json")
    open_point = records.read(folder / "open.json")
    blocked = records.read(folder / "exclusion.json")
    proposals = {
        "physical": (dict(valid, physical=rows["02-narrow"]["physical"]), row),
        "case": (dict(valid, case="02-narrow"), row),
        "full-proof": (dict(valid, full_certificate=None), row),
        "forged-universal": (dict(open_point, full_pointing="YES", full_certificate=row["chart_evidence"]), rows["10-narrow"]),
        "missing-direction": (dict(blocked, missing_heading=None), row),
        "wrong-tip": (dict(valid, tip=["3", "0", "0"]), row),
        "wrong-task": (dict(valid, task="reach"), row),
    }
    rejected = []
    for name, (packet, profile) in proposals.items():
        try:
            verify_point(packet, profile)
        except ValueError:
            rejected.append(name)
        else:
            raise ValueError(f"accepted mutated export: {name}")
    return {"point_downloads": len(POINT_EXPORTS), "section_downloads": 3 + refined_sections, "csv_downloads": 2,
            "rejected_export_mutations": rejected, "exact_empty": len(empty),
            "gallery_routes": {"normal": len(names), "fallback": len(names)}, "live_profiles": list(SCOPE)}


def offline(output, baseline, browser=False, replay=False, surface=None):
    with TemporaryDirectory(prefix="URU offline 02G5 ") as temporary:
        work = Path(temporary)
        atlas = work / "Standalone research atlas"
        with ZipFile(output / ZIP) as archive:
            ensure(set(entries(archive)) == set(records.inventory(output / "atlas")), "offline archive membership changed")
            recover(archive, atlas)
        ensure(records.inventory(atlas) == records.inventory(output / "atlas"), "offline asset bytes differ")
        model = reopen(atlas, baseline, surface)
        checks = None
        if browser:
            target = work if replay else output
            with (target / "browser.log").open("wb") as log:
                command = ["node", str(ROOT / "scripts/check_uru_02g5_atlas.cjs"), str(atlas), str(target / "browser")]
                run = subprocess.run(command, stdout=log, stderr=log, timeout=420, check=False)
            ensure(run.returncode == 0, (target / "browser.log").read_text())
            checks = verify_browser(target / "browser", model, records.read(atlas / "atlas.json"))
        elif replay and (output / "browser/browser.json").is_file():
            checks = verify_browser(output / "browser", model, records.read(atlas / "atlas.json"))
        return {"schema": "uru.02g5.atlas-verification.v1", "archive_sha256": records.sha(output / ZIP),
                "zip_reopened": True, "inventory_files": len(records.inventory(atlas)),
                "physical_cut_packets": sum(len(row["cuts"]) for row in model["cases"]), "browser": checks,
                "engineering_solid_export": False}


def main():
    cli = ArgumentParser(description=__doc__)
    for name in ("previous", "integration", "brief", "baseline", "output", "topology", "figures", "surface"):
        cli.add_argument("--" + name, type=Path, required=name not in {"topology", "figures", "surface"})
    cli.add_argument("--browser", action="store_true")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    output = args.output.resolve()
    for path in (ROOT, args.previous, args.integration, args.brief, args.baseline, args.topology, args.figures, args.surface):
        if path:
            ensure(not output.is_relative_to(path.resolve()) and not path.resolve().is_relative_to(output),
                   "choose a new delivery directory separate from source and frozen inputs")
    report = output / "atlas-verification.json"
    if not args.verify:
        assemble(args.previous, args.integration, args.brief, args.baseline, output, args.topology, args.figures, args.surface)
    receipt = offline(output, args.baseline, args.browser, args.verify, args.surface)
    if args.verify:
        ensure(receipt == records.read(report), "independent atlas record differs from release receipt")
    else:
        records.write(report, receipt)
    print(receipt)


if __name__ == "__main__":
    main()
