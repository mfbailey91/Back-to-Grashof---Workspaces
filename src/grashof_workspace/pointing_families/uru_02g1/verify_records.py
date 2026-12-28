"""Rebuild counts from historical checked evidence and reject forged claims."""
from collections import Counter
from pathlib import Path
import re
from shutil import copy2
import subprocess
import sys
from tempfile import TemporaryDirectory

from ..uru_02g_atlas.run_state import stage_record
from .records import claim, encoded, member, read, result, sha, write

ROSTERS = {
    "G3": ("topology.json",),
    "F1a": ("cache-control.json", "focused-tests.log", "historical-defects.log"),
}


def bind_historical_files(stage, directory, parent):
    original = stage_record(parent / stage)
    candidate = stage_record(directory)
    if candidate["files"] != original["files"]:
        raise ValueError(f"{stage}: historical proof inventory differs from pinned bytes")
    return candidate


def g3_science(packet):
    from ..uru_02g_atlas.run_state import reopen

    packet = reopen(packet)
    rows = packet["rows"]
    ids = [row["physical_id"] for row in rows]
    if len(ids) != len(set(ids)) or any(row["decision"] not in {"ACCEPT", "PARTIAL"} for row in rows):
        raise ValueError("duplicate physical identity or invalid topology disposition")
    counts = Counter(row["decision"] for row in rows)
    return {"decision": "PARTIAL" if counts["PARTIAL"] else "ACCEPT",
            "summary": {"profiles": len(rows), "decisions": dict(counts),
                        "half_open_10_threshold_proved": all(row["partition"] is not None
                                                            for row in packet["arm10_partitions"]),
                        "half_open_06_threshold_proved": packet["arm06_opening_box"]["passed"]},
            "work": {"parameter_partitions": sum(row["visited"] for row in packet["arm10_partitions"]) +
                     sum(len(cover or "") for cover in packet["arm06_opening_box"]["covers"].values())}}


def foundation_science(directory, source):
    from ..uru_02g_atlas.run_state import reopen

    command = (sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q",
               "tests/test_uru_02f5f1_foundation.py")
    completed = subprocess.run(command, cwd=source, check=True, capture_output=True, text=True)
    reported = re.findall(r"\b(\d+) passed\b", completed.stdout)
    archive = re.findall(r"\b(\d+) passed\b", (directory / "focused-tests.log").read_text())
    if len(reported) != 1 or reported != archive:
        raise ValueError("F1a: historical test roster or count differs")
    cache = reopen(read(directory / "cache-control.json"))
    return {"decision": "ACCEPT",
            "summary": "Historical cache and predicate defects reproduced and corrected",
            "work": {"tests": int(reported[0]), "cache_attacks_rejected": cache["mutations_rejected"]}}


def check_claim(stage, directory, parent, checked):
    record = bind_historical_files(stage, directory, parent)
    if record["result"] != checked:
        raise ValueError(f"{stage}: historical scientific summary differs from checked evidence")
    return checked


def copy_record(context, destination, stage):
    source = context.parent / "stages" / stage
    target = destination / stage
    target.mkdir()
    for name in (*ROSTERS[stage], "stage.json"):
        copy2(member(source, name), target / name)


def produce(directory, context, upstream):
    for stage in ROSTERS:
        copy_record(context, directory, stage)


def read_stage(directory, context, upstream):
    from ..uru_02g_atlas.run_state import read as legacy_read, seal
    from .records import digest

    parent = context.parent / "stages"
    checked = {
        "G3": g3_science(read(directory / "G3/topology.json")),
        "F1a": foundation_science(directory / "F1a", context.source),
    }
    for stage, rebuilt in checked.items():
        check_claim(stage, directory / stage, parent, rebuilt)
    verified_controls = []
    with TemporaryDirectory(prefix="uru 02g1 record controls ") as tmp:
        for mutation, stage in (("M03", "G3"), ("M04", "F1a")):
            target = Path(tmp) / stage
            target.mkdir()
            for name in ROSTERS[stage]:
                copy2(directory / stage / name, target / name)
            forged = legacy_read(directory / stage / "stage.json")
            if stage == "G3":
                forged["result"]["decision"] = "ACCEPT"
                forged["result"]["summary"]["decisions"] = {"ACCEPT": 108}
            else:
                forged["result"]["work"]["tests"] = 1000
            write(target / "stage.json", seal({k: v for k, v in forged.items() if k != "sha256"}))
            try:
                check_claim(stage, target, parent, checked[stage])
            except ValueError as error:
                if "scientific summary" not in str(error):
                    raise
                verified_controls.append(claim("mutation", "ACCEPT", str(error), request=mutation,
                                                proof=(f"{stage}/stage.json",)))
            else:
                raise ValueError(f"{mutation}: fraudulent historical claim passed")
    return result("C01", verified_controls + [
        claim("historical-topology-census", "ACCEPT", "checked-historical-rows",
              proof=("G3/topology.json", "G3/stage.json"), detail=checked["G3"]),
        claim("historical-foundation-roster", "ACCEPT", "reran-exact-test-roster",
              proof=("F1a/cache-control.json", "F1a/focused-tests.log"), detail=checked["F1a"]),
    ], {"historical_records": len(checked), "resealed_false_claims_rejected": len(verified_controls)})
