"""Separate physical, selected-ray, full-sphere and grid identities for 02F.2A."""
from __future__ import annotations

from ..uru_02f.request import digest, exact

SOLVER = "02F2A.1"
PROOFS = "outer-alignment.v1/position-union.v1/pointing-02F2.3"
SCHEMA = "uru.02f2a.identities.v1"


def ray_spec(requested):
    """An oriented unit ray as exact ratios divided by the square root of their norm."""
    if requested is None:
        return None
    if not isinstance(requested, (tuple, list)) or len(requested) != 3:
        raise ValueError("requested heading requires three physical components")
    raw = tuple(exact(v) for v in requested)
    scale = max(map(abs, raw))
    if not scale:
        raise ValueError("requested heading cannot be zero")
    ratios = tuple(v / scale for v in raw)
    return {
        "schema": "uru.02f2a.normalized-ray.v1",
        "ratios": [str(v) for v in ratios],
        "norm_squared": str(sum(v * v for v in ratios)),
    }


def point_identity(q, authored, calculation, requested):
    wire = digest({
        "schema": "uru.02f2a.authored-physical.v1",
        "physical_request_id": q.identity,
        "length_unit": q.payload()["length_unit"],
        "literal_request": authored,
    })
    position = digest(("position", SOLVER, PROOFS, wire, calculation))
    ray = ray_spec(requested)
    return {
        "schema": SCHEMA,
        "solver": SOLVER,
        "proof_suite": PROOFS,
        "physical_request_id": q.identity,
        "authored_request_id": wire,
        "position_calculation_id": position,
        "selected_heading_id": digest(("selected-heading", position, ray)) if ray else None,
        "full_pointing_id": digest(("full-pointing", position)),
        "selected_ray": ray,
    }


def grid_identity(grid_id):
    return {
        "calculation_suite": SOLVER,
        "grid_calculation_id": digest(("grid", SOLVER, PROOFS, grid_id)),
        "reference_calculation_id": digest(("comparison-reference", SOLVER, PROOFS, grid_id)),
    }
