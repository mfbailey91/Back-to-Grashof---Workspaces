"""02G.1 exact target binding and OPEN exhaustion for 5F.1 point receipts."""
from ..uru_02f.request import Request, encoded
from ..uru_02f5f1 import point, scope, verify_point


def check(query):
    try:
        if not scope.check(query):
            return False
        if query.q is None:
            return True
        attached = query.q
        rebuilt = Request.from_profile(query.lengths, query.tip, attached.physical_profile,
                                       heading=attached.requested_heading)
        return (encoded(rebuilt.as_dict()) == encoded(attached.as_dict())
                and rebuilt.task_id(query.task) == query.query_id)
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False


def classify(query, **kwargs):
    if not check(query):
        raise ValueError("nested exact request differs from its physical query")
    return point.classify(query, **kwargs)


def verify(query, packet, *, topology=None, policy=None):
    if not check(query) or not verify_point.verify(query, packet, topology=topology, policy=policy):
        return False
    if packet["grade"] == "OPEN" and packet["proof"]["stop"] != "domain":
        # OPEN carries numerical exhaustion rather than a theorem about the
        # tip. Recreate that bounded computation so relabeling a decisive
        # cover after removing its partition cannot establish exhaustion.
        return packet == classify(query, topology=topology, policy=policy)
    return True
