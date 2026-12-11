# Parameter atlas bounded-sequence checkpoint

> Historical preflight. See the [current PA checkpoint](PA_CURRENT_CHECKPOINT.md)
> for later execution and review dispositions.

This is the earlier preflight record. See the [PA review and first pilot receipt](PA_REVIEW_AND_PILOT_RECEIPT.md)
for the later focused budget, corrected input identities, and completed eight-slot pilot.

**Revision** `codex/parameter-space-handoff` at `3dc392e`, with local
PA-02A and PA-02B changes. The user selected bounded-sequence mode. The latest
visual choice pairs the 2D slice with the square bipyramid.

| Unit | Recorded disposition |
| --- | --- |
| PA-PREFLIGHT | Stage 2 evaluator, fixture checks, and offline Chrome controls verified. The written plan was available. The separately requested `execution_queue.json` was absent from the handoff and checkout. |
| PA-02B-3 | [Animation, five stills, frame data and receipt](../../paper/animation/README.md) |
| PA-03A | [Spatial geometry, query, feature and metric contract](03A_UURU_DESCRIPTOR_CONTRACT.md#implemented-contract), with focused invariance checks |
| PA-03B preparation | 24 parent groups and 96 inputs frozen. Eight development witness checks passed. Zero standalone continuation jobs started. |
| PA-03B-1 and downstream | Await the execution queue and its exact caps. Benchmark and prediction depend on the pilot integrity gate and usable reference evidence. |

## Spatial checkpoint and resume

The current run directory is `outputs/parameter_atlas/uuru-preflight-v2`.
Manifest identity is `41bfaab52645292c85579160570f82b4090c764c05a136f827f0013f9fef106f`.
The split contains 12 training, 6 calibration, and 6 final parent groups, each
with four inputs. Eight witness checks use two training parents and record source
closure, pointing agreement, and fast and independent body residuals. The
earlier draft directory is superseded by this gauge-corrected manifest. All
reference solves remain queued.

```bash
PYTHONPATH=src python -B -m grashof_workspace.parameter_atlas.uuru_manifest \
  --output outputs/parameter_atlas/uuru-preflight-v2
PYTHONPATH=src MPLBACKEND=Agg python -B -m pytest -p no:cacheprovider \
  tests/test_parameter_atlas_uuru.py tests/spatial_fourbar_solver/test_source_uuru.py \
  tests/test_l5_behavior_atlas_uuru_roundtrip.py tests/spatial_fourbar_solver/test_physical_domain_contract.py \
  tests/spatial_fourbar_solver/test_directed_loop_contract.py tests/test_parameter_atlas_planar.py \
  tests/test_planar3r.py tests/test_fourbar.py tests/test_atlas.py
```

Resume with the supplied `execution_queue.json`. Reconcile its limits with the
written plan, bind the solver and resource policy to the PA-03B-1 run identity,
and exercise interruption/resume on the training pilot. The standalone records
have `mechanism_explorer_only` provenance and unresolved source component IDs.
