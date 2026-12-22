"""Historical 02F.2 position-only archive reader for 02F.4."""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

from ..uru_02f.request import digest, encoded
from ..uru_02f2.engine import Grid, compact, present
from ..uru_02f3.inner_alignment import BoundaryEngine, reopen_position

POSITION_ARCHIVE = "0c05fcfc5b5332c82955f7012388c657abed02c38ffa30f185ec4d3719bb156a"
VOLUME = "volumes/"
POSITION_STATES = {"YES", "NO", "OPEN", "CONFLICT"}
POSITION_FIELDS = ("status", "strict_status", "method", "pose_status", "evidence_id", "source", "shard_sha256")
_ISSUER = object()


def proof_id(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


@dataclass(frozen=True, slots=True)
class _ArchiveMembership:
    """Process-local record of one bound row of the authenticated source."""
    issuer: object
    grid: str
    index: int
    request: str
    fields: tuple


@dataclass(frozen=True, slots=True)
class HistoricalPosition:
    """A historical position row must reopen through its verified membership."""

    index: int
    request_id: str
    status: str
    strict_status: str
    method: str
    pose_status: str
    evidence_id: str
    source: str
    shard_sha256: str
    _member: _ArchiveMembership | None = field(default=None, repr=False, compare=False)

    def fields(self, index, request_id, grid_id=None):
        member = self._member
        actual = tuple(getattr(self, name) for name in POSITION_FIELDS)
        if (
            type(member) is not _ArchiveMembership or member.issuer is not _ISSUER
            or not proof_id(grid_id) or member.grid != grid_id
            or self.index != member.index or member.index != index
            or self.request_id != member.request or member.request != request_id
            or actual != member.fields
            or not proof_id(self.evidence_id) or not proof_id(self.shard_sha256)
        ):
            raise ValueError("historical position lacks verified archive membership for this center")
        if self.source not in {"frozen-02F2-position", "frozen-02F2A-matched-section"}:
            raise ValueError("invalid historical position source")
        if not {self.status, self.strict_status} <= POSITION_STATES:
            raise ValueError("invalid historical position grade")
        return dict(zip(POSITION_FIELDS, actual, strict=True))

    def reopen_override(self, lattice, index):
        """A compact historical row alone cannot override current strict evidence."""
        raw = lattice.physical(index)
        reopened = reopen_position(raw, BoundaryEngine().point(raw))
        if (reopened["request_id"] != self.request_id
                or reopened["strict_status"] != self.strict_status):
            raise ValueError("historical conflict lacks an independently replayed position proof")
        return reopened


def _from_member(grid, index, request_id, **values):
    # Called only after the pinned archive or adopted section supplied and
    # authenticated this exact record. Nothing in a candidate row can mint it.
    proof = _ArchiveMembership(_ISSUER, grid, index, request_id,
                               tuple(values[key] for key in POSITION_FIELDS))
    return HistoricalPosition(index, request_id, **values, _member=proof)


class HistoricalPositions:
    """Retain archived position grades under their original identities and policy."""

    def __init__(self, path: Path):
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != POSITION_ARCHIVE:
                raise ValueError("unrecognized frozen 02F.2 position archive")
        self.archive = ZipFile(path)
        reg = self.read("registration.json")
        seal = self.read("seal.json")
        self.specs, self.metadata, self.datasets = (
            reg["specs"],
            reg["metadata"],
            seal["datasets"],
        )
        if (
            digest(self.specs) != seal["registry"]
            or set(self.specs) != set(self.metadata)
            or set(self.specs) != set(self.datasets)
        ):
            raise ValueError("changed archived volume registration")
        self.by_grid = {}
        for name, spec in self.specs.items():
            grid = Grid.create(spec)
            metadata = grid.metadata()
            original = self.metadata[name]
            stable = {key: metadata[key] for key in original}
            if (
                grid.axis != "volume"
                or encoded(original) != encoded(stable)
                or self.datasets[name]["rows"] != grid.total
            ):
                raise ValueError("changed archived lattice or physical domain")
            self.by_grid[grid.metadata()["grid_id"]] = (name, grid)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.archive.close()

    def read(self, path):
        return json.loads(self.archive.read(VOLUME + path))

    def iter_positions(self, grid):
        grid_id = grid.metadata()["grid_id"]
        name, archive_grid = self.by_grid[grid_id]
        dataset = self.datasets[name]
        width = archive_grid.n**2
        names = [f"{start:06d}.json" for start in range(0, archive_grid.total, width)]
        if set(names) != set(dataset["shards"]):
            raise ValueError("incomplete archived position shard set")
        profile_id = self.metadata[name]["profile_id"]
        for number, filename in enumerate(names):
            item = self.read(f"{name}/{filename}")
            start = number * width
            rows = item["rows"]
            if (
                item["start"] != start
                or item["grid_id"] != grid_id
                or len(rows) != width
                or digest(rows) != item["sha256"]
                or item["sha256"] != dataset["shards"][filename]
            ):
                raise ValueError("changed archived position shard or evidence order")
            for index, row in enumerate(rows, start):
                if (
                    row["index"] != index
                    or row["profile_id"] != profile_id
                    or row["p"] != archive_grid.point(index)["p"]
                    or row["status"] not in POSITION_STATES
                    or row["strict_status"] not in POSITION_STATES
                ):
                    raise ValueError("misplaced archived position row")
                yield _from_member(
                    grid_id, index=index,
                    request_id=row["request_id"],
                    status=row["status"],
                    strict_status=row["strict_status"],
                    method=row["method"],
                    pose_status=row["pose_status"],
                    evidence_id=row["evidence_hash"],
                    source="frozen-02F2-position",
                    shard_sha256=item["sha256"],
                )


ADOPTED_A2 = {
    "w-q4-90-section": (
        "02-baseline-section.csv",
        "3491d42c2cc444a1de9df68a2fe8be0faa197b73e6d3b68607f98fc5f9983cbd",
    ),
    "w-q4-89-section": (
        "05-edited-section.csv",
        "f5c1fd3037ce281c6535aadcbf0cc562ab4b9f47764669822c7e229357eb8c08",
    ),
}
ADOPTED_A4 = "468d8026b4a95c88fa12ecbd103fd55feb0ee6b3549e436d2c71fea1d3508aab"


@lru_cache(maxsize=1)
def _official_history_grids():
    from .grid import registered_studies

    repo = Path(__file__).resolve().parents[4]
    nominal = json.loads((repo / "configs/uru_02f2/grids.json").read_bytes())
    specifications = registered_studies(nominal)
    return {
        name: Grid.create(specifications[name]).metadata()["grid_id"]
        for name in nominal.keys() | ADOPTED_A2.keys()
    }


def validate_archived_fields(name, grid_id, position):
    """Syntax and scope only: these serialized fields cannot confer authority."""
    if (set(position) != set(POSITION_FIELDS) or not proof_id(grid_id)
            or _official_history_grids().get(name) != grid_id
            or not proof_id(position["evidence_id"]) or not proof_id(position["shard_sha256"])
            or not {position["status"], position["strict_status"]} <= POSITION_STATES):
        raise ValueError("invalid detached historical position fields or dataset")
    section = ADOPTED_A2.get(name)
    expected_source = "frozen-02F2A-matched-section" if section else "frozen-02F2-position"
    if position["source"] != expected_source or section and position["shard_sha256"] != section[1]:
        raise ValueError("historical position source or section digest differs")


def source_bytes(path, expected):
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError("frozen 02F.2A evidence changed")
    return content


def adopted_section(root, name, lattice):
    filename, sha = ADOPTED_A2[name]
    raw = source_bytes(root / "evidence/A2/integrated-browser" / filename, sha)
    entries = list(csv.DictReader(raw.decode().splitlines()))
    if len(entries) != lattice.total:
        raise ValueError("incomplete inherited matched-baseline section")
    grid_id = lattice.metadata()["source_grid_id"]
    for index, entry in enumerate(entries):
        q = lattice.query(index)
        p = [float(entry[key]) for key in "xyz"]
        if (
            int(entry["index"]) != index
            or p != lattice.coordinate(index)
            or entry["physical_id"] != q.identity
            or entry["profile_id"] != q.physical_profile.key
        ):
            raise ValueError("historical section center or identity changed")
        status = entry["position_status"]
        yield _from_member(
            grid_id, index=index,
            request_id=q.identity,
            status="NO" if status == "OUTSIDE_IDEAL" else status,
            strict_status=entry["strict_status"],
            pose_status=entry["pose_status"],
            method=entry["method"],
            evidence_id=entry["evidence_hash"],
            source="frozen-02F2A-matched-section",
            shard_sha256=sha,
        )


def adopted_refinements(root, lattice):
    raw = source_bytes(root / "evidence/A4/A4-exact-volume-indices.json", ADOPTED_A4)
    report = json.loads(raw)
    if lattice.metadata()["source_grid_id"] != report["grid"]["grid_id"]:
        raise ValueError("position refinements are scoped to a different lattice")
    results = {}
    for entry in report["points"]:
        index = entry["archived"]["index"]
        checked = present(
            lattice.physical(index), lattice.query(index), entry["receipt"]
        )
        if encoded(compact(index, checked)) != encoded(entry["successor"]):
            raise ValueError("checked 02F.2A center did not reopen")
        results[index] = checked
    return results
