# Parameter atlas: Cursor / Codex execution packets

**Status:** Staged implementation plan, with two corrective patches supplied.
**Date:** 2026-12-08.
**Reviewed base:** `88506a1454f8cb0745f8c566c5f8aeb24d18fc9f`
on `research/spatial-fourbar-family-solvers`.
**Authority:** User-requested repairs, planar communication/control work, and
restricted spatial mechanism exploration; ADR-065. The project
[roadmap](../../ROADMAP.md) remains the forward-plan authority.

## What to run next

Apply and validate the two repair patches first. They are already implemented
in this handoff; the repair packets also explain how to reproduce them on a
different branch. PA-02A and the [PA-02B static paper set](../../paper/PARAMETER_SPACE_FIGURE_STORYBOARD.md#5-static-paper-panels)
are implemented, along with the [PA-02B interactive demonstration](02B_STAGE2_RETAINED_VIEWS.md).
The [planar animation](../../paper/animation/README.md) and the
[UURU descriptor contract](03A_UURU_DESCRIPTOR_CONTRACT.md#implemented-contract)
are also implemented. See the [local review and first spatial pilot](PA_REVIEW_AND_PILOT_RECEIPT.md)
for the original pilot evidence. The [fresh confirmations](PA_03B_CONFIRMED_CONTROLS.md)
qualified two nominated numerical control traces. They leave the broader
corpus and source completeness open.

The [repair validation receipt](REPAIR_VALIDATION.md) records the implemented
changes, 215 passing SF4 tests, the one unavailable-executable skip, and the
limits of this handoff's verification.

| Packet | Deliverable | Dependencies | Suggested execution |
|---|---|---|---|
| [PA-01A](01A_PHYSICAL_DOMAIN_FIX.md) | Admissible assembly witnesses and continued states | Reviewed base | Ordinary coding model; focused review of angular semantics |
| [PA-01B](01B_DIRECTED_LOOP_FIX.md) | Reject incompatible directed loop inputs | Reviewed base | Ordinary coding model |
| [PA-02A](02A_PLANAR_PARAMETER_ATLAS.md) | Exact normalized planar atlas and oracle | PA-01A/B integrated for shared baseline | Cursor with ordinary model; one mathematical review |
| [PA-02B](02B_COUPLED_PLANAR_FIGURES.md) | Coupled arm, workspace, atlas; three separate export/interaction sessions | PA-02A | Cursor with ordinary model; visual iteration |
| [PA-03A](03A_UURU_DESCRIPTOR_CONTRACT.md) | Restricted UURU descriptor and output contract | PA-01A/B; planar conventions | Strong reasoning model, bounded design/review session |
| [PA-03B](03B_UURU_GENERATED_DATASET.md) | Source-generated dataset with resumable solves | PA-03A | Ordinary implementation; strong review of component/evidence handling |
| [PA-04](04_NEIGHBOR_ASSISTED_CONTINUATION.md) | Retrieval-assisted solver benchmark. [Pass 1 complete](PA_04_CLOSEOUT.md). | PA-03B pilot | Strong algorithm review; Cursor or Codex for resumable recovery work |
| [PA-05](05_PREDICTIVE_BEHAVIOR_EVALUATION.md) | Calibrated, abstaining empirical behavior predictor | PA-03B; PA-04 evidence ledger | Ordinary fitting; strong validation and claim review |

PA-02B and PA-03A may proceed in parallel once their prerequisites are met.
PA-01A and PA-01B touch different files and can be reviewed separately. The
mathematical note fixes the planar contract so PA-02A does not need an open-ended
derivation session.

## Scope for this program

Research fixtures use ideal unrestricted joints. Enforcing declared physical
limits in the solver is a correctness repair for other supplied inputs; it does
not add a joint-limit parameter sweep to this program.

Start spatial work with actual source-generated UURU geometries and the 5R
pointing task. Standalone records remain `mechanism_explorer_only` and
`accepted_for_reconstruction=false`. Unresolved source component identities stay
unresolved. A successful local child solve is not evidence that all of a parent's
pointing sphere has been covered.

This experimental queue does not accept SF4-10, change the existing SF4 release
gates, reopen H13I, or replace H12/H13 evidence. Any later parent reconstruction
claim must satisfy the existing R3A/R3C coverage and compatibility gates.

## One small task per conversation

Copy this prompt into Cursor or Codex and replace the packet name:

```text
Implement only docs/methods/parameter_atlas/02A_PLANAR_PARAMETER_ATLAS.md.
Read that packet and its listed minimum context first. Inspect the current branch
and existing implementation before editing. Apply the stated contract, reuse the
packet's listed authoritative code and oracles, and keep changes within its scope.
The user has authorized this work; proceed through implementation and its focused
validation without asking for routine confirmation. Preserve historical results,
configs, and evidence claims. If a scientific prerequisite is missing, finish the
independent work and record a concrete blocker instead of inventing an answer.
Return changed files, validation, any unresolved issue, and the next packet.
Do not start the next packet automatically.
```

Use the same prompt for either tool. If a patch is already present, inspect and
validate it; do not implement it again. Keep each task's final handoff short
enough to serve as the next session's context.

## Using the remaining Codex budget

Tool choice and reasoning strength are separate decisions. Cursor can run a
strong model for a difficult contract review; Codex can run a routine patch.
Choose by the task, not by the editor name. No packet depends on a particular
commercial model name or subscription allowance.

Use ordinary coding models for explicit predicates, schema plumbing, plots,
CLI/checkpoint wiring, and prescribed tests. Spend stronger reasoning on:

1. whether two spatial descriptors represent the same physical mechanism and
   output task;
2. whether neighboring solutions remain on an identified branch/component;
3. whether a dataset split, metric, or certificate supports the stated claim;
4. singular continuation, missing-component diagnosis, and any proposed theorem.

Reserve longer Codex sessions for PA-03B/04 cases that actually require repeated
inspect–repair–rerun cycles. A deterministic solver or renderer need not keep an
LLM active while it runs. First build a resumable command, run a bounded batch,
then bring its compact failure report to the model. Do not spend reasoning
tokens polling a healthy numerical job.

## Long-run contract

The following CLI is a **target interface for PA-03B/04**, not a command that this
planning handoff claims already exists:

```bash
python -m grashof_workspace.parameter_atlas run --manifest MANIFEST --pilot --resume
python -m grashof_workspace.parameter_atlas status --run RUN_DIRECTORY
python -m grashof_workspace.parameter_atlas summarize --run RUN_DIRECTORY
```

Reuse the identity and atomic-checkpoint patterns in
`spatial_fourbar_solver/pilot_checkpoint.py`. Do not duplicate the entire pilot
engine. Every case records input/geometry hash, code and config hashes, split,
random seed, solver settings, output-map version, component scope, termination,
evidence level, and measured cost. Resume refuses stale identities; completed
matching cases are not recomputed. Interruption leaves a readable partial run.

Begin with a pilot of at most eight cases. Calibrate a declared per-case budget
on that pilot before expanding. Until replaced by a recorded pilot decision,
use one worker and 120 seconds per case. A timeout is `unresolved_budget`, not
`infeasible`. Increase a budget only for a specific diagnosed cause and preserve
the earlier attempt. Larger campaigns use bounded batches and a compact status
file; they do not silently exhaust every geometry in the repository.

The planned queue is [PA_WORK_QUEUE.json](PA_WORK_QUEUE.json). It is a dependency
manifest, not an implemented autonomous scheduler. Its statuses describe these
deliverables, not scientific acceptance of a mechanism family.

## Small handoff record

At each task boundary write a short receipt under the new task's output folder:

```text
task / branch / commit or patch hash
implemented files and public behavior
commands actually run and results
remaining blocker or evidence limitation
artifacts and identity hashes
next packet and smallest useful context set
```

For code, use one coherent commit per packet when practical. For experiments,
use new `outputs/parameter_atlas/<run_id>/` paths and retain the run manifest.
Do not overwrite historical reports to make a current run look accepted.
