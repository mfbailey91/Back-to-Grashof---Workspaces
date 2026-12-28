"""Keep strict heading, direction cover and numerical exhaustion distinct."""
from ..uru_02f.request import digest, encoded
from ..uru_02f3.directions import verify_heading
from ..uru_02f5f.scope import vector
from ..uru_02f5g import disk_cover, points as older
from ..uru_02f5g.scope import admits
from ..uru_02g1 import headings, point_stage, points, transfer

from .point_binding import task_record

DISK_FIELDS = frozenset({
    "method", "request", "physical_id", "work_budget", "depth_budget",
    "grade", "reason", "examined", "tree", "sha256",
})


def verify_disk(model, tip, packet, *, budget, depth):
    """Check the independent covering partition or repeat its exact exhaustion."""
    try:
        if (set(packet) != DISK_FIELDS or type(packet["examined"]) is not int
                or type(packet["work_budget"]) is not int or type(packet["depth_budget"]) is not int
                or (packet["work_budget"], packet["depth_budget"]) != (budget, depth)
                or not disk_cover.verify(model, tip, packet)):
            return False
        return (packet["grade"] == "YES" or
                packet == disk_cover.propose(model, tip, budget=budget, max_depth=depth))
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False


def verify_heading_channel(model, tip, observation):
    """Check the scheduled search independently of the separate disk channel."""
    try:
        if observation["grade"] == "OPEN":
            if set(observation) != {"grade", "method", "attempts"}:
                return False
        elif observation["grade"] == "NO":
            fields = {"grade", "method", "ray", "proof"}
            if set(observation) not in (fields, fields | {"attempted"}):
                return False
            if (observation["method"] != "exact-directed"
                    or observation["proof"]["strict_status"] != "NO"
                    or not verify_heading(model.query(tip), observation["ray"], observation["proof"])):
                return False
        else:
            return False
        return encoded(observation) == encoded(headings.search(model, tip))
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False


def read_archived_blind(job, row):
    physical, position = job
    model, tip = admits(physical), vector(position)
    task = task_record(physical, tip)
    exact = points.request(physical, tip)
    if (set(row) != {"request", "physical_id", "tip", "heading", "disk", "sha256"}
            or row["sha256"] != digest({k: v for k, v in row.items() if k != "sha256"})
            or row["request"] != exact["request"] or row["physical_id"] != task["physical_id"]
            or row["tip"] != task["tip"]):
        raise ValueError("archived comparison belongs to another exact task")
    if not verify_heading_channel(model, tip, row["heading"]):
        raise ValueError("invalid heading channel or search exhaustion")
    if not verify_disk(model, tip, row["disk"], budget=point_stage.BLIND_BUDGET, depth=point_stage.BLIND_DEPTH):
        raise ValueError("invalid disk channel or cover exhaustion")
    return older.combine(row["heading"]["grade"], row["disk"]["grade"])


def verify_archived_transfer(physical, position, packet):
    """Keep frozen scope and mathematics, adding checked exhaustion at each disk."""
    try:
        if not transfer.verify(physical, position, packet):
            return False
        target = task_record(physical, position)["physical"]
        tip = vector(position)
        for row in packet["checks"]:
            if row["disk"] is not None and not verify_disk(
                transfer.auxiliary(target, row["width"]), tip, row["disk"],
                budget=transfer.BUDGET, depth=transfer.DEPTH,
            ):
                return False
        return True
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False
