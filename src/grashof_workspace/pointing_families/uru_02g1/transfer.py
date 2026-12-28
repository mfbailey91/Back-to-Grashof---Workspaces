"""Checked fixed-tip transfer from a symmetric auxiliary shoulder disk."""
from copy import deepcopy
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval, root, trig
from ..uru_02f.request import FULL_POINTING
from ..uru_02f5e.registry import physical_id
from ..uru_02f5f.scope import canonical, vector
from ..uru_02f5g import disk_cover
from ..uru_02f5g.scope import admits
from ..uru_02f5h.transfer import query

from .points import seal, stops_include


SCHEMA = "uru.02g1.asymmetric-shoulder-transfer.v1"
BUDGET = 12000
DEPTH = 24


def auxiliary(target, width):
    if target["stops_deg"][1] != ["-172", "168"]:
        raise ValueError("target has a different asymmetric shoulder")
    trial = deepcopy(target)
    trial["stops_deg"][1] = [str(-width), str(width)]
    return admits(trial)


def direction_margin(model, tip):
    """A lower bound for the sine-elevation advantage over the added arc."""
    a, b, c = model.lengths
    z = tip[2]
    if not a > b > 0 or z <= c:
        return None
    length = root(Interval.point(sum(v * v for v in tip)))
    cos8, sin8 = trig(Q(8), True)
    ratio = b / a
    cone = cos8.scale(ratio) - root(Interval.point(1 - ratio * ratio)) * sin8
    return (z - c) / (length.hi + c) - cone.hi


def read_added_arc(model, tip):
    """Check the same angle inequality through the sine addition formula.

    For every wrist, sin(elevation) >= (z-c)/(|p|+c).
    An omitted positive shoulder places the upper arm at least 8 degrees
    below horizontal. The maximum acute shoulder-to-wrist angle is asin(b/a).
    Compare sin(elevation + 8 degrees) with b/a, lowering the elevation
    conservatively. When elevation + 8 exceeds 90 degrees the angle
    bound already excludes the pose.
    """
    a, b, c = model.lengths
    if not a > b > 0 or tip[2] <= c:
        return False
    length = root(Interval.point(sum(v * v for v in tip)))
    elevation = (tip[2] - c) / (length.hi + c)
    cosine, sine = trig(Q(8), True)
    if elevation >= cosine.hi:
        return True
    adjacent = root(Interval.point(1 - elevation * elevation))
    return elevation * cosine.lo + adjacent.lo * sine.lo > b / a


def produce(physical, tip):
    target, tip = canonical(physical), vector(tip)
    checks = []
    if target["stops_deg"][1] == ["-172", "168"]:
        for width in (168, 172):
            model = auxiliary(target, width)
            relation = "closed-subset" if width == 168 else "outer-disk-with-added-arc-excluded"
            margin = None if width == 168 else direction_margin(model, tip)
            if width == 172 and (margin is None or margin <= 0):
                checks.append({"width": width, "auxiliary_id": model.identity,
                               "relation": relation, "margin_lower": None if margin is None else str(margin),
                               "disk": None})
                break
            disk = disk_cover.propose(model, tip, budget=BUDGET, max_depth=DEPTH)
            checks.append({"width": width, "auxiliary_id": model.identity, "relation": relation,
                           "margin_lower": None if margin is None else str(margin), "disk": disk})
            if disk["grade"] == "YES":
                break
    packet = seal({"schema": SCHEMA, "physical_id": physical_id(target),
                   "request": query(target, tip).task_id(FULL_POINTING), "tip": list(map(str, tip)),
                   "grade": "YES" if checks and (checks[-1]["disk"] or {}).get("grade") == "YES" else "OPEN",
                   "checks": checks})
    if not verify(target, tip, packet):
        raise ValueError(f"asymmetric transfer did not reopen at {packet['request']}")
    return packet


def verify(physical, tip, packet):
    try:
        target, tip = canonical(physical), vector(tip)
        if (set(packet) != {"schema", "physical_id", "request", "tip", "grade", "checks", "sha256"}
                or packet["schema"] != SCHEMA or packet["physical_id"] != physical_id(target)
                or packet["request"] != query(target, tip).task_id(FULL_POINTING)
                or packet["tip"] != list(map(str, tip))
                or seal({k: v for k, v in packet.items() if k != "sha256"}) != packet):
            return False
        checks = packet["checks"]
        if target["stops_deg"][1] != ["-172", "168"]:
            return not checks and packet["grade"] == "OPEN"
        if not 1 <= len(checks) <= 2:
            return False
        approved = False
        for width, row in zip((168, 172), checks):
            model = auxiliary(target, width)
            relation = "closed-subset" if width == 168 else "outer-disk-with-added-arc-excluded"
            if (set(row) != {"width", "auxiliary_id", "relation", "margin_lower", "disk"}
                    or approved or row["width"] != width or row["auxiliary_id"] != model.identity
                    or row["relation"] != relation):
                return False
            disk = row["disk"]
            if width == 168:
                if row["margin_lower"] is not None or not stops_include(target, model.physical) or disk is None:
                    return False
            else:
                if not stops_include(model.physical, target):
                    return False
                margin = direction_margin(model, tip)
                if row["margin_lower"] != (None if margin is None else str(margin)):
                    return False
                if margin is None or margin <= 0:
                    return disk is None and packet["grade"] == "OPEN"
                if disk is None or not read_added_arc(model, tip):
                    return False
            if (disk["work_budget"] != BUDGET or disk["depth_budget"] != DEPTH
                    or not disk_cover.verify(model, tip, disk)):
                return False
            approved = disk["grade"] == "YES"
        return packet["grade"] == ("YES" if approved else "OPEN") and (approved or len(checks) == 2)
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False
