"""Path overrides keep historical H13H receipts intact."""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _load(name: str, relative: str):
    path = REPO / relative
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_h13h4_defaults_preserve_historical_receipt_paths() -> None:
    study = _load("h13h4_study", "scripts/write_h13h4_convergence_study.py")
    assert study.DEFAULT_OUT_ROOT == Path("outputs/r3a_h13h4_convergence")
    assert study.DEFAULT_RECEIPT_JSON == Path(
        "results/l5_reconstruction/h13h/h13h4_convergence_study.json"
    )
    assert study.DEFAULT_RECEIPT_MD == Path("docs/methods/R3A_H13H_CONVERGENCE_STUDY.md")
    study.configure_paths(
        out_root=Path("outputs/r3a_h13h4_review_corrected"),
        receipt_json=Path(
            "results/l5_reconstruction/h13h/h13h4_review_corrected_convergence_study.json"
        ),
        receipt_md=Path("docs/methods/R3A_H13H_REVIEW_CORRECTED_CONVERGENCE_STUDY.md"),
    )
    assert study.OUT_ROOT == Path("outputs/r3a_h13h4_review_corrected")
    assert study.RECEIPT_JSON.name.startswith("h13h4_review_corrected")
    study.configure_paths(
        out_root=study.DEFAULT_OUT_ROOT,
        receipt_json=study.DEFAULT_RECEIPT_JSON,
        receipt_md=study.DEFAULT_RECEIPT_MD,
    )


def test_h13h2_and_h13h3_receipt_overrides() -> None:
    h2 = _load("h13h2_diag", "scripts/write_h13h2_continuation_diagnosis.py")
    h3 = _load("h13h3_diag", "scripts/write_h13h3_raster_diagnosis.py")
    assert h2.DEFAULT_RECEIPT_JSON_RELATIVE == Path(
        "results/l5_reconstruction/h13h/h13h2_continuation_diagnosis.json"
    )
    assert h3.DEFAULT_RECEIPT_JSON_RELATIVE == Path(
        "results/l5_reconstruction/h13h/h13h3_raster_diagnosis.json"
    )
    h2.configure_paths(
        replay_root=Path("outputs/r3a_h13h2_review_corrected"),
        receipt_json=Path(
            "results/l5_reconstruction/h13h/h13h2_review_corrected_continuation_diagnosis.json"
        ),
        receipt_md=Path("docs/methods/R3A_H13H_REVIEW_CORRECTED_CONTINUATION_DIAGNOSIS.md"),
    )
    h3.configure_paths(
        replay_root=Path("outputs/r3a_h13h3_review_corrected"),
        receipt_json=Path(
            "results/l5_reconstruction/h13h/h13h3_review_corrected_raster_diagnosis.json"
        ),
        receipt_md=Path("docs/methods/R3A_H13H_REVIEW_CORRECTED_RASTER_DIAGNOSIS.md"),
    )
    assert "review_corrected" in h2.RECEIPT_JSON_RELATIVE.as_posix()
    assert "review_corrected" in h3.RECEIPT_JSON_RELATIVE.as_posix()
    h2.configure_paths(
        replay_root=h2.DEFAULT_REPLAY_RELATIVE,
        receipt_json=h2.DEFAULT_RECEIPT_JSON_RELATIVE,
        receipt_md=h2.DEFAULT_RECEIPT_MD_RELATIVE,
    )
    h3.configure_paths(
        replay_root=h3.DEFAULT_REPLAY_RELATIVE,
        receipt_json=h3.DEFAULT_RECEIPT_JSON_RELATIVE,
        receipt_md=h3.DEFAULT_RECEIPT_MD_RELATIVE,
    )


def test_historical_h13h_receipts_remain_present() -> None:
    for name in (
        "h13h2_continuation_diagnosis.json",
        "h13h3_raster_diagnosis.json",
        "h13h4_convergence_study.json",
        "h13h5_five_probe_validation.json",
        "h13h6_documented_stop.json",
    ):
        assert (REPO / "results" / "l5_reconstruction" / "h13h" / name).is_file()
