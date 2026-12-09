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

## 2026-12-08 — SF4-03 verified continuation and grounded gallery

SF4-03 is accepted at implementation commit
`c8a12453cd82dc2c8b5955cea8f9ece064b98bf5`. The clean production report is
`results/spatial_fourbar/sf4/continuation_pilot.json`, SHA-256
`510139112ad789c80bb2c9b4d87a2199e6ca74fa2723891890c5e3ac323b62a8`.
Its source-tree receipt records clean HEAD equality before any output write.

The first production diagnostic at commit `7f37ddf` was rejected: UUUR reseed
coverage was `0.6935/0.6774`, URRS direct-chart reversal coverage was
`0.0163/0.0143`, and h/h2/h4 physical overlap was not recorded. Its report hash,
animation hashes, failed gates and disposition remain in
`results/spatial_fourbar/sf4/continuation_recovery.json`; none was promoted to
acceptance evidence. Recovery removed stride-phase aliasing, introduced a
reduced S-center overlap path with direct-to-reduced seam identity, required
all-point bidirectional physical matching and localized singular-value threshold
brackets.

Clean production results:

- 12/12 pilot specimens resolved, 2/2 for every family.
- 6/6 deep controls passed reversal, reseeding and h/h2/h4 label plus physical
  overlap checks. Every bidirectional coverage fraction is `1.0/1.0` at the
  versioned `0.1` per-channel tolerance and `0.8` minimum coverage policy.
- URRS direct-to-reduced seam coverage is `1.0/1.0`; seed physical distance is
  `1.1142e-15`. Both reduced rays return at h, h/2 and h/4.
- The real planted-USRR h/h2/h4 singular-threshold control localizes all three
  brackets below `1e-8`, retains fast rank 6 and independent body rank 20 on
  both sides, and agrees physically within `7.03e-10`. It is explicitly a
  numerical threshold bracket, not a certified physical singularity.
- Six GIFs contain 72 raw solved-pose frames at 640x560 with fixed ground,
  visible closure error and no endpoint snapping. Matplotlib, Pillow, Agg,
  DejaVu Sans font-file and render-contract provenance are hash-bound.
- JSON-only case/recovery/deep checkpoints and GIF sidecars are atomic and
  content-bound. An exact resume completed without recomputation and preserved
  the report hash.

Exact resume:

```bash
cd "/Users/mikebailey/.codex/worktrees/spatial-fourbar-family-solvers/Back-to-Grashof---Workspaces"
env MPLCONFIGDIR=/private/tmp/sf4-production-mpl \
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src MPLBACKEND=Agg \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  scripts/write_sf4_continuation_pilot.py --repo-root . \
  --code-commit c8a12453cd82dc2c8b5955cea8f9ece064b98bf5 \
  --checkpoint-dir outputs/sf4/sf4-03-continuation-pilot-v1/checkpoints \
  --out results/spatial_fourbar/sf4/continuation_pilot.json \
  --animations-dir results/spatial_fourbar/sf4/figures \
  --cases-per-family 2 --deep-controls
```

The report contains the exact clean-output variant and its expected comparison
contract. The held-out corpus was not consulted.

## 2026-12-08 — SF4-04 global accounting blocker after recovery

SF4-04 is `BLOCKED_AFTER_DOCUMENTED_RECOVERY`, not accepted. The pinned backend
is IBEX 2.9.1.0 at source commit `356cc59`, binary SHA-256
`9a393ac02cb6b7197e41b62bd84d71eb4f8ec98784d160584fa172dfac7ba110`,
with bundled SoPlex 4.0.2 under its academic noncommercial license scope.

All six have 2/2 numerical discovery witnesses and 4/4 independently certified
empty controls. Those facts do not certify a regular whole periodic domain. The
release bank per family is 16: 6 attempted, 4 certified empty, 2 regular
attempted-but-unresolved and 10 unattempted. Thus 4/16 are globally certified,
12/16 remain unresolved, the distinct quota is 4/12, and feasible full-periodic
certification is 0/8. Component connectivity is certified for none.

| Family | Solution boxes | Unknown | Pending | Search complete |
|---|---:|---:|---:|---|
| UUUR | 0 | 4181 | 78 | no |
| UURU | 0 | 3068 | 76 | no |
| URUU | 0 | 3141 | 60 | no |
| USRR | 16 | 93 | 0 | no |
| URSR | 1 | 904 | 0 | no |
| URRS | 0 | 6133 | 115 | no |

USRR exhausted three materially distinct attempts: coarse `0.75` subdivision,
`0.25` refinement, and `0.25` refinement with forced parameter `q0`. All retain
unknown boxes. Repeating the same subdivision is outside the recovery ladder;
the next mathematical step is a validated global chart/formulation or a
critical-point real-component method.

Exact checkpoint resume:

```bash
cd "/Users/mikebailey/.codex/worktrees/spatial-fourbar-family-solvers/Back-to-Grashof---Workspaces"
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  scripts/write_sf4_global_pilot.py --repo-root . \
  --code-commit 84dd1e55dd2d2d559f0754bf02339986a0bca215 \
  --checkpoint-dir outputs/sf4/sf4-04-global-pilot-v1/checkpoints \
  --out results/spatial_fourbar/sf4/global_pilot.json
```

The six exact 120-second family-advance commands are retained under
`resume.advance_ibex_commands` in `global_pilot.json`. The recovery report is
`global_recovery.json`, SHA-256
`31a6ddda67caef2aadc91858a4d98897ceb29d9725338d5fa0507868d07ae1df`.

## 2026-12-08 — SF4-05 and SF4-11 bounded partial packages

SF4-05 is `PARTIAL_WITH_GLOBAL_CERTIFICATION_BLOCKER`. Its 12 specimens produce
24 designated-axis records from the same physical trace: every A and B record is
locally driveable numerically, 10 specimens have returned-cycle scope and the two
URRS specimens conservatively remain local-trace scope. There are zero globally
accounted and zero certified behavior specimens. Unknown full-cycle/global
claims remain unknown. Behavior report SHA-256:
`1f625a6f8e0e59f187d174f00d973acca02f156c49e7fe2941067fcdd22f3593`.

SF4-11 is `PARTIAL_WITH_QUALIFICATION_BLOCKERS`. For all six, the exact
body-local defining equations are proved within the stated chart scope and the
claim that normalized attachment lengths determine the equations is disproved
by a reproducible rotation-only attachment counterexample. Length-only behavior,
a universal spatial Grashof inequality and a closed-form global component-count
rule remain unresolved. Analytical report SHA-256:
`0e9b062505f9d5bfef151ecd059d7944382137f66c10159ed8614e2799f5efb7`.

Reproduce the compact reports:

```bash
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  scripts/write_sf4_behavior_pilot.py --repo-root . \
  --code-commit 54959625259a6d03ffd7c0ab82b44e7fdb8323c2 \
  --out /tmp/sf4-behavior-pilot.json
env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  "/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" \
  scripts/write_sf4_analytical_report.py --repo-root . \
  --code-commit fd1e19996266613d1402e1a50bc53162042267cb \
  --out /tmp/sf4-analytical-report.json
```

## 2026-12-08 — bounded program disposition

The program status is `PARTIAL_WITH_BLOCKERS`. SF4-00 through SF4-03 are
accepted. SF4-04 is blocked after documented recovery. SF4-05 and SF4-11 are
useful partial packages but cannot be accepted through their global and
qualification gates. SF4-06/07/08 are blocked-not-qualified; SF4-09/10/12 are
not ready. The frozen 384-case held-out corpus remains untouched, with 0/64
attempted and 0/64 resolved per family and all 64 retained in each release
denominator. No further queue task is ready under the current global method.
