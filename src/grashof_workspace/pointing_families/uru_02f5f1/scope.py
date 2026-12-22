"""Isolate the five-axis request nested inside each calibrated scope query."""
from dataclasses import replace
from functools import lru_cache
from json import loads

from ..uru_02f.request import Profile, Request, encoded
from ..uru_02f5d.balanced import five_axis
from ..uru_02f5f import scope as frozen

Catalog = frozen.Catalog
Query = frozen.Query
load_registry = frozen.load_registry


@lru_cache(maxsize=32)
def _expected_profile(wire):
    reduced = five_axis(loads(wire))
    profile = Profile.create(reduced["stops"])
    return encoded(profile.record), profile.key, profile.source_degrees, profile.compiled


def check(query):
    if not frozen.check(query):
        return False
    if query.q is None or query.physical_id not in frozen.LOCKED_IDS:
        return True
    profile = query.q.physical_profile
    return ((encoded(profile.record), profile.key, profile.source_degrees, profile.compiled)
            == _expected_profile(query.physical_wire))


def request(physical, tip, *, registry, task=frozen.FULL_POINTING, ray=None):
    original = frozen.request(physical, tip, registry=registry, task=task, ray=ray)
    if original.q is None:
        return original
    if not check(original):
        raise ValueError("calibrated reduced request failed independent profile identity")
    return replace(original, q=Request.reopen(original.q.as_dict()))
