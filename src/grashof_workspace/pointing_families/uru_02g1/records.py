"""Canonical records and an atomic, independently replayed stage store."""
from collections import Counter
import contextlib
from dataclasses import dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import mkdtemp
from time import perf_counter

STATES = frozenset({"ACCEPT", "PARTIAL", "REJECT", "BLOCKED"})
HEX = re.compile(r"[0-9a-f]{64}")


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON member {key}")
        result[key] = value
    return result


def read(path):
    def reject_value(value):
        raise ValueError(f"nonfinite JSON value {value}")

    return json.loads(path.read_bytes(), object_pairs_hook=unique_object, parse_constant=reject_value)


def write(path, value):
    path.write_bytes(encoded(value))


def member(root, relative):
    relative = Path(relative)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"unsafe evidence path {relative}")
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()) or not path.is_file() or path.is_symlink():
        raise ValueError(f"missing or unsafe evidence file {relative}")
    return path


def inventory(root, *, exclude=()):
    result = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError(f"symlink in evidence: {relative}")
        if path.is_file() and relative not in exclude:
            result[relative] = sha(path)
    return result


def sealed(body):
    return {**body, "sha256": digest(body)}


def unseal(record):
    payload = {key: value for key, value in record.items() if key != "sha256"}
    if record.get("sha256") != digest(payload):
        raise ValueError("stage seal mismatch")
    return payload


def claim(task, status, reason, *, physical=None, request=None, proof=(), detail=None):
    if status not in STATES:
        raise ValueError(f"invalid scope disposition {status!r}")
    return {
        "task": task, "physical": physical, "request": request,
        "status": status, "reason": reason,
        "proof": sorted(set(proof)), "detail": detail,
    }


def result(stage, claims, counters=None, *, local=None):
    claims = sorted(claims, key=encoded)
    identities = {(c["task"], c["physical"], c["request"]) for c in claims}
    if len(identities) != len(claims) or not claims:
        raise ValueError(f"{stage}: duplicate or empty claim roster")
    counts = Counter(c["status"] for c in claims)
    status = next(iter(counts)) if len(counts) == 1 else "PARTIAL"
    return {"schema": "uru.02g1.science.v1", "stage": stage, "status": status,
            "counts": dict(counts), "claims": claims, "work": counters or {}, "local": local or {}}


@dataclass(frozen=True)
class Hooks:
    produce: object
    read: object


@contextlib.contextmanager
def exclusive_run(output):
    with (output / ".run.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def check_science(directory, stage, hooks, context, identity, upstream):
    scientific = hooks.read(directory, context, upstream)
    if scientific["stage"] != stage or scientific["status"] not in STATES:
        raise ValueError(f"{stage}: independent reader returned an invalid disposition")
    files = inventory(directory, exclude=("stage.json",))
    proof_hashes = {}
    measured = {"timings.jsonl.gz", "timing-summary.json", "prepared-table.json", "tests.xml"}
    for claim_entry in scientific["claims"]:
        for reference in claim_entry["proof"]:
            if reference not in files:
                raise ValueError(f"{stage}: referenced proof absent: {reference}")
            # Rendered figures, archive metadata and clocks are byte-checked in
            # their own ledgers. Equivalence uses their independently reopened contents.
            if reference not in measured and not reference.endswith((".png", ".zip")):
                proof_hashes[reference] = files[reference]
    scientific["proof_sha256"] = proof_hashes
    scientific["upstream"] = {key: value["science_sha256"] for key, value in upstream.items()}
    scientific["input_identity"] = digest(identity)
    return scientific, files


def verify(directory, stage, hooks, context, identity, upstream):
    saved = unseal(read(directory / "stage.json"))
    if saved["schema"] != "uru.02g1.stage.v1" or saved["stage"] != stage:
        raise ValueError(f"{stage}: wrong stage record")
    if saved["identity"] != identity:
        raise ValueError(f"{stage}: dependency fingerprint mismatch")
    existing_files = inventory(directory, exclude=("stage.json",))
    if existing_files != saved["files"]:
        raise ValueError(f"{stage}: missing or changed evidence file")
    scientific, files = check_science(directory, stage, hooks, context, identity, upstream)
    if scientific != saved["science"] or digest(scientific) != saved["science_sha256"]:
        raise ValueError(f"{stage}: scientific result differs from independent evidence")
    if files != existing_files:
        raise ValueError(f"{stage}: evidence changed during verification")
    return saved


def execute(stage, hooks, context, identity, upstream, *, resume, checkpoint=None):
    stages = context.output / "stages"
    attempts = context.output / "attempts"
    target = stages / stage
    if target.exists():
        if not resume:
            raise ValueError(f"{stage}: already published, use --resume")
        return verify(target, stage, hooks, context, identity, upstream)
    attempt = Path(mkdtemp(prefix=f"{stage}-", dir=attempts))
    began = perf_counter()
    try:
        assertion = hooks.produce(attempt, context, upstream)
        scientific, files = check_science(attempt, stage, hooks, context, identity, upstream)
        if assertion is not None and encoded(assertion) != encoded(
            {key: scientific[key] for key in assertion}
        ):
            raise ValueError(f"{stage}: producer and independent reader disagree")
        record = sealed({
            "schema": "uru.02g1.stage.v1", "stage": stage, "identity": identity,
            "science": scientific, "science_sha256": digest(scientific), "files": files,
            "provenance": {"run_id": context.output.name, "workers": context.workers,
                           "command": context.command, "elapsed_s": perf_counter() - began},
        })
        write(attempt / "stage.json", record)
        if checkpoint:
            checkpoint(stage, "before-install")
        os.rename(attempt, target)
        if checkpoint:
            checkpoint(stage, "after-install")
    except Exception as error:
        if attempt.is_dir():
            write(attempt / "failure.json", {"stage": stage, "type": type(error).__name__,
                                              "message": str(error)})
        raise
    return unseal(record)
