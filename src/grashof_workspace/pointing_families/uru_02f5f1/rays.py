"""Bind strict directed exclusions and causal explanations to the same ray."""
from ..uru_02f.request import digest, encoded
from ..uru_02f3.directions import verify_heading
from ..uru_02f5f import rays as geometry

from .scope import check

from json import loads


SCHEMA = "uru.02f5f1.directed-cause.v1"
FIELDS = frozenset(("schema", "physical_id", "full_task", "proposal_family", "established_causes",
                    "ray", "proof", "sha256"))


def branch_causes(proof):
    """Interpret only strict branch exclusions in a reopened direction receipt."""
    cert = proof["certificate"]
    if cert["kind"] != "EXCLUDED":
        return []
    rows = cert["branches"]
    admitted = [row for row in rows if row["checks"] and row["checks"][0] is True]
    direct_yaws = {row["bearing_sign"] for row in admitted}
    if len(direct_yaws) != 1 or any(row["checks"][0] is None for row in rows):
        return []
    modes = {}
    for sign in (-1, 1):
        branches = [r for r in admitted if r.get("elbow_sign") == sign]
        if len(branches) == 1 and branches[0]["checks"] == [True, False, True]:
            modes[sign] = "shoulder"
        elif ({r.get("wrist_form") for r in branches} in ({0}, {-1, 1})
              and all(r["checks"][:3] == [True, True, True] and set(r["excluded"]) & {4, 5}
                      for r in branches)):
            modes[sign] = "wrist"
    if len(modes) == 2:
        causes = set(modes.values())
        if causes == {"shoulder"}:
            return ["double-shoulder"]
        if causes == {"wrist"}:
            return ["double-wrist"]
        if causes == {"shoulder", "wrist"}:
            return ["mixed"]
    return []


def from_heading(query, ray, proof, *, proposal_family):
    """Package a ray only after its original FK-backed reader reopens it."""
    if (not check(query) or query.reason is not None or query.q is None or proof.get("strict_status") != "NO"
            or not verify_heading(query.q, ray, proof)):
        raise ValueError("strict blocked ray failed independent readback")
    body = {"schema": SCHEMA, "physical_id": query.physical_id, "full_task": query.query_id,
            "proposal_family": proposal_family, "established_causes": branch_causes(proof),
            "ray": list(ray), "proof": proof}
    return loads(encoded({**body, "sha256": digest(body)}))


def propose(query, family, *, partition=None, max_attempts=18):
    record = geometry.propose(query, family, partition=partition, max_attempts=max_attempts)
    if record is None:
        return None
    return from_heading(query, record["ray"], record["proof"], proposal_family=family)


def verify(query, receipt):
    try:
        return (receipt.keys() == FIELDS and receipt["schema"] == SCHEMA
                and receipt == from_heading(query, receipt["ray"], receipt["proof"],
                                            proposal_family=receipt["proposal_family"]))
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False
