"""Focused locks for H13H review-correction software contracts."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from grashof_workspace.spatial_experiments.l5_reconstruction.models import load_campaign_config
from grashof_workspace.spatial_experiments.l5_reconstruction.source_diagnostics import (
    TRACE_SCHEMA,
    _rejection_counts,
    scientific_reference_identity,
)

REPO = Path(__file__).resolve().parents[1]
H13G = REPO / "configs" / "l5_positive_control_h13g_source_pilot_v1.json"
STEPS192 = REPO / "configs" / "l5_positive_control_h13h4_steps192_v1.json"


def _load_study_module():
    path = REPO / "scripts" / "write_h13h4_convergence_study.py"
    spec = importlib.util.spec_from_file_location("write_h13h4_convergence_study", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_rejection_counts_use_steps_once() -> None:
    observation = {
        "branch_trace": {
            "steps": [
                {"accepted": False, "rejection_reason": "corrector"},
                {"accepted": False, "rejection_reason": "corrector"},
                {"accepted": True, "rejection_reason": None},
            ],
            "ray_records": [
                {"rejection_reason_counts": {"corrector": 2}},
            ],
        }
    }
    assert _rejection_counts(observation) == {"corrector": 2}


def test_scientific_fingerprint_includes_nested_reproducibility() -> None:
    identity = scientific_reference_identity(load_campaign_config(H13G))
    assert identity["reproducibility"]["sobol_seed_discovery"] == 310031
    assert identity["reproducibility"]["sobol_seed_confirmation"] == 310032
    assert "continuation_max_steps_per_ray" not in identity["source_control_scientific"]


def test_study_fingerprint_matches_shared_scientific_identity() -> None:
    study = _load_study_module()
    left = study._scientific_config_fingerprint(H13G)
    right = study._scientific_config_fingerprint(STEPS192)
    assert left == right
    assert left["reproducibility"]["sobol_scramble"] is True


def test_stronger_from_candidate_preserves_192_steps() -> None:
    study = _load_study_module()
    name, config_path, _outdir, declared = study._materialize_stronger_from_candidate("steps192")
    assert name == "stronger_from_steps192"
    raw = config_path.read_text(encoding="utf-8")
    assert '"full": 192' in raw or '"full":192' in raw.replace(" ", "")
    assert declared["continuation_max_steps_per_ray"] == 192
    assert declared["c_slice_max_angular_spacing_cell_fraction"] == 0.50
    assert declared["curve_segment_fraction"] == 0.25


def test_trace_schema_is_v2() -> None:
    assert TRACE_SCHEMA.endswith("_v2")
