"""Physical, authored and calculation identities for the 02F.1 API."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from fractions import Fraction
from functools import lru_cache
from typing import Any

from ..uru_02f.request import FIVE_STOP_DEGREES, Profile, Request, digest, encoded


@dataclass(frozen=True, slots=True)
class Policy:
    assisted: bool = True
    force_atlas: bool = False
    challenge: bool = False
    box_budget: int = 8192
    atlas_strata: int = 18000
    yaw_budget: int = 48
    angular_boxes: int = 4096
    angular_depth: int = 32

    def __post_init__(self) -> None:
        if (not all(type(v) is bool for v in (self.assisted, self.force_atlas, self.challenge))
                or any(type(v) is not int for v in (self.box_budget, self.atlas_strata, self.yaw_budget, self.angular_boxes, self.angular_depth))
                or not 1 <= self.box_budget <= 32768
                or not 1 <= self.atlas_strata <= 54000
                or not 1 <= self.yaw_budget <= 256
                or not 1 <= self.angular_boxes <= 32768 or not 1 <= self.angular_depth <= 64):
            raise ValueError("invalid deterministic work limits")

    def record(self, request: Request) -> dict[str, Any]:
        body = {"schema": "uru.02f1.calculation.v1", "request_id": request.identity,
                "solver": "02F1.3", "arithmetic": "source-rational and named degree intervals",
                "pose_threshold_normalized": 1e-10, "policy": asdict(self)}
        return {**body, "id": digest(body)}


@lru_cache(maxsize=512)
def _profile(stops: bytes, options: bytes) -> Profile:
    return Profile.create(json.loads(stops), **json.loads(options))


def physical_input(row: dict[str, Any]) -> Request:
    if set(row) - {"id", "abc", "p", "stops", "angles", "heading"}:
        raise ValueError("unexpected input fields in a physical position request")
    if not {"abc", "p"} <= row.keys():
        raise ValueError("missing physical lengths or target")
    options = row.get("angles", {})
    if not isinstance(options, dict) or set(options) - {"units", "signs", "offsets"}:
        raise ValueError("undeclared calibration or exact endpoint override")
    profile = _profile(encoded(row.get("stops", FIVE_STOP_DEGREES)), encoded(options))
    heading = row.get("heading")
    return Request.from_profile(tuple(row["abc"]), tuple(row["p"]), profile,
                                heading=tuple(heading) if heading is not None else None)


def wrap(request: Request, authored: dict[str, Any] | None = None) -> dict[str, Any]:
    written = {k: v for k, v in (authored or {}).items() if k not in {"id", "heading"}}
    if written and physical_input(written).identity != request.identity:
        raise ValueError("authored input describes a different physical position")
    body = {"schema": "uru.02f1.physical.v1", "physical_id": request.identity,
            "original_profile_id": request.physical_profile.key, "position": request.payload(),
            "authored": written or None}
    return {**body, "author_id": digest(body)}


def unwrap(record: dict[str, Any]) -> Request:
    position = record["position"]
    q = Request.reopen({**position, "id": record["physical_id"], "requested_heading": None})
    if encoded(wrap(q, record["authored"])) != encoded(record):
        raise ValueError("authored or physical identity changed")
    return q


def physical_key(q: Request) -> str:
    """Ignore scalar aliases that represent the same exact physical values."""
    profile = q.physical_profile.record
    domains = [None if domain is None else [[v["value"] for v in pair] for pair in domain]
               for domain in profile["domains"]]
    return digest({"abc": list(map(str, q.query.exact_lengths)), "p": list(map(str, q.query.exact_target)),
                   "domains": domains, "offsets": [v["value"] for v in profile["offsets"]],
                   "signs": profile["signs"], "units": profile["units"]})


def calibrated_components(q: Request):
    """Preserve exact radians and original lifted component and endpoint sides."""
    profile = q.physical_profile.record
    for joint, (domain, sign, offset) in enumerate(zip(profile["domains"], profile["signs"],
                                                      profile["offsets"], strict=True), 1):
        if domain is None:
            yield None
            continue
        zero = Fraction(offset["value"])
        rows = []
        for index, pair in enumerate(domain):
            physical = tuple(Fraction(value["value"]) for value in pair)
            lower, upper = ((0, 1) if sign == 1 else (1, 0))
            rows.append((sign * (physical[lower] - zero), sign * (physical[upper] - zero),
                         joint, index, lower, upper))
        yield tuple(sorted(rows))
