#!/usr/bin/env python3
"""Replay the real 02F.4A detached-position adversary with the successor readers."""
from __future__ import annotations

import argparse
import csv
import gzip
import shutil
import tempfile
from dataclasses import replace
from pathlib import Path

import compare_uru_02f4_grids as compare
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.transfers import _read_atlas, check_study
from grashof_workspace.pointing_families.uru_02f4.atlas import Evaluator
from grashof_workspace.pointing_families.uru_02f4.bank import CSV_FIELDS, csv_row, open_dataset, read
from grashof_workspace.pointing_families.uru_02f4.grid import Lattice
from grashof_workspace.pointing_families.uru_02f4.history import HistoricalPositions


def seal(path, packet):
    packet["sha256"] = digest({key: value for key,value in packet.items() if key != "sha256"})
    path.write_bytes(encoded(packet))


def must_reject(callback):
    try:
        callback()
    except ValueError as error:
        return str(error)
    raise AssertionError("resealed mutation was admitted")


def check_position_layer(release):
    study = read(release / "evidence/native-final/w5-local.study.json")
    study["atlas"]["layer"] = "position"
    slug, selected = study["atlas"]["grid"], study["atlas"]["index"]
    original = release / "grids"
    assert (slug, selected) == ("w5-14-local", 7320)
    accepted = check_study(study, grids=original)["atlas_scope"]
    assert accepted == "center"
    with tempfile.TemporaryDirectory(prefix="uru-02f4b-position-") as path:
        scratch = Path(path)
        shutil.copytree(original / slug, scratch / slug)
        shutil.copyfile(original / "inputs.json", scratch / "inputs.json")
        registry = read(original / "registry.json")
        index = read(original / slug / "index.json")
        shard = next(record for record in index["shards"]
                     if record["start"] <= selected < record["start"] + record["count"])
        shard_file = scratch / slug / shard["path"]
        packet = read(shard_file)
        row = packet["rows"][selected - shard["start"]]
        assert row["full"]["status"] == "FULL"
        before = row["limited_position"].copy()
        row["limited_position"].update(status="NO", strict_status="NO",
                                       method="position-exclusion", source="frozen-02F2-position",
                                       evidence_id="1" * 64, shard_sha256="2" * 64)
        count = index["counts"]["position"]
        count[before["status"]] -= 1
        count["NO"] = count.get("NO", 0) + 1
        seal(shard_file, packet)
        shard["sha256"] = packet["sha256"]
        seal(scratch / slug / "index.json", index)
        registry["datasets"][slug].update(sha256=index["sha256"], counts=index["counts"])
        seal(scratch / "registry.json", registry)
        with gzip.open(scratch / slug / "centers.csv.gz", "wt", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(CSV_FIELDS)
            for item in index["shards"]:
                writer.writerows(map(csv_row, read(scratch / slug / item["path"])["rows"]))
        rejection = must_reject(lambda: check_study(study, grids=scratch))
        oracle = read(release / "evidence/grading/recomputed-oracle.json")["local"]
        mask = compare.expected_rows(scratch, {"local": oracle})[slug]
        assert mask["full"] == oracle["full"]
        assert not mask["accepted"] and any("contradicts" in item for item in mask["integrity_errors"])
        model = Evaluator(Lattice.create(read(original / "inputs.json")[slug]))
        reopen = must_reject(lambda: open_dataset(scratch, slug, model))
    return {"grid":slug, "index":selected, "p":row["p"], "request_id":row["request_id"],
            "full":row["full"], "before":before, "altered":row["limited_position"],
            "original_study_scope":accepted, "resealed_study_rejected":rejection,
            "independent_masks_unchanged":True, "comparison_scope":mask["position_scope"],
            "comparison_errors":mask["integrity_errors"], "complete_replay_rejected":reopen}


def check_membership(release, volume):
    root = release / "grids"
    name = "W-released-27"
    model = Evaluator(Lattice.create(read(root / "inputs.json")[name]))
    with HistoricalPositions(volume) as history:
        first = next(history.iter_positions(model.lattice.native))
        accepted, _ = model.row(first.index, archive=first)
        assert model.verify_row(accepted, archive=first)[0]
        study = {"atlas":{"schema":"uru.02f4.study-view.v1", "grid":name,
                          "dataset_id":model.grid["id"], "axis":"z", "slice":0,
                          "layer":"position", "index":first.index,
                          "proof_id":accepted["full"]["evidence_id"]}}
        detached_scope = _read_atlas(study, model.lattice.query(first.index), root)
        assert detached_scope == "center-position-unverified"
        forged = replace(first, evidence_id="1" * 64)
        bad_evidence = must_reject(lambda: model.row(first.index, archive=forged))
        bad_center = must_reject(lambda: model.row(first.index + 1, archive=first))
        wrong = Evaluator(Lattice.create(read(root / "inputs.json")["W-edited-27"]))
        bad_grid = must_reject(lambda: wrong.row(first.index, archive=first))
    return {"grid":name, "index":first.index, "request_id":first.request_id,
            "evidence_id":first.evidence_id, "archive_shard":first.shard_sha256,
            "genuine_member_reopened":True, "detached_position_scope":detached_scope,
            "changed_evidence_rejected":bad_evidence,
            "other_center_rejected":bad_center, "other_grid_rejected":bad_grid}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--volume", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = {"detached_position":check_position_layer(args.release),
              "archive_membership":check_membership(args.release, args.volume)}
    with args.report.open("xb") as out:
        out.write(encoded(report))


if __name__ == "__main__":
    main()
