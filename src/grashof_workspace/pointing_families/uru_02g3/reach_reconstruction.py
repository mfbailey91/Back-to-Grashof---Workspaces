"""Continuous reach enclosures on archived lines, new sections and full boxes."""

import json
from collections import Counter
from fractions import Fraction as Q
from itertools import product

import numpy as np

from ..uru_02f.request import Profile
from ..uru_02f5c import reach as proposer
from ..uru_02f5c import verify_reach
from ..uru_02f5e import narrow, typical_verify
from ..uru_02g2 import records
from .reach import LABEL, NO, OPEN, YES, B, Bound, Chart

EDGE_PIN = "254fb511fdbbf271faaa89207606175056aa239025e76a3937fddee19676fe3f"
ATLAS_PIN = "6ba4ecc1c94b4a0225853dbb20982ceb4cbd4c8df126c043d2035b9ad0e299b5"
ROSTER = {
    "01-narrow": 2,
    "02-typical90": 72,
    "03-narrow": 9,
    "08-narrow": 1,
    "09-narrow": 14,
    "10-narrow": 124,
}
CUTS = {"10-narrow": (2, Q(0)), "02-narrow": (2, Q(0)), "02-typical90": (0, Q(-27, 20))}
EDGE_DEPTH = 40
CELL_CAP = 60_000


def inputs(previous):
    root = previous / "stages"
    source = records.member(root / "D06", "reach_edge_proofs.jsonl")
    atlas = records.member(root / "D09", "atlas/atlas.json")
    if records.sha(source) != EDGE_PIN or records.sha(atlas) != ATLAS_PIN:
        raise ValueError("changed D06 edge or D09 physical roster")
    model = {
        r["case"]: r["physical"]
        for r in records.read(atlas)["cases"]
        if r["case"] in set(ROSTER) | set(CUTS)
    }
    rows = [json.loads(row) for row in source.read_bytes().splitlines()]
    if (
        Counter(r["case"] for r in rows) != ROSTER
        or len({r["edge_id"] for r in rows}) != 222
        or set(model) != set(ROSTER) | set(CUTS)
    ):
        raise ValueError("incomplete reach challenge roster")
    return model, rows


def array(values):
    bounds = [B(v) for v in values]
    return Bound(np.array([v.lo for v in bounds]), np.array([v.hi for v in bounds]))


def take(v, indexes):
    return Bound(v.lo[indexes], v.hi[indexes])


def affine(rows):
    for row in rows:
        probes = row["probes"]
        start, end = (tuple(map(Q, probes[i]["tip"])) for i in (0, -1))
        if start == end or row["task"] != "reach":
            raise ValueError("requires non-degenerate RL segment")
        for p in probes:
            t = Q(p["t"])
            if not 0 <= t <= 1 or tuple(x + (y - x) * t for x, y in zip(start, end)) != tuple(
                map(Q, p["tip"])
            ):
                raise ValueError("probe detached from claimed segment")
        yield start, tuple(y - x for x, y in zip(start, end))


def line_cover(model, rows, depth=EDGE_DEPTH):
    """Enclose every dyadic segment, coalesce like grades, preserve OPEN contact strips."""
    if not 1 <= depth <= 40 or any(r["physical_id"] != model.identity for r in rows):
        raise ValueError("invalid level or detached reach profile")
    starts, spans = zip(*affine(rows))
    starts, spans = ([array(col) for col in zip(*v)] for v in (starts, spans))
    lines = np.arange(len(rows))
    idx = np.zeros(len(rows), dtype=np.int64)
    parts = [[] for _ in rows]
    for k in range(depth + 1):
        t = Bound(idx / 2**k, (idx + 1) / 2**k)
        xyz = [take(a, lines) + t * take(b, lines) for a, b in zip(starts, spans)]
        states = model.classify(xyz)
        split = (states == OPEN) & (k < depth)
        if np.count_nonzero(split) > CELL_CAP:
            split[:] = False
        for line, i, v in zip(lines[~split], idx[~split], states[~split]):
            parts[line].append((int(i) << (depth - k), int(i + 1) << (depth - k), int(v)))
        if not split.any():
            break
        lines = np.repeat(lines[split], 2)
        idx = (2 * idx[split, None] + np.arange(2)).ravel()
    for row, cells in zip(rows, parts):
        spans = []
        for lo, hi, state in sorted(cells):
            if lo != (spans[-1][1] if spans else 0) or hi <= lo:
                raise ValueError("non-partition of reach line")
            if spans and spans[-1][2] == state:
                spans[-1][1] = hi
            else:
                spans.append([lo, hi, state])
        if spans[-1][1] != 2**depth:
            raise ValueError("incomplete RL line")

        def ratio(n):
            return str(Q(n, 2**depth))

        checks = []
        for p in row["probes"]:
            pos = Q(p["t"]) * 2**depth
            got = {LABEL[v] for l, h, v in spans if l <= pos <= h and v != OPEN}
            if got and got != {p["verified"]}:
                raise ValueError("line cover contradicts independently checked D06 witness")
            checks.append({"t": p["t"], "independent": p["verified"], "cover": next(iter(got), "OPEN")})
        band_width = sum(h - l for l, h, v in spans if v == OPEN)
        yield {
            "case": row["case"],
            "task": "reach",
            "physical_id": model.identity,
            "edge_id": row["edge_id"],
            "start": row["probes"][0]["tip"],
            "end": row["probes"][-1]["tip"],
            "probes": checks,
            "unresolved_fraction": ratio(band_width),
            "cells": [[ratio(l), ratio(h), LABEL[v]] for l, h, v in spans],
        }


def independent(physical, coords, denom):
    """Independent older point checks, with no unproved label substituted for OPEN."""
    setup = narrow.describe(physical)
    if setup is None:
        return [
            typical_verify.read_point(physical, tuple(Q(int(i), denom) for i in xyz))[0] for xyz in coords
        ]
    profile = Profile.create(setup["stops"], units="degrees")
    lengths = tuple(map(Q, physical["abc"]))
    codes = proposer.candidate_codes(lengths, profile, coords, denom)
    checked = verify_reach.read_codes(lengths, profile, coords, denom, codes)
    return [{"Y": "YES", "N": "NO", "O": "OPEN"}[chr(int(code))] for code in checked]


def grid(physical, case, section, depth):
    """Cover the full signed physical cube or plane, without symmetry assumptions."""
    chart = Chart.bind(physical)
    total = sum(chart.lengths)
    fixed, offset = CUTS[case] if section else (None, None)
    axes = [i for i in range(3) if i != fixed]
    dim = len(axes)
    corners = np.array(list(product((0, 1), repeat=dim)), dtype=np.int64)
    ij = np.zeros((1, dim), dtype=np.int64)
    blocks = []
    counts = Counter()
    convergence = []
    samples = []
    for k in range(depth + 1):
        coords = [B(offset)] * 3 if section else [None] * 3
        for u, axis in enumerate(axes):
            lo = ij[:, u] * (2.0 / 2**k) - 1.0
            coords[axis] = Bound(lo, lo + 2.0 / 2**k) * B(total)
        state = chart.classify(coords)
        split = (state == OPEN) & (k < depth)
        for v in (NO, OPEN, YES):
            selected = ij[(state == v) & ~split]
            if len(selected):
                units = len(selected) * 2 ** (dim * (depth - k))
                counts[LABEL[v]] += units
                blocks.append({"level": k, "grade": LABEL[v], "lower_indices": selected.tolist()})
                if v != OPEN:
                    samples.extend(
                        (k, p, LABEL[v]) for p in selected[:: max(1, len(selected) // 12)][:12]
                    )
        if k >= depth - 2:
            convergence.append(
                {
                    "depth": k,
                    "open_fraction": str(Q(int(np.count_nonzero(state == OPEN)), 2 ** (dim * k))),
                }
            )
        if not split.any():
            break
        ij = (2 * ij[split, None, :] + corners[None, :, :]).reshape(-1, dim)
    if sum(counts.values()) != 2 ** (dim * depth):
        raise ValueError("partition measure mismatch")
    # Recheck separately sampled centers of decisive boxes using pre-02G.3 algorithms.
    den = (1 << depth) * total.denominator * (offset.denominator if section else 1)
    check = []
    for k, idx, v in samples:
        p = [offset] * 3
        for j, i in enumerate(axes):
            p[i] = (Q(int(idx[j]) * 2 + 1, 1 << k) - 1) * total
        if any((t * den).denominator != 1 for t in p):
            raise ValueError("rounded validation point")
        check.append([int(t * den) for t in p])
    grades = independent(physical, np.array(check, dtype=np.int64), den)
    if any(g != "OPEN" and g != v for g, (_, _, v) in zip(grades, samples, strict=True)):
        raise ValueError("independent physical cell center conflict")
    measure = (2 * total) ** dim / 2 ** (dim * depth)
    return {
        "task": "reach",
        "case": case,
        "physical_id": chart.identity,
        "axes": axes,
        "fixed_axis": fixed,
        "offset": str(offset) if section else None,
        "extent": str(total),
        "depth": depth,
        "independent_center_counts": dict(Counter(grades)),
        "independent_center_conflicts": 0,
        "convergence": convergence,
        "measure_power": dim,
        "measure_bounds": [str(counts["YES"] * measure), str((counts["YES"] + counts["OPEN"]) * measure)],
        "blocks": blocks,
    }
