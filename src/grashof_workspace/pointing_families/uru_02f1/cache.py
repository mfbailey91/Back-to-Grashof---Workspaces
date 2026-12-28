"""Reusable exact calibration data. The target-dependent event order stays per pin."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from ..uru_02f.request import Request, digest, encoded
from .request import calibrated_components


@dataclass(frozen=True, slots=True)
class Prepared:
    key: str
    profile_id: str
    lengths: tuple[Fraction, ...]
    degrees: bool
    lifted: tuple[Any, ...]

    @property
    def bounds(self):
        return tuple(None if row is None else tuple((lo, hi) for lo, hi, *_ in row)
                     for row in self.lifted)

    @classmethod
    def build(cls, q: Request) -> Prepared:
        return cls(cache_key(q), q.physical_profile.key, q.query.exact_lengths,
                   q.physical_profile.record["units"] == "degrees", tuple(calibrated_components(q)))

    def as_dict(self) -> dict[str, Any]:
        return {"schema": "uru.02f1.prepared.v1", "key": self.key, "profile_id": self.profile_id,
                "lengths": list(map(str, self.lengths)), "degrees": self.degrees,
                "lifted": [None if row is None else [[str(a), str(b), *other] for a, b, *other in row]
                           for row in self.lifted]}

    @classmethod
    def reopen(cls, q: Request, record: dict[str, Any]) -> Prepared:
        expected = cls.build(q)
        if encoded(expected.as_dict()) != encoded(record):
            raise ValueError("prepared artifact has changed")
        return expected


def cache_key(q: Request) -> str:
    return digest((q.coordinates["lengths"], q.physical_profile.key, "model_length"))


class MechanismCache:
    def __init__(self):
        self.entries: dict[str, Prepared] = {}
        self.built = self.used = self.skipped_rebuilds = self.loaded_bytes = 0

    def load(self, q: Request, record: dict[str, Any]) -> None:
        item = Prepared.reopen(q, record)
        self.entries[item.key] = item
        self.loaded_bytes += len(encoded(record))

    def for_request(self, q: Request) -> Prepared:
        key = cache_key(q)
        prepared = self.entries.get(key)
        if prepared is None:
            prepared = self.entries[key] = Prepared.build(q)
            self.built += 1
        else:
            self.skipped_rebuilds += 1
        self.used += 1
        return prepared
