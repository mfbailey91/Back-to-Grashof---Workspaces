"""One receipt-backed static position and lattice adapter to 02F.1."""
from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass
from fractions import Fraction
from threading import Lock
from typing import Any

from ..uru_02f._predicate_math import PI_HI, PI_LO
from ..uru_02f.request import FIVE_STOP_DEGREES, digest, encoded
from ..uru_02f1.cache import MechanismCache
from ..uru_02f1.request import Policy, calibrated_components, physical_input
from ..uru_02f1.solver import decide
from ..uru_02f1.verify import reopen
from .extension import (
    alignment_pointing,
    alignment_proof,
    alignment_witnesses,
    exact_outer,
    extension_exclusion,
    verify_alignment,
    verify_extension,
)
from .fallback import reopen_fallback, search
from .identities import SOLVER, grid_identity, point_identity
from .pointing import pointing_summary, verify_pointing

LATTICE_VERSION = "02F2.3"
VERSION = SOLVER
EXTENSION = "uru.02f2.guarded-position.v1"
SUCCESSOR = "uru.02f2a.checked-position.v1"
POLICY = Policy(assisted=False)
POSITION_FIELDS = ("status", "strict_status", "pose_status", "coverage", "method", "source_stage", "reason")
COMPACT_FIELDS = (*POSITION_FIELDS, "request_id", "profile_id", "calculation_id", "evidence_hash", "p", "ideal")


def physical_numbers(data):
    """Use parent binary64 source coordinates where a Number-based client requests it."""
    return [float(v) if type(v) in {float, int} else v for v in data]


def position_input(row, *, binary64=False):
    if not isinstance(row, dict) or set(row) - {"id", "abc", "p", "angles", "stops", "heading"}:
        raise ValueError("provide physical lengths, target, and an optional physical profile")
    if len(row.get("abc", [])) != 3 or len(row.get("p", [])) != 3:
        raise ValueError("lengths and target require three coordinates")
    copy = {key: row[key] for key in ("abc", "p", "stops", "angles") if key in row}
    copy.setdefault("stops", FIVE_STOP_DEGREES)
    copy.setdefault("angles", {})
    if binary64:
        for name in ("abc", "p"):
            copy[name] = physical_numbers(copy[name])
    return copy


def within_ideal(q):
    links = q.query.exact_lengths
    lower = max(Fraction(), 2 * max(links) - sum(links))
    r2 = sum(x*x for x in q.query.exact_target)
    return lower*lower <= r2 <= sum(links)**2


def pointing_fields(q, row, outcome, stored):
    if stored is None or outcome["strict_status"] in {"NO", "CONFLICT"}:
        return pointing_summary(q, row, outcome)
    heading, full = stored
    if not (isinstance(heading, dict) and isinstance(full, dict)
            and verify_pointing(q, row.get("heading"), heading, full)):
        raise ValueError("pointing proof or configuration did not reopen")
    return stored


def elbow_turn_excluded(q):
    """Independent test for whether an exact outer contact needs the guard."""
    lengths = q.query.exact_lengths
    elbow = tuple(calibrated_components(q))[2]
    if (not elbow or min(lengths[:2]) <= 0
            or sum(t*t for t in q.query.exact_target) != sum(lengths)**2):
        return False
    period = (Fraction(360),)*2 if q.physical_profile.record["units"] == "degrees" else (2*PI_LO, 2*PI_HI)
    for lo, hi, *_ in elbow:
        possible_low = min(lo/v for v in period)
        possible_high = max(hi/v for v in period)
        if math.ceil(possible_low) <= math.floor(possible_high):
            return False
    return True


def guarded_receipt(old, proof):
    if proof is None:
        return old
    body = {"schema": EXTENSION, "engine": VERSION, "parent_receipt": old,
            "request_id": old["request"]["physical_id"], "full_extension_proof": proof,
            "calculation_id": digest((old["calculation"]["id"], VERSION, "full-extension-elbow"))}
    return {**body, "sha256": digest(body)}


def checked_receipt(old, kind, proof):
    body = {"schema": SUCCESSOR, "engine": VERSION, "kind": kind,
            "parent_receipt": old, "proof": proof, "request_id": old["request"]["physical_id"]}
    return {**body, "sha256": digest(body)}


def aligned_position(prior, proof, witnesses):
    grade = proof["status"]
    if prior["strict_status"] == "CONFLICT" or {prior["strict_status"], grade} == {"YES", "NO"}:
        grade = "CONFLICT"
    witness = witnesses[0] if grade == "YES" and witnesses else None
    reasons = {
        "YES": "Every positive link aligns on the exact outer sphere. A compatible source branch is admitted.",
        "NO": "Every exact outer alignment branch violates at least one physical stop.",
        "OPEN": "Exact outer equality applies, but the aligned branches are not fully resolved.",
        "CONFLICT": "Independent strict position evidence contradicts exact outer alignment.",
    }
    return {"status": grade, "strict_status": grade, "pose_status": "VERIFIED_NUMERIC" if witness else "NONE",
            "coverage": "OPEN", "method": "exact-outer-alignment", "source_stage": "02F2A-guard",
            "reason": reasons[grade], "witness": witness}


def present(row, q, receipt, *, stored_pointing=None):
    schema = receipt.get("schema")
    guarded = schema == EXTENSION
    old = receipt["parent_receipt"] if schema in {EXTENSION, SUCCESSOR} else receipt
    outcome = reopen(old)
    if (old["request"]["physical_id"] != q.identity or old["calculation"] != POLICY.record(q)):
        raise ValueError("receipt answers a different physical problem or policy")
    if encoded(old["request"]["authored"]) != encoded(position_input(row)):
        raise ValueError("receipt has a different authored position or profile")
    calculation = old["calculation"]["id"]
    exact_alignment = None
    witnesses = ()
    if guarded:
        proof = receipt["full_extension_proof"]
        if encoded(guarded_receipt(old, proof)) != encoded(receipt) or not verify_extension(q, proof):
            raise ValueError("full-extension proof did not reopen")
        grade = "CONFLICT" if outcome["strict_status"] in {"YES", "CONFLICT"} else "NO"
        outcome = {"status": grade, "strict_status": grade, "pose_status": "REJECTED" if outcome["witness"] else "NONE",
                   "coverage": "OPEN", "method": "full-extension-elbow", "source_stage": "02F2-guard",
                   "reason": "Exact outer reach requires aligned proximal links. Every elbow component excludes a full turn.",
                   "witness": None}
        calculation = receipt["calculation_id"]
    elif schema == SUCCESSOR:
        kind, proof = receipt["kind"], receipt["proof"]
        if encoded(checked_receipt(old, kind, proof)) != encoded(receipt):
            raise ValueError("checked position receipt changed")
        if kind == "outer-alignment":
            if not verify_alignment(q, proof):
                raise ValueError("exact alignment proof did not reopen")
            exact_alignment = proof
            witnesses = alignment_witnesses(q, proof)
            outcome = aligned_position(outcome, proof, witnesses)
        elif kind == "position-refinement":
            outcome = reopen_fallback(q, old, proof, policy=POLICY)
        else:
            raise ValueError("unknown checked position proof")
        calculation = receipt["sha256"]
    if not guarded and (elbow_turn_excluded(q) or (exact_outer(q) and exact_alignment is None)):
        raise ValueError("missing exact full-extension or outer alignment proof")

    requested = row.get("heading")
    body = {key: outcome[key] for key in POSITION_FIELDS}
    if exact_alignment is not None and outcome["strict_status"] not in {"NO", "CONFLICT"}:
        heading, coverage = alignment_pointing(q, requested, exact_alignment, witnesses)
    else:
        heading, coverage = pointing_fields(q, row, outcome, stored_pointing)
    ids = point_identity(q, position_input(row), calculation, requested)
    body.update({"p": row["p"], "request_id": q.identity, "profile_id": q.physical_profile.key,
                 "calculation_id": ids["position_calculation_id"], "receipt": receipt,
                 "witness": outcome["witness"], "ideal": within_ideal(q),
                 "engine": VERSION})
    physical_seal = digest(body)
    return {**body, "evidence_hash": physical_seal, "receipt_json": encoded(receipt).decode("utf-8"),
            "heading": heading, "full_pointing": coverage, "identities": ids,
            "direction_evidence_hash": digest((physical_seal, heading, coverage))}


def reopen_position(row, record):
    source = position_input(row)
    q = physical_input(source)
    rebuilt = present({**source, "heading": row.get("heading")}, q, record["receipt"],
                      stored_pointing=(record.get("heading"), record.get("full_pointing")))
    if encoded(rebuilt) != encoded(record):
        raise ValueError("position record or displayed proof fields changed")
    return rebuilt


class Engine:
    """Bounded verified point memo and 02F.1 shared profile computations."""
    def __init__(self, cache=True):
        self.cache = cache
        self.memo = OrderedDict()
        self.mechanisms = MechanismCache() if cache else None
        self.atlas_cache = {} if cache else None
        self.lock = Lock()
        self.hits = self.misses = 0

    def _physical_receipt(self, row, binary64):
        source = position_input(row, binary64=binary64)
        q = physical_input(source)
        key = digest((VERSION, POLICY.record(q), source))
        with self.lock:
            receipt = self.memo.get(key)
            if receipt is not None:
                self.memo.move_to_end(key)
                self.hits += 1
            else:
                self.misses += 1
                outer = alignment_proof(q)
                prior = decide(q, policy=POLICY, authored=source, cache=self.mechanisms, atlas_cache=self.atlas_cache)
                elbow = extension_exclusion(q)
                if elbow is not None:
                    receipt = guarded_receipt(prior, elbow)
                elif outer is not None:
                    receipt = checked_receipt(prior, "outer-alignment", outer)
                else:
                    def solve_child(authored):
                        return decide(physical_input(authored), policy=POLICY, authored=authored,
                                      cache=self.mechanisms, atlas_cache=self.atlas_cache)

                    proof = search(q, prior, solve_child, policy=POLICY)
                    receipt = checked_receipt(prior, "position-refinement", proof) if proof is not None else prior
                if self.cache:
                    self.memo[key] = receipt
                    if len(self.memo) > 2048:
                        self.memo.popitem(last=False)
                    if len(self.mechanisms.entries) > 64:
                        self.mechanisms.entries.clear()
                    if len(self.atlas_cache) > 64:
                        self.atlas_cache.clear()
        return source, q, receipt

    def point(self, row, *, binary64=False):
        source, q, receipt = self._physical_receipt(row, binary64)
        return present({**source, "heading": row.get("heading")}, q, receipt)

    def point_pair(self, row, *, binary64=False):
        """Return the requested answer with a separately reopenable unselected view."""
        source, q, receipt = self._physical_receipt(row, binary64)
        requested = row.get("heading")
        selected = present({**source, "heading": requested}, q, receipt)
        bare = present(source, q, receipt) if requested is not None else None
        return selected, bare

    def counters(self):
        m = self.mechanisms
        return {"hits": self.hits, "misses": self.misses, "prepared": m.built if m else 0,
                "reused_prepared": m.skipped_rebuilds if m else 0}


@dataclass(frozen=True, slots=True)
class Grid:
    source: dict[str, Any]
    axis: str
    offset: Any
    n: int
    values: tuple[float, ...]
    span: Any = None

    @classmethod
    def create(cls, packet):
        axis = packet.get("axis", "x")
        n = packet.get("n", 27)
        if axis not in {"x", "y", "z", "volume"} or type(n) is not int or not 3 <= n <= 41:
            raise ValueError("select an XYZ section or volume and 3–41 centers per axis")
        binary64 = packet.get("numeric") == "binary64"
        offset = None if axis == "volume" else packet.get("offset", 0.)
        if axis != "volume":
            if binary64 and type(offset) in {int, float}:
                offset = float(offset)
            if isinstance(offset, bool) or not math.isfinite(float(Fraction(offset))):
                raise ValueError("section offset must be a finite scalar")
        source = position_input({**{k: packet[k] for k in ("abc", "stops", "angles") if k in packet},
                                 "p": [0., 0., 0.]}, binary64=binary64)
        q = physical_input(source)
        span = packet.get("span")
        total = sum(q.query.lengths) if span is None else float(Fraction(span))
        if isinstance(span, bool) or not math.isfinite(total) or total <= 0:
            raise ValueError("sampling span must be a finite positive scalar")
        values = tuple(total*(2*i+1-n)/n for i in range(n))
        if not all(map(math.isfinite, values)):
            raise ValueError("sampling coordinates exceed binary64 representation")
        return cls(source, axis, offset, n, values, span)

    @property
    def total(self):
        return self.n**(3 if self.axis == "volume" else 2)

    def point(self, index):
        if type(index) is not int or not 0 <= index < self.total:
            raise ValueError("index outside the grid")
        digits = [(index//self.n**k) % self.n for k in range(3 if self.axis == "volume" else 2)]
        mapped = [self.values[i] for i in digits]
        if self.axis != "volume":
            mapped.insert("xyz".index(self.axis), self.offset)
        return {**self.source, "p": mapped}

    def metadata(self):
        q = physical_input(self.source)
        source = {k: v for k, v in self.source.items() if k != "p"}
        layout = {"axis": self.axis, "offset": self.offset, "n": self.n, "values": self.values,
                  "order": "xyz-increasing-first-axis-fast", "total": self.total}
        if self.span is not None:
            layout["span"] = self.span
        grid_id = digest((LATTICE_VERSION, source, layout))
        return {**source, **layout, "profile_id": q.physical_profile.key,
                "grid_id": grid_id, "ideal_id": digest((q.coordinates["lengths"], layout)),
                **grid_identity(grid_id)}


def compact(index, record):
    return {"index": index, **{key: record[key] for key in COMPACT_FIELDS}}


def grid_rows(engine, grid, start, count, canceled=lambda: False):
    if (type(start) is not int or type(count) is not int or not 0 <= start < grid.total
            or not 1 <= count <= 4096 or start + count > grid.total):
        raise ValueError("invalid grid chunk")
    rows = []
    for index in range(start, start + count):
        if canceled():
            break
        rows.append(compact(index, engine.point(grid.point(index))))
    return rows
