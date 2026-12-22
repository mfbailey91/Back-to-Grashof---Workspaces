"""Evidence-derived reports and portable release membership."""
import csv
import os
import xml.etree.ElementTree as ET
from io import StringIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from .archives import entries, recover
from .dependencies import BASE, REVIEWED, DAG, git
from .records import claim, digest, encoded, inventory, member, read, result, sealed, sha, unseal, write

BUNDLE = "URU_02G1_Reproducibility.zip"
PARENT_ZIP = "URU_Through_02G_Reproducibility.zip"
RELEASE_FILES = ("stage.json", "ARCHIVE_SHA256SUMS")
SOURCE_ROOTS = ("src", "scripts", "tests", "configs", "docs", "AGENTS.md", "README.md", "pyproject.toml")


def table(rows, fields):
    text = StringIO(newline="")
    out = csv.DictWriter(text, fields, lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    return text.getvalue()


def reports(upstream):
    all_claims = []
    stage_rows = []
    for stage, record in upstream.items():
        science = record["science"]
        stage_rows.append({"stage": stage, "decision": science["status"], "checked": len(science["claims"]),
                           "science_sha256": record["science_sha256"], "evidence": f"../{stage}/stage.json"})
        for row in science["claims"]:
            all_claims.append({"stage": stage, **row})
    pending = [row for row in all_claims if row["status"] in {"PARTIAL", "REJECT", "BLOCKED"}]
    review = ["# URU Work 02G.1 review", "",
              f"Pinned branch parent `{BASE}`. Reviewed scientific source `{REVIEWED}`.", "",
              "| Stage | Decision | Claims |", "| --- | --- | --- |"]
    review.extend(f"| {row['stage']} | {row['decision']} | {row['checked']} |" for row in stage_rows)
    review.extend(["", "The geometry audit, fixed-tip classifications, continuous topology and browser delivery "
                   "have separate stage receipts. Surface estimates are numerical.", "",
                   "[Offline atlas](../C08/atlas/index.html) · [Acceptance ledger](acceptance.csv) · "
                   "[Claims](claims.json) · [Open issues](OPEN_ISSUES.md)", ""])
    problems = ["# Open issues", "", f"{len(pending)} claims require further evidence or were refuted.", ""]
    for row in pending:
        key = row["request"] or row["physical"] or row["task"]
        proof = ", ".join(f"../{row['stage']}/{name}" for name in row["proof"])
        problems.append(f"- {row['stage']} {row['status']} — {key}. {row['reason']}. {proof}".rstrip())
    commands = """# Reproduce

Use the Python environment with assertions enabled. Export these variables in the isolated successor checkout.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export RUN_ID=uru_02g1_001
export OUT="$PWD/results/pointing_program/02g1_uru/$RUN_ID"
python scripts/uru_02g1.py --kit "$KIT" --parent "$PARENT" --output "$OUT" --run-id "$RUN_ID" --stage all --dry-run
python scripts/uru_02g1.py --kit "$KIT" --parent "$PARENT" --output "$OUT" --run-id "$RUN_ID" --workers 4 --stage all --resume
python scripts/verify_uru_02g1.py --kit "$KIT" --parent "$PARENT" --output "$OUT"
python scripts/verify_uru_02g1.py --kit "$KIT" --parent "$PARENT" --output "$OUT" --pack
python scripts/verify_uru_02g1.py --portable "$OUT/URU_02G1_Reproducibility.zip"
```

Set KIT to the extracted 02G.1 package and PARENT to the frozen 02G run.
Set NODE_PATH and PA_POINTING_CHROME for the offline Playwright checks.
Use URU_02G1_INTERRUPT=C00:before-install or C00:after-install for an interrupted
run in a separate output directory. Repeat with --resume and compare with
`verify_uru_02g1.py ... --compare "$OTHER_OUT"`. Run IDs, paths, timing and
worker count belong to provenance and are excluded from the canonical comparison.
"""
    return {
        "acceptance.csv": table(stage_rows, ("stage", "decision", "checked", "science_sha256", "evidence")).encode(),
        "claims.json": encoded(all_claims),
        "REVIEW.md": ("\n".join(review) + "\n").encode(),
        "OPEN_ISSUES.md": ("\n".join(problems) + "\n").encode(),
        "REPRODUCE.md": commands.encode(),
    }


def data_tables(context):
    """Publish views of checked source records without regrading any tip."""
    from ..uru_02f5f.baseline import read_stream

    stages = context.output / "stages"
    parent = context.parent / "stages"
    initial = {row["request"]: row for stage in ("G1", "G2")
               for row in read_stream(parent / stage / "points.jsonl.gz")}
    supplemental = {row["request"] for row in
                    read(parent / "02G.release/proofs/near-turn-addendum.json")["rows"]}
    points = []
    for row in read_stream(stages / "C02/original.jsonl.gz"):
        old = initial[row["request"]]
        points.append({"physical_id": row["physical_id"], "request": row["request"],
                       "tip": " ".join(row["tip"]), "first_pass": old["combined"],
                       "published_parent": "NO" if row["request"] in supplemental else old["combined"],
                       "successor": row["combined"], "proof": row["sha256"]})
    transfers = {row["request"]: row for row in read_stream(stages / "C03/transfers.jsonl.gz")}
    holdouts = []
    for row in read(parent / "H1/summary.json")["rows"]:
        variant = transfers.get(row["request"])
        holdouts.append({"physical_id": row["physical_id"], "request": row["request"],
                         "tip": " ".join(row["tip"]), "parent": row["combined"],
                         "successor": variant["grade"] if variant else row["combined"],
                         "proof": variant["sha256"] if variant else ""})
    edges = []
    for row in read(stages / "C05/edges.json"):
        edges.append({"case": "01-typical90", "layer": "FL", "tips": encoded(row["points"]).decode().strip(),
                      "grades": " ".join(row["grade"]), "events": encoded(row["events"]).decode().strip()})
    for row in read(stages / "C06/reach02-edges.json")["examples"]:
        edges.append({"case": "02-typical90", "layer": "RL", "tips": encoded(row["tips"]).decode().strip(),
                      "grades": " ".join(row["grades"]), "events": encoded(row["brackets"]).decode().strip()})
    coverage = [{"case": row["case"], "cohort": row["cohort"], "layer": tag,
                 "physical_id": row["physical_id"], "task": layer["task"],
                 "qualification": layer["qualification"], "source": layer["source_stage"],
                 "evidence": layer["reconstruction_evidence"], "solid_export": layer["solid_export"]}
                for row in read(stages / "C08/atlas/atlas.json")["cases"]
                for tag, layer in row["layers"].items()]
    return {
        "point_parity.csv": table(points, ("physical_id", "request", "tip", "first_pass", "published_parent",
                                          "successor", "proof")).encode(),
        "holdouts.csv": table(holdouts, ("physical_id", "request", "tip", "parent", "successor", "proof")).encode(),
        "edges.csv": table(edges, ("case", "layer", "tips", "grades", "events")).encode(),
        "coverage.csv": table(coverage, ("case", "cohort", "layer", "physical_id", "task", "qualification",
                                         "source", "evidence", "solid_export")).encode(),
        "mesh_audit.json": (stages / "C06/inventory.json").read_bytes(),
        "benchmark.json": (stages / "C03/timing-summary.json").read_bytes(),
        "topology.csv": (stages / "C07/topology.csv").read_bytes(),
        "scalar_events.csv": (stages / "C07/scalar_events.csv").read_bytes(),
    }


def suite_command(source):
    roster = sorted({path.relative_to(source).as_posix()
                     for pattern in ("test_uru_02f*.py", "test_uru_02g_atlas*.py", "test_uru_02g1*.py")
                     for path in (source / "tests").glob(pattern)})
    return [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "-q", *roster]


def suite_environment(source):
    return dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (source / "src", source / "scripts"))),
                PYTHONDONTWRITEBYTECODE="1", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")


def verify_test_run(directory, context):
    xml = ET.parse(member(directory, "tests.xml")).getroot()
    actual = [(node.get("classname"), node.get("name")) for node in xml.iter("testcase")]
    if len(actual) != len(set(actual)):
        raise ValueError("duplicate test case in regression receipt")
    command = [*suite_command(context.source), "--collect-only"]
    collected = subprocess.check_output(command, cwd=context.source, text=True,
                                        env=suite_environment(context.source))
    expected = []
    for line in collected.splitlines():
        if line.startswith("tests/") and "::" in line:
            path, name = line.split("::", 1)
            qualname = path.removesuffix(".py").replace("/", ".")
            if "::" in name:
                cls, name = name.rsplit("::", 1)
                qualname += "." + cls.replace("::", ".")
            expected.append((qualname, name))
    if sorted(actual) != sorted(expected) or not actual:
        missing = sorted(set(expected) - set(actual))
        unrelated = sorted(set(actual) - set(expected))
        raise ValueError(f"regression test roster mismatch: missing {missing[:3]}, unrelated {unrelated[:3]}")
    aggregate = {item: sum(node.find(item) is not None for node in xml.iter("testcase"))
                 for item in ("failure", "error", "skipped")}
    return {"collected": len(actual), "passed": len(actual) - sum(aggregate.values()),
            **aggregate, "roster_sha256": digest(sorted(actual))}


def produce(directory, context, upstream):
    for name, data in {**reports(upstream), **data_tables(context)}.items():
        (directory / name).write_bytes(data)
    command = [*suite_command(context.source), "--junitxml", str(directory / "tests.xml")]
    environment = {**suite_environment(context.source), "URU02G1_NEGATIVE_KIT": str(context.kit),
                   "URU02G1_NEGATIVE_PARENT": str(context.parent), "URU02G1_NEGATIVE_RUN": str(context.output)}
    tested = subprocess.run(command, cwd=context.source, text=True, capture_output=True, env=environment)
    (directory / "tests.log").write_text(tested.stdout + tested.stderr)
    write(directory / "tests.json", verify_test_run(directory, context))


def read_stage(directory, context, upstream):
    for name, expected in {**reports(upstream), **data_tables(context)}.items():
        if (directory / name).read_bytes() != expected:
            raise ValueError(f"release report does not match independent stage decisions: {name}")
    tests = verify_test_run(directory, context)
    if read(directory / "tests.json") != tests:
        raise ValueError("regression test capsule count differs from collected and recorded tests")
    pending = [stage for stage, record in upstream.items() if record["science"]["status"] != "ACCEPT"]
    tests_passed = tests["passed"] == tests["collected"]
    return result("C09", [
        claim("regression-suite", "ACCEPT" if tests_passed else "PARTIAL", "exact-collected-test-roster",
              proof=("tests.xml", "tests.json"), detail=tests),
        claim("canonical-release-ledger", "ACCEPT", "reports-regenerated-from-canonical-reader-results",
              proof=("acceptance.csv", "claims.json")),
        claim("overall-research-scope", "PARTIAL" if pending else "ACCEPT",
              "one-or-more-scopes-have-held-claims" if pending else "all-scopes-accepted",
              proof=("OPEN_ISSUES.md",), detail=pending),
    ], {"reviewed_stages": len(upstream), "tests": tests})


def pack(context, checked):
    if set(checked) != set(DAG):
        raise ValueError("pack requires a verified C00–C09 run")
    source = context.source
    if git(source, "status", "--porcelain", "--", *SOURCE_ROOTS):
        raise ValueError("commit source before creating the portable bundle")
    source_id = git(source, "rev-parse", "HEAD")
    tracked = git(source, "ls-files", "--", *SOURCE_ROOTS).splitlines()
    if not set(context.code) <= set(tracked):
        raise ValueError("runnable source is not fully tracked")
    target = context.output
    destination = target / BUNDLE
    if destination.exists():
        raise ValueError("portable bundle already exists")
    members = {}
    members.update((f"source/{name}", member(source, name)) for name in tracked)
    members.update((f"kit/{name}", context.kit / name) for name in inventory(context.kit))
    for stage in DAG:
        stage_root = target / "stages" / stage
        members.update((f"run/stages/{stage}/{name}", stage_root / name) for name in inventory(stage_root))
    parent_release = context.parent / "stages/02G.release"
    members["parent/" + PARENT_ZIP] = parent_release / PARENT_ZIP
    for name in RELEASE_FILES:
        members["parent/" + name] = parent_release / name
    receipts = target / "verification"
    if receipts.is_dir():
        members.update((f"verification/{name}", receipts / name) for name in inventory(receipts))
    authority = {"base": BASE, "reviewed": REVIEWED, "commit": source_id, "files": context.code}
    manifest = sealed({
        "schema": "uru.02g1.portable.v1", "source": authority,
        "stages": {stage: value["science_sha256"] for stage, value in checked.items()},
        "nested": sorted(name for name in members if name.endswith(".zip")),
        "members": {name: sha(path) for name, path in sorted(members.items())},
    })
    temporary = target / (BUNDLE + ".building")
    with ZipFile(temporary, "x", compression=ZIP_DEFLATED, compresslevel=1) as archive:
        for name, path in members.items():
            archive.write(path, name, compress_type=ZIP_STORED if name.endswith(".zip") else None)
        archive.writestr("manifest.json", encoded(manifest))
    temporary.rename(destination)
    (target / "ARCHIVE_SHA256SUMS").write_text(f"{sha(destination)}  {destination.name}\n")


def verify_archive(path, destination):
    import hashlib

    with ZipFile(path) as archive:
        names = set(entries(archive))
        manifest = unseal(__import__("json").loads(archive.read("manifest.json")))
        if manifest["schema"] != "uru.02g1.portable.v1" or names != set(manifest["members"]) | {"manifest.json"}:
            raise ValueError("portable evidence membership mismatch")
        those_zips = sorted(name for name in names if name.endswith(".zip"))
        mandatory = {"parent/" + PARENT_ZIP, "run/stages/C08/URU_02G1_Offline_Atlas.zip"}
        if those_zips != manifest["nested"] or not mandatory <= set(those_zips):
            raise ValueError("portable nested evidence membership mismatch")
        for name in manifest["members"]:
            with archive.open(name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != manifest["members"][name]:
                    raise ValueError(f"changed portable member {name}")
        recover(archive, destination)
    return manifest


def open_parent(recovered):
    parent = recovered / "parent"
    pins = read(recovered / "kit/contracts/parent.json")
    original = parent / PARENT_ZIP
    if sha(original) != pins["archives"][PARENT_ZIP]:
        raise ValueError("frozen parent archive changed")
    root = recovered / "parent-run"
    with ZipFile(original) as archive:
        mapping = {name: ("stages/02G.release/" + name.removeprefix("handoff/")
                          if name.startswith("handoff/") else name)
                   for name in entries(archive) if name.startswith(("stages/", "handoff/"))}
        recover(archive, root, member_map=mapping)
    for name in RELEASE_FILES:
        (root / "stages/02G.release" / name).write_bytes((parent / name).read_bytes())
    return root
