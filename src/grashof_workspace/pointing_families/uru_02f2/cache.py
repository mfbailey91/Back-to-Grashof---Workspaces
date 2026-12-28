"""Restore persisted 02F2 records only after physical and coefficient readback."""
from __future__ import annotations

from ..uru_02f.request import digest, encoded
from ..uru_02f1.cache import cache_key
from ..uru_02f1.endpoints import reopen_prepared
from ..uru_02f1.request import physical_input
from .engine import EXTENSION, POLICY, VERSION, Engine, present

SCHEMA = "uru.02f2.cache.v1"


def parent(receipt):
    return receipt["parent_receipt"] if receipt["schema"] == EXTENSION else receipt


def key(source, q):
    return digest((VERSION, POLICY.record(q), source))


def snapshot(engine):
    with engine.lock:
        if not engine.cache:
            raise ValueError("an uncached Engine has no persisted calculations")
        artifacts = {}
        for receipt in engine.memo.values():
            source = parent(receipt)["request"]["authored"]
            q = physical_input(source)
            identity = cache_key(q)
            entry = engine.mechanisms.entries.get(identity)
            atlas = engine.atlas_cache.get(identity)
            if entry is None:
                continue
            artifacts.setdefault(identity, {"example": source, "profile": entry.as_dict(),
                                            "directions": None if atlas is None else atlas.as_dict()})
        body = {"schema": SCHEMA, "engine": VERSION, "prepared": artifacts,
                "positions": list(engine.memo.values())}
        return {**body, "sha256": digest(body)}


def restore(record):
    core = {k: v for k, v in record.items() if k != "sha256"}
    if (record["schema"] != SCHEMA or record["engine"] != VERSION or digest(core) != record["sha256"]
            or len(record["positions"]) > 2048 or len(record["prepared"]) > 64):
        raise ValueError("substituted cache inventory or version")
    engine = Engine()
    for identity, artifact in record["prepared"].items():
        q = physical_input(artifact["example"])
        if cache_key(q) != identity:
            raise ValueError("cache profile identity changed")
        engine.mechanisms.load(q, artifact["profile"])
        if artifact["directions"] is not None:
            engine.atlas_cache[identity] = reopen_prepared(q, artifact["directions"])
    for receipt in record["positions"]:
        source = parent(receipt)["request"]["authored"]
        q = physical_input(source)
        present(source, q, receipt)
        identity = key(source, q)
        if identity in engine.memo:
            raise ValueError("duplicate cached physical calculation")
        engine.memo[identity] = receipt
    return engine


def measurement(engine):
    return {**engine.counters(),
            "loaded_profile_bytes": engine.mechanisms.loaded_bytes if engine.mechanisms else 0,
            "used_atlas_profiles": len(engine.atlas_cache) if engine.atlas_cache is not None else 0,
            "atlas_vectors": sum(len(item.rows) for item in (engine.atlas_cache or {}).values())}
