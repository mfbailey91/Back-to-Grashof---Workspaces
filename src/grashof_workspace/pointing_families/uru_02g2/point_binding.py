"""Rebuild the exact six-axis task and any nested solver target before use."""
from json import loads

from ..uru_02f.request import DIRECTED_HEADING, FULL_POINTING, REACH, Request, digest, encoded
from ..uru_02f5e.registry import physical_id
from ..uru_02f5f.scope import canonical, vector
from ..uru_02f5f1 import point, scope
from ..uru_02g1 import fixed_query, points

TASKS = frozenset({REACH, FULL_POINTING, DIRECTED_HEADING})


def task_record(physical, tip, task=FULL_POINTING, ray=None):
    """Keep calibration and all six stops in the outer scientific identity."""
    if task not in TASKS or (task == DIRECTED_HEADING) != (ray is not None):
        raise ValueError("a signed heading belongs to the directed-heading task only")
    source = canonical(physical)
    location = vector(tip)
    direction = None
    if ray is not None:
        signed = vector(ray)
        square = sum(v * v for v in signed)
        if not square:
            raise ValueError("directed headings must be nonzero")
        direction = [str(v * abs(v) / square) for v in signed]
    body = {"schema": "uru.02g2.physical-task.v1", "physical": source,
            "physical_id": physical_id(source), "task": task,
            "tip": list(map(str, location)), "signed_heading_squares": direction}
    return {**body, "task_id": digest(body)}


def check_query(query):
    """Reject detached numeric or serialized fields even on a cache hit."""
    try:
        if not fixed_query.check(query):
            return False
        attached = query.q
        ray = None if attached is None else attached.requested_heading
        if attached is None and query.task == DIRECTED_HEADING:
            # For unsupported calibrations the parent checked the sealed signed
            # squares and purpose. There is deliberately no numerical chart.
            return query.reason is not None and query.physical_wire == encoded(canonical(query.physical))
        expected = scope.request(query.physical, query.tip, registry=points.CATALOG,
                                 task=query.task, ray=ray)
        if expected != query:
            return False
        if attached is None:
            return query.reason is not None
        reopened = Request.reopen(attached.as_dict())
        return (reopened == attached and
                encoded(reopened.as_dict()) == encoded(attached.as_dict()))
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False


def require_query(query):
    if not check_query(query):
        raise ValueError("numerical and serialized targets do not bind to the exact physical task")
    return query


def verify_request(expected, actual, task=FULL_POINTING):
    """Read a nested request with exact lengths, calibration and authored chart."""
    try:
        return (expected == actual and
                encoded(expected.as_dict()) == encoded(actual.as_dict()) and
                expected.task_id(task) == actual.task_id(task))
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False


def evaluate(query, table=None, *, topology=None, policy=None):
    require_query(query)
    if table is not None and query.physical_id != table.physical_id:
        raise ValueError("prepared interval belongs to another physical profile")
    slabs = table.thaw() if table is not None and query.sector < 0 else None
    receipt = point.classify(query, topology=topology, policy=policy, slabs=slabs)
    if not verify(query, receipt, topology=topology, policy=policy):
        raise ValueError("prepared result failed independent task readback")
    # Always return a detached value even if the upstream implementation later caches reports.
    return loads(encoded(receipt))


def verify(query, receipt, *, topology=None, policy=None):
    return check_query(query) and fixed_query.verify(query, receipt, topology=topology, policy=policy)


def batch(queries, table=None, *, topology=None, policy=None):
    checked = tuple(require_query(query) for query in queries)
    return [evaluate(query, table, topology=topology, policy=policy) for query in checked]
