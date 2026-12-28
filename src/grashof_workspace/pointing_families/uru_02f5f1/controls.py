"""Exact physical corrections and independently reopened challenge controls."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from fractions import Fraction as Q

from ..uru_02f.request import digest, encoded
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5f import baseline as io, campaign as old

from . import rays, verify_point as reader


_CONTACTS = (
    ("-0.9952538", "0", "0.8320621"),
    ("-0.9948356", "0", "0.8325621"),
    ("-1.314164546", "0", "0.400986174"),
    ("-1.314164546", "0", "0.400986374"),
    ("-0.9952734382603", "0", "0.831648834"),
    ("-0.9952734401822", "0", "0.8316488317"),
)
_EXPECTED = ("NO", "YES", "YES", "NO", "YES", "NO")
_RAY = [14690559163, 19540075307, 96965833820]
_CONTEXT = None


def _refresh(payload):
    payload["sha256"] = digest({k: v for k, v in payload.items() if k != "sha256"})
    return payload


def _address(tip, release):
    return old.request_for({"arm": "06", "tip":tip}, old.physical_context(release))


def cache_control(release, *, producer):
    """Actively try to promote the old 06 mixed exclusion using public mutations."""
    q = _address(_CONTACTS[0], release)
    packet = producer(q)
    intact = encoded(packet)
    if packet["grade"] != "NO" or not reader.verify(q, packet):
        raise ValueError("interior-edge exclusion fails to reopen")
    envelope = reader.read_edge(q, encoded(packet["proof"]["edges"]))
    envelope["U"] = ["0", "0"]
    fake = deepcopy(packet)
    fake["grade"] = "YES"
    fake["reason"] = "all-three-open-failure-bands-avoided"
    fake["proof"]["failure_bands"] = {k: "OUTSIDE" for k in packet["proof"]["failure_bands"]}
    if reader.verify(q, _refresh(fake)):
        raise ValueError("resealed false YES after envelope mutation")
    reader.read_edge.cache_clear()
    if reader.verify(q, fake):
        raise ValueError("resealed false YES after cold restart")
    packet["policy"]["edge_budget"] = 4
    packet["proof"]["edges"]["edges"]["planar"].clear()
    packet["physical"]["abc"][0] = "2"
    if encoded(producer(q)) != intact:
        raise ValueError("mutation crossed the producer cache or default policy")
    return {"source": q.query_id, "verified": "NO", "mutations_rejected": 3}


def contact_send(release):
    from .point import classify

    rows = []
    for i, tip in enumerate(_CONTACTS):
        for sign in (-1, 1):
            query = _address((tip[0], tip[1], str(sign * Q(tip[2]))), release)
            limit = {**reader.POLICY, "edge_budget": 4}
            low = classify(query, policy=limit)
            final = classify(query)
            reflected_ray = None
            if i == len(_CONTACTS) - 1:
                ray = _RAY[:2] + [sign * _RAY[2]]
                reflected_ray = rays.from_heading(query, ray, heading(query.q, ray),
                                                  proposal_family="companion-bracket-independent-ray")
            rows.append({"tip": list(map(str, query.tip)), "result": final, "budget_4": low,
                         "ray": reflected_ray})
    return rows


def contact_read(rows, release):
    counts = Counter()
    for (i, source, sign), row in zip(
            ((i, tip, sign) for i, tip in enumerate(_CONTACTS) for sign in (-1, 1)), rows, strict=True):
        q = _address((source[0], source[1], str(sign * Q(source[2]))), release)
        result = row["result"]
        if (tuple(map(Q, row["tip"])) != q.tip or not reader.verify(q, result)
                or not reader.verify(q, row["budget_4"], policy={**reader.POLICY, "edge_budget": 4})
                or result["grade"] != _EXPECTED[i]):
            raise ValueError("corrected exact contact proof does not reopen")
        if i >= len(_CONTACTS) - 2 and row["budget_4"]["grade"] != "OPEN":
            raise ValueError("tiny work budget did not preserve uncertainty at the new contacts")
        if i == len(_CONTACTS) - 1:
            if not rays.verify(q, row["ray"]) or row["ray"]["established_causes"] != ["mixed"]:
                raise ValueError("contact ray lost its strict mixed explanation")
            forged = _refresh({**row["ray"], "established_causes": ["double-shoulder"]})
            if rays.verify(q, forged):
                raise ValueError("false simultaneous-shoulder cause survived resealing")
        counts[result["grade"]] += 1
    return dict(counts)


def _circle(t):
    return (1-t*t)/(1+t*t), 2*t/(1+t*t)


def extra_roster():
    for rr in ("1.2100", "1.21633", "1.21634", "1.2200", "1.2250", "1.23378", "1.23380", "1.23600"):
        for xsign in (-1,1):
            for ky in (-3,-1,1,3):
                for kz in (-1,1):
                    r = Q(rr)
                    ca, sa = _circle(Q(ky, 100))
                    cb, sb = _circle(Q(kz, 10**6))
                    tip = (r*xsign*ca*cb, r*sa*cb, r*sb)
                    if sum(v*v for v in tip) != r*r:
                        raise ValueError("off-axis test changed radius")
                    yield {"arm":"06", "tip":list(map(str, tip))}


def _init(release):
    global _CONTEXT
    _CONTEXT = old.physical_context(release)


def _extra_candidate(job):
    from .point import classify
    q = old.request_for(job, _CONTEXT)
    return {**job, "analytical": classify(q)}


def _extra_reference(job):
    q = old.request_for(job, _CONTEXT)
    return {**job, "reference": old.independent_reference(q)}


def extra_send(release, path, workers):
    roster = list(extra_roster())
    with ProcessPoolExecutor(max_workers=workers, initializer=_init, initargs=(release,)) as pool:
        io.write_stream(path/"extra-analytical.jsonl.gz", pool.map(_extra_candidate, roster, chunksize=4))
    with ProcessPoolExecutor(max_workers=workers, initializer=_init, initargs=(release,)) as pool:
        io.write_stream(path/"extra-blind.jsonl.gz", pool.map(_extra_reference, roster, chunksize=4))


def extra_read(release, directory):
    ctx = old.physical_context(release)
    counts = Counter()
    for job, left, right in zip(extra_roster(), io.read_stream(directory/"extra-analytical.jsonl.gz"),
                                io.read_stream(directory/"extra-blind.jsonl.gz"), strict=True):
        q = old.request_for(job, ctx)
        result = left["analytical"]
        other = right["reference"]
        if ({k: left[k] for k in job} != job or {k: right[k] for k in job} != job
                or not reader.verify(q, result) or other["method"] not in ("disk", "search")
                or not old.verify_reference(q, other) or other["grade"] != result["grade"]):
            raise ValueError("off-axis independent replay differs")
        counts[result["grade"]] += 1
    return dict(counts)
