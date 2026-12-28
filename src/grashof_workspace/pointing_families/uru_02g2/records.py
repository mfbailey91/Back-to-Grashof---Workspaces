"""Canonical stage records that bind independently reconstructed science."""
from collections import Counter
from dataclasses import dataclass
import os
from pathlib import Path
from tempfile import mkdtemp
from time import perf_counter

from ..uru_02g1.records import (
    digest, encoded, inventory, member, read, sealed, sha, unseal, write,
    exclusive_run,
)

STATES = {"ACCEPT", "PARTIAL", "REFUTED", "BLOCKED", "REJECT"}


def claim(task, status, reason, *, physical=None, request=None, proof=(), detail=None):
    if status not in STATES:
        raise ValueError(f"invalid stage disposition {status}")
    if not task or not reason:
        raise ValueError("claim is missing its task or reason")
    return {"task": task, "status": status, "reason": reason, "physical": physical,
            "request": request, "proof": sorted(set(proof)), "detail": detail}


def result(stage, claims, counters=None, *, local=None):
    claims = sorted(claims, key=encoded)
    if not claims or len({(row["task"], row["physical"], row["request"]) for row in claims}) != len(claims):
        raise ValueError(f"{stage}: invalid claim roster")
    counts = Counter(row["status"] for row in claims)
    status = next(iter(counts)) if len(counts) == 1 else "PARTIAL"
    return {"schema": "uru.02g2.science.v1", "stage": stage, "status": status, "counts": dict(counts),
            "claims": claims, "work": counters or {}, "local": local or {}}


@dataclass(frozen=True)
class Hooks:
    produce: object
    read: object


def checked(directory, stage, hooks, context, recipe, upstream):
    science = hooks.read(directory, context, upstream)
    files = inventory(directory, exclude=("stage.json",))
    proofs = {name for row in science["claims"] for name in row["proof"]}
    if (science["stage"] != stage or science["status"] not in STATES or not proofs <= files.keys()):
        raise ValueError(f"{stage}: incomplete reader record")
    excluded = {
        "timing.json", "timings.jsonl.gz", "timing-summary.json", "tests.xml",
        "URU_02G2_Offline_Atlas.zip", "browser.log", "tests.log",
    }
    science["proof_sha256"] = {name: files[name] for name in sorted(proofs)
                                if name not in excluded and not name.endswith((".png", ".zip"))}
    science["input_identity"] = digest(recipe)
    science["upstream"] = {key: packet["science_sha256"] for key, packet in upstream.items()}
    return science, files


def verify(directory, stage, hooks, context, recipe, upstream):
    saved = unseal(read(directory / "stage.json"))
    if (saved["schema"] != "uru.02g2.stage.v1" or saved["stage"] != stage or saved["identity"] != recipe):
        raise ValueError(f"{stage}: dependency or source fingerprint changed")
    actual = inventory(directory, exclude=("stage.json",))
    if actual != saved["files"]:
        raise ValueError(f"{stage}: stage file identity changed")
    science, files = checked(directory, stage, hooks, context, recipe, upstream)
    if (encoded(science) != encoded(saved["science"]) or digest(science) != saved["science_sha256"] or files != actual):
        raise ValueError(f"{stage}: independent semantic result differs")
    return saved


def execute(stage, hooks, context, recipe, upstream, *, resume=False, checkpoint=None):
    output = context.output
    target = output / "stages" / stage
    if target.exists():
        if not resume:
            raise ValueError(f"{stage}: stage already exists, enable resume")
        return verify(target, stage, hooks, context, recipe, upstream)
    attempt = Path(mkdtemp(prefix=f"{stage}-", dir=output / "attempts"))
    started = perf_counter()
    try:
        hooks.produce(attempt, context, upstream)
        science, files = checked(attempt, stage, hooks, context, recipe, upstream)
        receipt = {"schema": "uru.02g2.stage.v1", "stage": stage, "identity": recipe, "files": files,
                   "science": science, "science_sha256": digest(science),
                   "provenance": {"run_id": output.name, "workers": context.workers,
                                  "command": list(context.command), "elapsed_s": perf_counter()-started}}
        write(attempt / "stage.json", sealed(receipt))
        if checkpoint:
            checkpoint(stage, "before-install")
        os.rename(attempt, target)
        if checkpoint:
            checkpoint(stage, "after-install")
    except Exception as error:
        history = attempt if attempt.is_dir() else output / "attempts" / (attempt.name + "-published")
        history.mkdir(exist_ok=True)
        write(history / "failure.json", {"stage": stage, "type": type(error).__name__, "reason": str(error),
                                         "published": target.is_dir()})
        raise
    return receipt
