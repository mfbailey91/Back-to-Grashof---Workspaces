"""Read-only input authentication and a reproducible stage DAG."""
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

from ..uru_02g1.dependencies import git, ledger, runtime, source_fingerprint
from .records import digest, inventory, member, read, sha, unseal

BASE = "8da65089063aed7486f8479ae710e1b31474372f"
BASE_TREE = "4cd1091425be7091de8a2cf9a381354b78c2b0ea"
BRANCH = "codex/uru-02g2-boundary-verification"
KIT_LEDGER = "2f5a381608f7a912de429737572f998a5c62bab1172e2c0730a10aebbeda592d"
DAG = {"D00": (), "D01": ("D00",), "D02": ("D01",), "D03": ("D01",),
       "D04": ("D03",), "D05": ("D03",), "D06": ("D03",), "D07": ("D01",),
       "D08": ("D04", "D05", "D06"), "D09": ("D02", "D07", "D08"),
       "D10": tuple(f"D{i:02d}" for i in range(10))}
ARCHIVE = "URU_02G1_Reproducibility.zip"
OLDER_ARCHIVE = "URU_Through_02G_Reproducibility.zip"


def source_code(source):
    code = source_fingerprint(source)
    web = source / "docs/paper/interactive/uru_joint_workspace_atlas_02g2"
    code.update({p.relative_to(source).as_posix(): sha(p) for p in web.rglob("*") if p.is_file()})
    return code


def older_default(source, pin):
    listings = git(source, "worktree", "list", "--porcelain")
    for entry in listings.split("\n\n"):
        lines = dict(line.split(" ", 1) for line in entry.splitlines() if " " in line)
        if lines.get("branch") == "refs/heads/codex/uru-5f1-through-02g":
            return Path(lines["worktree"]) / "results/pointing_program/02g_atlas" / pin["antecedent"]["run"]
    raise ValueError("supply --older with the verified 02G run")


def authenticate_parent(parent, pin):
    archive = member(parent, ARCHIVE)
    if sha(archive) != pin["archive_sha256"]:
        raise ValueError("pinned source archive checksum differs")
    import json
    with ZipFile(archive) as content:
        parent_manifest = unseal(json.loads(content.read("manifest.json")))
    if (parent_manifest["source"]["commit"] != BASE
        or parent_manifest["members"].get("parent/"+OLDER_ARCHIVE) != pin["antecedent"]["sha256"]):
        raise ValueError("parent archive source or antecedent differs")
    root = parent / "stages"
    if {path.name for path in root.iterdir() if path.is_dir()} != set(pin["stages"]):
        raise ValueError("parent stage roster differs from the pin")
    acknowledged = {}
    for code, requirement in pin["stages"].items():
        path = member(root / code, "stage.json")
        saved = unseal(read(path))
        found = inventory(root / code, exclude=("stage.json", ".DS_Store"))
        if (sha(path) != requirement["file_sha256"] or saved["files"] != found
            or saved["science"]["status"] != requirement["status"]
            or digest(saved["science"]) != requirement["science_sha256"]
            or parent_manifest["stages"][code] != requirement["science_sha256"]):
            raise ValueError(f"parent evidence identity differs: {code}")
        acknowledged[code] = requirement["science_sha256"]
    for name, expected in pin["provenance"].items():
        if sha(member(parent, name)) != expected:
            raise ValueError(f"changed parent provenance: {name}")
    return parent_manifest, acknowledged


@dataclass(frozen=True)
class Context:
    source: Path
    kit: Path
    parent: Path
    older: Path
    output: Path
    workers: int
    command: tuple
    authority: dict
    code: dict
    versions: dict
    baseline_source: Path | None
    scratch: Path | None = None


def load_context(source, kit, parent, output, run_id, workers, command=(),
                 *, older=None, snapshot=None, scratch=None):
    source, kit, parent = (Path(path).resolve(strict=True) for path in (source, kit, parent))
    output = Path(output).resolve()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", run_id) or output.name != run_id:
        raise ValueError("run ID must equal the output directory basename")
    if not isinstance(workers, int) or not 1 <= workers <= 32:
        raise ValueError("workers must be between 1 and 32")
    if sha(member(kit, "SHA256SUMS")) != KIT_LEDGER:
        raise ValueError("wrong 02G.2 package ledger")
    inputs = ledger(kit)
    pin = read(kit / "contracts/baseline.json")
    contract = read(kit / "contracts/work.json")
    if tuple((row["id"], tuple(row["requires"])) for row in contract["stages"]) != tuple(DAG.items()):
        raise ValueError("work DAG differs")
    if (pin["base"], pin["tree"]) != (BASE, BASE_TREE):
        raise ValueError("wrong baseline revision and tree")
    baseline_source = parent.parents[3] if not snapshot else None
    older = Path(older).resolve(strict=True) if older is not None else older_default(source, pin).resolve(strict=True)
    if any(output.is_relative_to(value) or value.is_relative_to(output) for value in (kit, parent, older)):
        raise ValueError("output overlaps a read-only input root")
    code = source_code(source)
    if not snapshot:
        if git(source, "rev-parse", BASE + "^{tree}") != BASE_TREE:
            raise ValueError("wrong historical source tree")
        if subprocess.run(["git", "-C", str(source), "merge-base", "--is-ancestor", BASE, "HEAD"]).returncode:
            raise ValueError("invalid successor ancestry")
        if git(baseline_source, "rev-parse", "HEAD") != BASE or git(baseline_source, "status", "--porcelain", "--untracked-files=no"):
            raise ValueError("baseline checkout has changed")
    elif snapshot["baseline"] != BASE or snapshot["files"] != code:
        raise ValueError("portable source snapshot differs")
    parent_manifest, receipts = authenticate_parent(parent, pin)
    if baseline_source is not None:
        for name, checksum in parent_manifest["source"]["files"].items():
            if sha(member(baseline_source, name)) != checksum:
                raise ValueError(f"active parent source differs from archive: {name}")
    old_archive = older / pin["antecedent"]["rel"]
    if not snapshot and sha(member(older, pin["antecedent"]["rel"])) != pin["antecedent"]["sha256"]:
        raise ValueError("different 02G antecedent")
    if snapshot and old_archive.exists() and sha(old_archive) != pin["antecedent"]["sha256"]:
        raise ValueError("different portable 02G antecedent")
    authority = {"baseline": BASE, "tree": BASE_TREE, "parent_name": pin["run"],
                 "parent_archive": pin["archive_sha256"], "older_archive": pin["antecedent"]["sha256"],
                 "parent_stages": receipts, "parent_source": digest(parent_manifest["source"]["files"]),
                 "kit": digest(inputs), "numerical_policy": inputs["contracts/geometry_policy.json"]}
    return Context(source, kit, parent, older, output, workers, tuple(command), authority,
                   code, runtime(), baseline_source, scratch)


def identity(stage, context, upstream):
    if tuple(upstream) != DAG[stage]:
        raise ValueError(f"{stage}: wrong dependency roster")
    return {"stage": stage, "authority": digest(context.authority), "source": digest(context.code),
            "runtime": context.versions, "prerequisites": {key: val["science_sha256"] for key, val in upstream.items()}}
