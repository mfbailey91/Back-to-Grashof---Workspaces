# Codex start/resume — six spatial four-bar families

**Status:** Execution handoff; the planning commit does not implement the solver.
**Branch:** `research/spatial-fourbar-family-solvers`.
**Base:** `b164dca9ab7687949eb4853943f681361a956f59`.
**Plan:** [SF4 execution plan](SPATIAL_FOURBAR_FAMILY_SOLVER_EXECUTION.md).
**Queue:** [SF4_WORK_QUEUE.json](SF4_WORK_QUEUE.json).

## Paste this instruction into Codex

```text
Work in mfbailey91/Back-to-Grashof---Workspaces on
research/spatial-fourbar-family-solvers.

Read docs/methods/CODEX_SPATIAL_FOURBAR_FAMILY_SOLVERS.md,
docs/methods/SPATIAL_FOURBAR_FAMILY_SOLVER_EXECUTION.md, and
docs/methods/SF4_WORK_QUEUE.json. Implement the authorized SF4 program.

Proceed through all ready work packages without asking for confirmation after
each step. Implement and test real geometry, assembly/component discovery,
continuation, both designated-axis behavior records, independent verification,
family qualification, conservative behavior maps and analytical investigations.
Keep working through ordinary failures using the prescribed recovery ladder.
Parallelize independent family/backend/verification tasks after shared contracts
stabilize. Do not stop at a plan, scaffolding, one animation or one family demo.

Start from the existing all-six closure kernel and the adaptive branch engine.
Never use mock classification as evidence. Preserve roles, ground, joint limits
and the difference between a returned trace and complete component accounting.
Keep numerical validation, specimen-domain certificates and analytical proofs
separate. Preserve all attempted cases and explicit unresolved results.

This is standalone mechanism research. Follow ADR-064: descriptors/behavior maps
are authorized in this scope, while workspace promotion and H13/L6 gates remain
unchanged. Preserve historical configs/results and shared campaign defaults.

Make coherent local commits, checkpoint progress and costly jobs, and resume
from recorded state after interruptions. Do not merge to main. Use the final
acceptance matrix to report each family's actual solved scope and remaining
obligations. If no further ready work is possible, deliver the partial solver,
reproducible blocker and exact next command; do not invent completeness.
```

## 1. Establish the workspace

Inspect local changes before switching. If another task has uncommitted work,
create an isolated worktree. Do not stash, overwrite or reset someone else's
files. From a clean checkout with the remote planning branch available:

```bash
git fetch origin
git switch research/spatial-fourbar-family-solvers
git status --short
git rev-parse HEAD
```

If the local branch does not yet exist, use:

```bash
git switch --track origin/research/spatial-fourbar-family-solvers
```

For an isolated worktree instead, use a new task-local branch based on the remote
planning branch, or attach the existing local branch only if no worktree uses it.
Keep the planning history and record the actual implementation branch in state.
Do not force-move an existing branch to match the historical base.

Read repository instructions and these scientific references before editing:

- [Current status](../CURRENT_STATUS.md).
- [Mechanism behavior and stitching](../theory/MECHANISM_BEHAVIOR_AND_STITCHING.md).
- [Universal-joint drive contract](U_JOINT_DRIVE_CONTRACT.md).
- [ADR-064](../reference/DECISIONS.md#adr-064--standalone-spatial-four-bar-family-solutions).

Create or reuse a local virtual environment with Python 3.12 and the project dev
dependencies. Always verify the imported package resolves to the current
worktree. Set `PYTHONPATH=src` when reusing an environment installed from another
checkout. Record versions and installed optional global-solver backends.

## 2. Run the existing fast starting gate

This command exists at the planning base:

```bash
PYTHONPATH=src python -m pytest tests/test_spatial4bar_v03.py \
  -k 'all_families_expand or reference_closure_rank or one_kernel_continues or continuation_is_nontrivial' \
  --tb=short
```

Planning-time verification: **4 passed, 2 deselected**. This establishes only
reference closure/rank and local motion for the six families.

Run the following once to record baseline quality failures, then repeat when
relevant changes could affect them:

```bash
python -m ruff check .
PYTHONPATH=src python -m mypy src
python scripts/check_markdown_links.py
```

Run meaningful focused tests while building. Run the full default suite at the
integration/release gate, with prior failures classified. Do not broaden testing
repeatedly without a concrete remaining risk. Do not silently fix H13 numerical
policy or regenerate protected evidence to obtain a clean baseline.

## 3. Resume before starting new work

If `outputs/sf4/state/program_state.json` exists:

1. Read it with `docs/methods/SF4_RUN_LOG.md` and the latest compact family matrix.
2. Check branch, code commit, configuration, geometry and dependency hashes.
3. Recover completed tasks and valid cached artifacts; invalidate only work whose
   actual inputs changed.
4. Inspect any recorded live process before starting a duplicate expensive job.
5. Resume the highest-priority ready package or relevant hard case.

If state is absent, start SF4-00. The committed queue is the plan; do not claim its
initial `PLANNED` entries are completed evidence. Runtime state should include
commands, outputs, gate results and actual artifact hashes before marking a task
accepted. Maintain a concise committed run log at package boundaries.

## 4. Execution order and useful parallel work

The normal order is SF4-00 through SF4-12. The dependency graph in the queue is
authoritative for scheduling; development may continue on local-only portions
while a global certificate is pending, without promoting their evidence.
`qualification_requires` and `certified_mode_requires` are acceptance gates, not
optional hints. Freeze the actual held-out geometries and split/domain manifest
in SF4-01, before tuning; SF4-09 runs that preserved corpus. All 64 held-out cases
per family stay in the denominator, with at least 52 resolved for release.
Use per-family subrecords for SF4-04 through SF4-11: a ready family can proceed
to its benchmark/map while another is blocked. Resolve dependency gates for the
same family and check them transitively. SF4-11 equation/criterion development may
start after SF4-02; final acceptance waits for the relevant references. Aggregate
acceptance requires every assigned family. Partial reporting is always allowed.

- One worker owns common geometry, identities and integration.
- One worker may own the global backend and independent verification.
- After interfaces stabilize, one worker owns three-U/one-R qualification.
- Another may own U/S/two-R qualification or grounded readouts.

Do not let several workers edit the same schema or shared continuation engine
simultaneously. Each worker returns a concrete patch, focused verification and
unresolved assumptions. The integrator reviews scientific status before joining
results.

Get the first real all-six grounded motion report by SF4-03. Then complete global
accounting and behavior qualification before investing in a broad atlas or UI.
The output should remain useful throughout the program.

## 5. What Codex may decide autonomously

The user has authorized this program's implementation on a new branch. Choose
routine algorithms, local open-source dependencies, task branches/worktrees,
tests, numerical experiments and reversible refactors within the plan. Make
coherent local commits and continue after passing gates. Use diagnosed failures
to choose among the plan's methods; record the choice and evidence.

The plan does not authorize merging to main, paid external compute, destructive
changes to existing evidence, sending messages to others, or unrelated projects.
An unavailable dependency is an external blocker for that backend, not permission
to simulate a successful result. Continue other useful work and implement the
declared fallback when feasible.

The existing reconstruction descriptor deferral does not require asking again
about this standalone scope: ADR-064 records the current user instruction.
Source/workspace acceptance requirements continue to apply in full.

## 6. Stop conditions and final report

Continue through tests, bug fixes, implementation and bounded numerical work.
At a difficult case, preserve its identity, try the recovery ladder, queue the
remaining obligation and continue independent work. At a context/runtime limit,
write a checkpoint and exact resume command. Execution resumes only when an agent
environment is actually running; a file does not create a background service.

Finish with:

- Exact branch and commit.
- Six-family/twelve-axis status matrix with actual evidence scope.
- Calibration, held-out, independent and global-certification denominators.
- Commands and retained artifacts reproducing the results.
- Demonstrated analytical results, counterexamples and unproved conjectures.
- Remaining hard cases and the next executable work item.
- Explicit status: `COMPLETE_SCOPED`, `PARTIAL_WITH_BLOCKERS`, or `EXTERNAL_BLOCK`.

Never claim all mathematical families are solved from a finite sample bank.
Never call a working numerical solver incomplete merely because it has no new
universal inequality: state its achieved scope precisely, then continue the
remaining authorized research tasks.
