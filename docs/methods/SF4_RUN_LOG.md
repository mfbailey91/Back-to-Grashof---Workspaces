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

## 2026-12-08 — SF4-01 body-local geometry and held-out freeze

SF4-01 is accepted. Commit `2f7eb5e` added strict body-local geometry,
all-six role-aware adapters, real ground selection, deterministic identities,
planted witnesses and independent polygon-excluded no-assembly inputs. The
geometry/corpus slice passed 37 focused tests before materialization, plus
targeted Ruff and strict Mypy checks.

The first committed freeze attempt stopped before writing a case because an
exact planted witness produced a false `2.98e-8` rad rotation error from
`acos(trace)` cancellation. The recovery ladder classified this as a metric
defect, added a near-identity regression, and committed the stable `atan2`
rotation audit at `b082562`. The unchanged corpus contract then built and
verified successfully; no behavior result was consulted.

Frozen denominator:

- Corpus: `sf4_regular_planted_v1`
- Actual serialized held-out geometries: 384 total, 64 for each family
- Rejected candidate attempts: 0
- Manifest file SHA-256:
  `0ec77fc7d7e2e889000fbb114db97af975d44a86050d6518e222f0acf340b654`
- Corpus-content SHA-256:
  `20ce91ef812bd7b50fedc0bf77faeb4c75c7b69c03bac16ced4ecf799f8465ad`
- Domain-content SHA-256:
  `b0cb8e00eb55a8ddee5d7226bc063841ef86b4ea342ba2ade90bf0a8769430bd`

Reproduce the immutable freeze check:

```bash
cd "/Users/mikebailey/.codex/worktrees/spatial-fourbar-family-solvers/Back-to-Grashof---Workspaces"
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  scripts/generate_sf4_corpus.py verify
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  -m pytest -p no:cacheprovider tests/spatial_fourbar_solver/test_geometry.py \
  tests/spatial_fourbar_solver/test_sf4_corpus.py
```

SF4-02 is now ready. The frozen cases are inputs only; using their outcomes for
selection or fitting is prohibited. If a later fix consults them, the run must
disclose that consultation and create a new untouched held-out version before a
new held-out claim.

## 2026-12-08 — SF4-02 independent equations and controls

SF4-02 is accepted at implementation commit `9d1f225` with the reproducible
audit writer at `eb9e6c6`. The frozen held-out outcomes were not evaluated.

The fast path evaluates the body-local directed loop independently of the
archival POE code. The second path uses three moving body poses (21 translation
and quaternion variables) and 20 independently coded center/axis/quaternion
constraints. At every all-six planted control the ranks/nullities are `6/1`
and `20/1`. Explicit pose-to-coordinate and coordinate-to-pose maps align the
physical tangents; each path has its own `1e-5`, `1e-6`, `1e-7` finite-difference
audit. Nonzero witnesses reject the deliberately wrong U-axis order.

For USRR, URSR and URRS, four U/R angles satisfy an independent three-equation
S-center formulation and lift back to the full seven-coordinate equations. A
dedicated seam control records that the XYZ null direction can become pure
Euler gauge while the independent body model stays physically regular. A
separate aligned fixture records genuine physical rank loss. Raw translation,
normalized translation and rotation errors remain separate.

The frozen source-derived UURU control is adapted using its actual joint centers
and axes. Its full source geometry identity is retained, but the SF4 record is
`mechanism_explorer_only`, `workspace_equivalence=false` and
`accepted_for_reconstruction=false`; this does not reverse ADR-064's rejected
source-equivalence conclusion.

Evidence:

- Focused SF4 suite: 77 passed
- Equation audit:
  `results/spatial_fourbar/sf4/equation_audit.json`
- Audit SHA-256:
  `b1218781c59ca08bc1c1d9fcee48553259fd56710b6bc42712ac25e2df55f7ce`
- Solver config SHA-256:
  `ee6cbc1bad905619e01bb47a84590f4585cc932450a7b7717f9ff57edbeec4ab`

Reproduce:

```bash
cd "/Users/mikebailey/.codex/worktrees/spatial-fourbar-family-solvers/Back-to-Grashof---Workspaces"
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  -m pytest -p no:cacheprovider tests/spatial_fourbar_solver
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  scripts/write_sf4_equation_audit.py \
  --code-commit eb9e6c6bb67ca80738c32f4b13c12c52cbfa08ca \
  --out /tmp/sf4-equation-audit.json
```

SF4-03 and SF4-04 are now ready in parallel. Equation validation establishes
local physical consistency, not branch return, component completeness or a
family theorem.
