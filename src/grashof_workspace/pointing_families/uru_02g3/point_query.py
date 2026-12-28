"""Proof-gated dispatch for full pointing. Rebuild charts from mechanics on first use."""
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f._predicate_math import trig
from ..uru_02f5f.scope import vector
from ..uru_02f5g.scope import ARMS, admits
from ..uru_02g2 import point_binding, point_stage, records, topology_math, topology_reader


@dataclass(frozen=True)
class Shell:
    inner: I
    outer: I
    method: str
    proof_id: str


@lru_cache(maxsize=9)
def _wrist(model):
    """Cache only immutable bounds after a separate construction and proof read."""
    packet = topology_math.full_shoulder(model)
    facts = topology_reader.read_wrist(model, packet)
    if facts["components"] != 2 or facts["method"] != packet["method"]:
        raise ValueError("unverified full-shoulder profile")
    def band(name):
        return I(*map(Q, packet["bounds"][name]))
    return Shell(band("r_inner"), band("r_outer"), facts["method"], records.digest(packet))


def chart(physical, tip):
    """Return a full-pointing grade for admitted models, with OPEN on unsupported charts."""
    model = admits(physical)
    p = vector(tip)
    if len(p) != 3:
        raise ValueError("tip requires three exact coordinates")
    shoulder, swivel, bend = model.half_ranges
    if model.lengths == ARMS["02"] and model.half_ranges == (170, 150, 165):
        from .arm02_family import classify_clear
        return classify_clear(model.physical, p), "arm02-clear-cap", model.identity
    if shoulder != 180 or (swivel, bend) not in topology_math.WRIST_PAIRS:
        return "OPEN", "no-admitted-chart", None
    rule = _wrist(model)
    cos, sin = trig(Q(13), True)
    x, y, z = p
    wedge = sin.scale(abs(x)) - cos.scale(abs(y)) - I.point(model.lengths[-1])
    radius2 = I.point(x*x + y*y + z*z)
    checks = (wedge, radius2-rule.inner.square(), rule.outer.square()-radius2)
    grade = ("NO" if any(v.hi < 0 for v in checks) else
             "YES" if all(v.lo >= 0 for v in checks) else "OPEN")
    return grade, rule.method, rule.proof_id


def solve(physical, tip):
    """Use a closed region first. Preserve the original analytical and fallback routes."""
    task = point_binding.task_record(physical, tip)
    grade, method, certificate = chart(task["physical"], task["tip"])
    prior = None
    if grade == "OPEN":
        prior = point_stage._narrow((task["physical"], task["tip"]))
    return records.sealed({"schema": "uru.02g3.point.v1", "task": task, "method": method,
                           "chart_grade": grade, "certificate": certificate, "prior": prior,
                           "grade": grade if prior is None else prior["grade"]})


def read(physical, tip, packet):
    body = records.unseal(packet)
    task = point_binding.task_record(physical, tip)
    value, method, cert = chart(task["physical"], task["tip"])
    if (set(body) != {"schema", "task", "method", "chart_grade", "certificate", "prior", "grade"}
            or body["schema"] != "uru.02g3.point.v1" or body["task"] != task
            or (body["chart_grade"], body["method"], body["certificate"]) != (value, method, cert)):
        raise ValueError("detached query or chart")
    if value == "OPEN":
        # Reproduce the registered channel before accepting any supplemental search.
        expected = point_stage._narrow((task["physical"], task["tip"]))
        if expected != body["prior"]:
            raise ValueError("wrong fallback")
        value = expected["grade"]
    elif body["prior"] is not None:
        raise ValueError("unexpected fallback on analytical decision")
    if value != body["grade"]:
        raise ValueError("point grade changed")
    return value
