"""Read-only pinned inputs and dependency identities for the 02G.1 runner."""
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import platform
import re
import subprocess

from .records import digest, member, read, sha

BASE = "9e81168b0b9e45513e244a35404212aad5988f6b"
BASE_TREE = "f7b62c0a2744be272698b3ac5907d3e4d02c4bc7"
REVIEWED = "2d03ef4b7d40eed471d2478882835ae229a69eab"
REVIEWED_TREE = "89bfab59ee2305c060d078f1816ed2a37ec925ac"
BRANCH = "codex/uru-02g1-analytical-closure"
KIT_LEDGER = "2febdca18de0ddd5939b349a4c755a3a2b60d03bc6bc87e1ec5de9053a194f8e"
DAG = {
    "C00": (), "C01": ("C00",), "C02": ("C01",), "C03": ("C02",),
    "C04": ("C01",), "C05": ("C01",), "C06": ("C04", "C05"),
    "C07": ("C02",), "C08": ("C03", "C06", "C07"),
    "C09": ("C00", "C01", "C02", "C03", "C04", "C05", "C06", "C07", "C08"),
}


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def ledger(root, filename="SHA256SUMS"):
    rows = {}
    for line in member(root, filename).read_text().splitlines():
        checksum, name = line.split("  ", 1)
        if name in rows or sha(member(root, name)) != checksum:
            raise ValueError(f"duplicate or changed pinned input {name}")
        rows[name] = checksum
    return rows


def source_fingerprint(source):
    paths = set()
    for folder in ("src", "scripts", "tests", "configs"):
        base = source / folder
        paths.update(p for p in base.rglob("*") if p.is_file() and p.suffix in {".py", ".js", ".cjs", ".json", ".yaml", ".yml", ".toml"}
                     and not any(part.startswith(".") for part in p.relative_to(base).parts))
    for relative in ("docs/pointing_program", "docs/paper/interactive/uru_joint_workspace_atlas_02g",
                     "docs/paper/interactive/uru_joint_workspace_atlas_02g1"):
        paths.update(p for p in (source / relative).rglob("*") if p.is_file())
    paths.update(path for name in ("pyproject.toml", "uv.lock", "requirements.txt")
                 if (path := source / name).is_file())
    return {path.relative_to(source).as_posix(): sha(path) for path in sorted(paths)}


def runtime():
    versions = {}
    for name in ("numpy", "scipy", "scikit-image", "matplotlib", "pytest", "mpmath"):
        try:
            versions[name] = version(name)
        except PackageNotFoundError:
            versions[name] = None
    return {"python": platform.python_version(), "packages": versions}


@dataclass(frozen=True)
class Context:
    source: Path
    kit: Path
    parent: Path
    output: Path
    workers: int
    command: tuple
    authority: dict
    code: dict
    versions: dict


def load_context(source, kit, parent, output, run_id, workers, command=(), *, source_receipt=None):
    source = source.resolve(strict=True)
    kit = kit.resolve(strict=True)
    parent = parent.resolve(strict=True)
    output = output.resolve()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", run_id) or run_id != output.name:
        raise ValueError("output basename must equal the explicit run ID")
    if not 1 <= workers <= 32:
        raise ValueError("workers must be between 1 and 32")
    if any(output.is_relative_to(root) or root.is_relative_to(output) for root in (kit, parent)):
        raise ValueError("output overlaps a read-only parent or kit")
    if sha(member(kit, "SHA256SUMS")) != KIT_LEDGER:
        raise ValueError("different 02G.1 package ledger")
    kit_hashes = ledger(kit)
    pins = read(kit / "contracts/parent.json")
    if (pins["commit"], pins["tree"], pins["reviewed_commit"], pins["reviewed_tree"]) != (
        BASE, BASE_TREE, REVIEWED, REVIEWED_TREE
    ):
        raise ValueError("parent source pin differs")
    if source_receipt is None:
        if (git(source, "rev-parse", BASE + "^{tree}") != BASE_TREE or
            git(source, "rev-parse", REVIEWED + "^{tree}") != REVIEWED_TREE or
            git(source, "rev-parse", BASE + "^") != REVIEWED or
            git(source, "diff", "--name-only", REVIEWED, BASE) != "AGENTS.md"):
            raise ValueError("parent source pin or workflow-only ancestry differs")
        if subprocess.run(["git", "-C", str(source), "merge-base", "--is-ancestor", BASE, "HEAD"],
                          check=False).returncode:
            raise ValueError("successor does not descend from the pinned source")
    else:
        require_source_receipt(source, source_receipt)
    work = read(kit / "contracts/work.json")
    if [(item["id"], tuple(item["requires"])) for item in work["stages"]] != list(DAG.items()):
        raise ValueError("work contract dependency order differs")
    stage_root = parent / "stages"
    for name, expected in pins["stage_files"].items():
        if sha(member(stage_root, name)) != expected:
            raise ValueError(f"parent evidence pin differs: {name}")
    release = stage_root / "02G.release"
    for name, expected in pins["archives"].items():
        if name.startswith(("source/", "inputs/")) and sha(member(release, name)) != expected:
            raise ValueError(f"parent archive pin differs: {name}")
    authority = {"kit": digest(kit_hashes), "base": BASE, "reviewed": REVIEWED, "parent": pins["stage_files"],
                 "parent_archives": {k: v for k, v in pins["archives"].items() if k.startswith(("source/", "inputs/"))}}
    return Context(source, kit, parent, output, workers, tuple(command), authority,
                   source_fingerprint(source), runtime())


def require_source_receipt(source, receipt):
    if receipt["base"] != BASE or receipt["reviewed"] != REVIEWED or receipt["files"] != source_fingerprint(source):
        raise ValueError("portable source inventory differs")


def identity(stage, context, upstream):
    if tuple(upstream) != DAG[stage]:
        raise ValueError(f"{stage}: dependency roster differs")
    return {
        "stage": stage, "authority": digest(context.authority), "source": digest(context.code),
        "runtime": context.versions, "numerical_policy": {"assertions": __debug__, "model_units": "length"},
        "prerequisites": {key: upstream[key]["science_sha256"] for key in DAG[stage]},
    }
