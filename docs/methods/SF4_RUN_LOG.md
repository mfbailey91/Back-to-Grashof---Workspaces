# SF4 Run Log

This is the resumable execution log for the standalone six-family spatial
four-bar program authorized by ADR-064. Scientific outputs remain
`mechanism_explorer_only` and `accepted_for_reconstruction=false`.

## 2026-12-08 — SF4-00 baseline checkpoint

### Identity and isolation

- Branch: `research/spatial-fourbar-family-solvers`
- Required base: `b164dca9ab7687949eb4853943f681361a956f59`
- Applied planning commit: `c8b7d64846d9571d3c48c4f9cc430ffcf99b6042`
- Handoff patch SHA-256:
  `d70ac93f2b4547468fc4d71ac69c06a1b60b4db8c95f0bf1c52374625191449c`
- Isolated worktree:
  `/Users/mikebailey/.codex/worktrees/spatial-fourbar-family-solvers/Back-to-Grashof---Workspaces`

The unrelated dirty checkout at
`/Users/mikebailey/Documents/Back to Grashof - Workspaces` was inspected but not
modified. Its existing virtual environment was used read-only because the
isolated worktree has no duplicate environment.

### Protected evidence

The hashes and immutable semantics are recorded in
[`protected_manifest.json`](../../results/spatial_fourbar/sf4/protected_manifest.json).
All three aggregate checks matched the planning-base files. In particular, SF4
does not change the H13H documented stop, the H13I gate, the L5
`parent_incomplete` status, the L6 `scaffold_only` status, or the rejection of
fixed-axis source equivalence as evidence for natural UURU.

### Baseline checks

The all-six local starting gate passed with **4 passed, 2 deselected** in 8.13 s:

```bash
cd "/Users/mikebailey/.codex/worktrees/spatial-fourbar-family-solvers/Back-to-Grashof---Workspaces"
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src MPLBACKEND=Agg \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  -m pytest -p no:cacheprovider tests/test_spatial4bar_v03.py \
  -k 'all_families_expand or reference_closure_rank or one_kernel_continues or continuation_is_nontrivial' \
  --tb=short
```

The protected-invariant check passed with **7 passed, 1 skipped** in 1.22 s:

```bash
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  -m pytest -p no:cacheprovider tests/test_l5_h13_locked_invariants.py \
  tests/test_l5_h13h0_baseline_receipt.py
```

The reusable spatial-kernel audit passed **67 tests** in 41.66 s:

```bash
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src MPLBACKEND=Agg \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  -m pytest -p no:cacheprovider tests/test_spatial4bar_geometry.py \
  tests/test_spatial4bar_v03.py tests/test_spatial4bar_v04.py \
  tests/test_spatial4bar_v04b.py tests/test_spatial4bar_v04c.py \
  tests/test_spatial4bar_axis_drive.py tests/test_spatial4bar_explorer.py \
  tests/test_spatial_v06h3_branch_continuation.py \
  tests/test_l5_behavior_atlas_contract.py \
  tests/test_l5_behavior_atlas_uuru_roundtrip.py
```

Mypy passed 111 source files and the Markdown-link checker passed. Repository-wide
Ruff retained five inherited findings, recorded verbatim in
[`baseline.json`](../../results/spatial_fourbar/sf4/baseline.json). They are in
three H13 writer scripts and two existing spatial-experiment modules; none is
attributed to SF4 and no protected code was rewritten to hide them.

The available reusable environment is Python 3.14.0. Python 3.12 was absent.
Release results therefore require a clean 3.12 rerun or an explicit environment
variance disclosure.

### Scientific status

The baseline establishes only the existing six-family reference closure, regular
local rank controls and nontrivial local continuation. It establishes no global
component count, periodic return, designated-axis behavior, no-assembly result,
family qualification, behavior map or analytical classification.

SF4-00 was accepted at checkpoint
`f7dee0e1a4a9b9c6f00ae72533ebf207a246a4e9`; the ignored runtime state binds
that commit, the configuration and the protected evidence hashes. SF4-01 is now
in progress. It must freeze the actual final held-out geometries and the
domain/split manifest before any SF4-02 numerical tuning.

### Resume

Verify the compact baseline checkpoint:

```bash
cd "/Users/mikebailey/.codex/worktrees/spatial-fourbar-family-solvers/Back-to-Grashof---Workspaces"
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  -m pytest -p no:cacheprovider tests/spatial_fourbar_solver/test_sf4_baseline.py
```

Then read these files together before advancing:

1. `outputs/sf4/state/program_state.json`
2. `results/spatial_fourbar/sf4/family_status.json`
3. this run log
4. `docs/methods/SF4_WORK_QUEUE.json`

Do not begin tuning until the SF4-01 frozen-corpus artifact exists and its hash is
recorded in runtime state.
