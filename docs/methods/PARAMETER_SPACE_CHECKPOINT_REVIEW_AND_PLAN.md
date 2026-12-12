# Parameter-space checkpoint: implementation review and next plan

This records the review at the supplied archive revision. The
[current PA checkpoint](parameter_atlas/PA_CURRENT_CHECKPOINT.md) records
subsequent integration, validation and the status of the two findings.

**Checkpoint date:** December 11, 2026.
**Project:** Characterization of Manipulator Workspaces.
**Current action:** preserve context, close two software defects, and establish the planar/spatial analytical bridge. **No new research execution is allocated by this document.**

## 1. Current context in one page

The project now has an exact planar control, two qualified nominated numerical UURU traces, a completed four-job reciprocal state-transfer experiment, and an analytical parameter-region interpretation for the deliberately structured 5R positive-control family. These are different kinds of evidence. They should remain separately identified in the software, figures and paper.

The PA04 comparison demonstrated one numerical anchor encounter and one direct fallback. Neither assisted attempt was faster than its direct baseline. That is a completed development result for the tested policy. The next useful work is a small closeout and interpretation pass, not an expanded benchmark.

The clean analytical boundary is promising because it explains these controls with a transparent geometric model. Its scope is the unrestricted shoulder-U/elbow-R/wrist-U family and the declared pointing task. It does not establish a generic spatial Grashof condition, source-component completeness or successful workspace reconstruction. The [planar/spatial bridge](../theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md) states the geometry and quantifiers; the [research progression](../research/PROGRESSION_TO_PARAMETER_SPACE.md) explains how this checkpoint emerged.

Keep these statements visible:

| Item | Present disposition |
|---|---|
| Planar reference | Exact control with designated-link and task conventions |
| PA03B controls | Two nominated returned numerical traces qualified at three resolutions |
| PA04 | Four-job development comparison complete; no demonstrated acceleration |
| Analytical spatial region | Exact reachability control for a specified special family, across admissible assemblies |
| Source-component correspondence | `UNRESOLVED_SOURCE_COMPONENT` |
| Reconstruction acceptance | `accepted_for_reconstruction=false` |
| L5 / L6 | `parent_incomplete` / `scaffold_only` |
| H13H / H13I | Documented stop / existing prerequisite unmet |
| Research accounting | **22 charges already recorded; zero additional jobs authorized here** |

The canonical [scientific status](../CURRENT_STATUS.md) and [roadmap](../ROADMAP.md) retain their authority. This checkpoint records a review and proposes bounded implementation work; it does not release their scientific gates.

## 2. Which implementation was reviewed

The latest available PA04 evidence is the supplied archive `PA04_REVIEW_1a5a816_20261210.zip`, SHA-256 `a7b071fae270b307179ac93d3d0d9a16be4e5b1c82e7c829fbcda387b27838b0`.

The experiment identifies executed commit `1a5a81637db8a2cacc840f5524111052ab847280`. The export also records documentation follow-up `602aebf7d99a0ea38c1222adeb092df4a9f91799` and watchdog follow-up `550e3ae1ef5cd915819126cc32c3efe803689965`. The export contains source and receipts but no Git database. A reviewed export is not evidence that its commits are already integrated into a remote branch.

At this checkpoint, GitHub `main` is `b164dca9ab7687949eb4853943f681361a956f59`, the H13H merge checkpoint. The PA04 branch history is not available there. Consequently, absent PA paths below are written as code references, not misleading links into `main`. Recover the real branch before preparing a code-integration PR.

This review freshly reproduced two defects using recorded capsules and a minimal reporting fixture. It did not run correction or continuation jobs, repeat the whole test suite, or modify frozen evidence. The prior independent review reported 70 focused tests passing, Ruff passing, archive identity verification and independent saved-sample checks. Those remain prior validation evidence, not newly executed results.

## 3. Review findings

### PA04-R1 — P2: valid archived capsules fail portable admission

**Location:** `src/grashof_workspace/parameter_atlas/uuru_warm_start.py`, `Case.from_capsule()` and `_admit_anchor()`; regenerated-geometry equality at line 168 of the reviewed export.

The loader verifies the exact hashes of stored source and standalone geometry, then regenerates attachment transforms and requires their new serialized hash to equal the archived geometry hash. The second comparison confuses byte identity with numerical equivalence after recomputation.

Fresh read-only reproduction gave:

| Capsule | Stored hashes | Fast/body/source admission | Recomputed difference | Result |
|---|---|---|---|---|
| `uru-0.68-0.14-0` | Pass | Pass | 30 numeric fields; maximum `2.3592e-16` | Rejected |
| `uru-0.98-0.24-0` | Pass | Pass | 28 numeric fields; maximum `2.2204e-16` | Rejected |

Both fail with `Standalone geometry does not match the nominated source anchor`. This prevents portable replay of the Mac-produced capsules in the Linux review environment. It does not invalidate the original recorded producer-environment jobs. See the [fresh portability evidence](../research/evidence/parameter_space_checkpoint/capsule-portability-recheck.json).

The repair must preserve exact stored-payload hashes. A separate regeneration check should require exact discrete geometry semantics and explicitly bounded numerical agreement in the same nominated frames. Closure alone cannot certify that the right source, anchor, roles and output map were supplied.

### PA04-R2 — P2: timed-out progress can populate accepted scores

**Location:** `src/grashof_workspace/parameter_atlas/uuru_pa04_run.py::_report()`, outcome selection at line 289 and comparison fields at lines 309–310 of the reviewed export.

The report takes a final outcome or falls back to worker progress, then populates winding and reference agreement without requiring successful timed completion. A fresh minimal fixture again returned:

```json
{
  "status": "time_budget_exhausted",
  "aligned_a_winding": -1,
  "agrees_with_reference": true
}
```

The worker and outer watchdog can correctly reject an over-budget attempt while the reporting layer still gives it accepted comparison values. An incomplete result may remain diagnostically useful; it must not count as a completed timed answer. See the [fresh timeout evidence](../research/evidence/parameter_space_checkpoint/timeout-reporting-recheck.json).

All four actual receipts have `returned_numerical` status. Their historical outcomes are unaffected. No additional material correctness defect was found in this focused inspection of admission, donor binding, deadlines, anchor correspondence, receipts and reporting. This is not a whole-repository audit.

The mathematical review separately records an
[oracle boundary-label edge case](../theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md#boundary-label-edge-case-outside-the-displayed-domain).
Outside the plotted domain, one equality can currently produce `BOUNDARY` even
when another completeness constraint is substantially violated. It still returns
`complete=false`. Settle whether that enum means any constraint equality or
the boundary of the full-pointing region before expanding the oracle's domain;
it does not alter the two controls or the two PA04 repairs above.

## 4. What the completed experiment tells us

| Target | Direct seconds | Assisted seconds | Assisted disposition |
|---|---:|---:|---|
| `uru-0.68-0.14-0` | 4.425878 | 8.140488 | Returned provisional cycle without accepted anchor encounter; direct fallback |
| `uru-0.98-0.24-0` | 7.428900 | 7.550686 | Numerical anchor encounter; no fallback |

The first method repeated most of the continuation work after an unmatched candidate. The second traced 526 accepted steps per ray under either method. These source-generated targets already possess admitted assembly witnesses, so moving a nearby state onto a target does not remove a difficult initial assembly search. A successful transfer can still require the full cycle.

Two counterbalanced development pairs do not establish a general performance distribution. They establish no acceleration for this policy on these controls. They do not reject nearest-neighbor behavior prediction, parameter continuation or the broader parameter-atlas idea.

The accepted encounter was localized between saved samples 74 and 75. Segment localization, periodic lifts, tangent checks and independent closure/source checks matter. A closest-point threshold is not an equivalent replacement. Likewise, the separated saved candidate path does not prove that two complete continuous components are disconnected.

The physical-proximity analysis is an offline diagnosis using retained candidate and direct paths. A future online method cannot silently use the target's completed direct trace while claiming to avoid its cost. Preserve the provisional traces, the fallback and the negative timing result as informative history.

## 5. Implementation sequence and execution contract

### Draft-PR CI follow-up

[Draft PR 24](https://github.com/mfbailey91/Back-to-Grashof---Workspaces/pull/24)
is open from the documentation branch. At its first commit `a152742`,
[GitHub CI](https://github.com/mfbailey91/Back-to-Grashof---Workspaces/actions/runs/48864280072)
stopped at Ruff on five findings in files unchanged from the main base.
The [baseline evidence](../research/evidence/parameter_space_checkpoint/ci-baseline.json)
records identical file blob identities at base and head. Mypy and the automated
tests were skipped after that failure; the new renderer's local Ruff check and
all local Markdown links passed.

| File | Existing lint finding |
| --- | --- |
| `scripts/write_h13h4_convergence_study.py` | I001 import formatting |
| `scripts/write_h13h5_five_probe_validation.py` | ISC004 implicit string concatenation in a collection |
| `scripts/write_h13h6_documented_stop.py` | ISC004 implicit string concatenation in a collection |
| `spatial_experiments/l5_reconstruction/source_control.py` | SIM102 nested condition |
| `spatial_experiments/l5_reconstruction/source_diagnostics.py` | SIM102 nested condition |

Before merging this checkpoint, use a small separate maintenance commit to
resolve those five findings. An ordinary coding model can preserve concatenated
string contents and short-circuit condition behavior, run Ruff and the required
CI gates, and return a diff limited to those sites. Do not rewrite recorded
receipts, change thresholds, or treat this lint repair as a research rerun.
This checkpoint leaves those files unchanged so the inherited blocker is
explicit and the history remains intact.

### PA implementation tasks

Run one numbered task per reviewable commit or session. Tasks 1–4 consume **zero new research correction/continuation jobs**. Task 5 produces a proposal only. Unit fixtures, loading saved records and analytical evaluations do not authorize a new research campaign. Do not execute an existing `run` or `freeze` command merely because a CLI exposes it.

Before each task, identify the real branch and commit, inspect its diff and read local instructions. If the current checkout differs from the reviewed export, reconcile the finding against that checkout and record the difference. Preserve unrelated work and all archived receipts. Stop on missing source history, contradictory evidence or a required scientific assumption that remains unresolved.

Bring this documentation checkpoint into the actual PA branch before executing
these prompts, preserving its Git history. The documentation branch is based on
main and does not itself contain the PA solver modules being repaired.

There is no verified current quota reading in this document. Use the previously requested small budget envelope where the coding tool exposes a reliable shared balance: aim for roughly 10–15 percentage points and preserve the 25% reserve, accounting for other running work. Do not invent quota measurements. Keep model activity bounded; deterministic scripts need checkpointing, not a continuously thinking agent.

### Task 1 — Separate stored identity from regenerated geometry agreement

**Model:** strong reasoning for one bounded comparison-contract review; ordinary capable implementation thereafter. **Execution budget:** zero research jobs; focused fixtures only.

Keep stored source/geometry hashes exact. In the regenerated comparison, preserve exact architecture, body/joint ordering and connectivity, ground, nominated joint, coordinate ordering/scopes/periodicity, designated axes/signs, output and coordinate-map conventions, units and provenance. Compare translations in the declared archived reference scale, and check reference dimensions separately so normalization cannot conceal a scale change. Use an explicit stable rotation-distance or matrix-distance bound. No arbitrary gauge changes are admitted by this repair.

Record and justify the regeneration tolerance from numerical roundoff and the geometry contract. Do not reuse an unspecified `allclose` default, rewrite stored hashes or relax closure/return tolerances.

**Acceptance gate:** both archived capsules load; changed attachment frames, ground/axis roles, coordinate map or source anchor reject; stored-byte tampering still rejects; existing valid same-runtime cases retain their behavior. The shipped saved-sample audit can reach its normal checks without a new solve.

**Copy-paste task:**

```text
Implement checkpoint Task 1, PA04-R1, in the actual PA branch. Read
docs/methods/PARAMETER_SPACE_CHECKPOINT_REVIEW_AND_PLAN.md first and record
the branch/head. Keep archived payload hashes exact. Replace only the
regenerated source-to-standalone hash equality with a named semantic
comparison: exact discrete roles/order/maps and explicit bounded numeric
agreement in the nominated frames. Verify reference scale separately.
Add archived-capsule roundoff and material-frame/role/anchor rejection
fixtures. Preserve all closure thresholds, frozen producer bytes and
receipts. Run focused fixtures and saved-record admission/replay only;
launch no research solve. Return changed files, chosen tolerance rationale,
validation and remaining limitations. Stop before Task 2.
```

### Task 2 — Gate accepted timed scores on completed validated evidence

**Model:** ordinary capable coding; focused review of result semantics. **Execution budget:** zero research jobs; synthetic report fixtures.

Require a successful receipt disposition and completed validated final evidence before populating accepted winding/agreement. Retain partial outcomes in diagnostics. Timeout, interruption, memory exhaustion, producer mismatch and invalid target must leave accepted comparison fields null. Do not infer success from a progress phase named `complete` or from the presence of a winding alone.

**Acceptance gate:** the reproduced timeout has null accepted fields and retained partial diagnostics; successful final evidence still scores; the four historical successful rows retain their values; denominator/report summaries distinguish attempted, completed and scored cases.

**Copy-paste task:**

```text
Implement checkpoint Task 2, PA04-R2, after reviewing the Task 1 commit.
Gate uuru_pa04_run._report accepted winding/agreement on successful receipt
status plus completed validated final evidence. Preserve progress-only
results under explicit diagnostic fields. Add minimal fixtures for timeout
after result computation, interruption/producer failure, missing final
evidence and successful completion. Audit the four saved successful rows
without launching workers. Do not rewrite historical receipts or rerun the
experiment. Return schema effects, focused validation and a before/after
report comparison. Stop before Task 3.
```

### Task 3 — Package the evidence and restore current-context entry points

**Model:** ordinary capable coding/writing. **Execution budget:** zero research jobs; deterministic packaging and saved-data analysis.

Include the physical-proximity script and JSON named by the previous handoff. Record its mixed metric—maximum normalized translation, body rotation and U-cross rotation—without labeling it metres. Keep discrete sample separation distinct from continuous component separation. Any saved-prefix diagnostic is retrospective and descriptive, not a validated new rejection rule or speed estimate.

Refresh the PA packet index, queue summary, roadmap and current PA status so they point to the completed reciprocal result and this checkpoint. Older preflights legitimately describe earlier states; add superseded-by pointers instead of rewriting their history. Distinguish implemented software, verified evidence and queued work. Include hashes and reproduction commands in the next export.

**Acceptance gate:** a reader can locate the current question, last result, two open defects and next action from one entry page. Every advertised artifact is present, internal links resolve and recorded charges remain 22. Historical receipts and scientific dispositions are unchanged.

**Copy-paste task:**

```text
Implement checkpoint Task 3 on the actual PA branch after Tasks 1 and 2.
Package the physical-proximity script and its saved-data output, preserving
metric units and sample-only interpretation. Update present-tense PA entry
points to show completed PA04 development evidence with no demonstrated
acceleration, and link the progression/bridge/checkpoint documents. Mark
older preflights historical with forward pointers; preserve their contents
and all receipts. Reconcile the queue summary with individual task states.
Check links, artifact presence, hashes and the unchanged 22-charge ledger.
No research execution or inferred online speed benefit. Return a compact
context card and packaging receipt. Stop before Task 4.
```

### Task 4 — Integrate the analytical bridge with the existing PA views

**Model:** strong reasoning for the mathematical review; ordinary implementation for data and plots. **Execution budget:** zero research jobs; analytical evaluation and existing saved traces.

Use the [bridge derivation](../theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md) as the contract. Explain the common wrist condition and the different output spaces: planar $S^1$, structured spatial $S^2$. State whether a panel fixes target position or fixes source joint witness while geometry changes the target. Keep full-parent pointing, fixed-lambda circle feasibility and observed component behavior separately labeled.

This checkpoint already includes the analytical three-panel figure, its
reproducible script, and numerical provenance. The remaining task is to integrate
that material with the actual PA branch, existing retained views, and saved
trace overlays. Reuse the completed derivation and figure instead of restarting
the representation workshop.

Retain the chosen planar four-normalized-radii and square-bipyramid representations. Add a companion view using the same geometric argument as the spatial parameter plot. Include equality and inner-hole boundaries where relevant; do not display only the convenient outer boundary as a universal rule. Overlay analytical fixed-lambda intervals against actual saved samples without interpolating invented accepted poses. Label the virtual ground and designated observable.

**Acceptance gate:** figure data are reproducible from stated equations; threshold sides, equality and a case where a full section fails to imply full $S^2$ are checked analytically; source-family and component qualifications survive every caption. The two saved controls remain identifiable and their analytical labels are not presented as solver-derived completeness.

**Copy-paste task:**

```text
Implement checkpoint Task 4 after the evidence closeout. Read the bridge
derivation and preserve its family, query and across-assembly assumptions.
Integrate the checkpoint's existing paired analytical figure, adding already
saved trace overlays where useful. Retain the existing four-radii and
square-bipyramid views. Separate full-parent coverage, fixed-lambda section
coverage and nominated trace winding; declare fixed-target versus moving-
target slices. Include relevant inner/equality boundaries and reproducible
figure data/captions. Check boundary examples and inspect exports visually.
Do not call continuation or correction, alter receipts, infer global
components or release reconstruction gates. Return figures, source/data,
validation and unresolved mathematical questions. Stop before Task 5.
```

### Task 5 — Propose a bounded direct parameter study; do not run it

**Model:** strong reasoning for design and claims; ordinary formatting. **Execution budget:** proposal only, zero jobs.

Start with the demonstrated generated subset. Separate the full-pointing boundary from any fixed-lambda section boundary. Propose small transects on both sides with explicit target-generation rules, source-parent grouping, numerical thresholds, observables, reference status, per-attempt caps, timeout treatment and an immutable ledger. Reserve distinct cases for any later validation of a policy learned from current traces. Explain what direct solves would add beyond the analytical oracle.

**Acceptance gate:** the proposal answers one falsifiable question, names the evidence it could produce and includes stop conditions. It does not silently authorize itself, expand to the full 96-input corpus, launch PA04 Pass 2 or PA05, or unblock H13I/L6.

**Copy-paste task:**

```text
Draft checkpoint Task 5 as a proposal only. Design a small direct parameter
transect study within the source-generated family. Separate parent and
fixed-lambda boundaries, specify the target rule and parent-group splits,
and distinguish analytical truth from numerical component observations.
Specify candidate count, caps, ledger, timeout/unknown handling, independent
checks and stop criteria. State exactly what new evidence the proposed
solves would add and how later held-out validation avoids two-case tuning.
Do not freeze an allocation, dispatch workers or run any research solve.
Return the concrete design and the remaining decision before execution.
```

## 6. PR checkpoint and the durable research strands

A draft documentation PR from current `main` is appropriate now: it preserves the history, derivation and plan while explicitly identifying the separate PA archive. Do not imply that the PA implementation has already landed. There is no need to reorganize or erase the exploratory package to make this checkpoint useful.

For subsequent code integration, recover and push the actual unpublished PA branch history, inspect its merge base and compare it with current `main`. An exported snapshot is not a substitute for Git ancestry. Avoid a bulk overwrite. Use independently reviewable commits or PRs for input-contract repairs, the exact planar package, the spatial evidence/harness closeout, and analytical figure integration. The full harness should not merge while R1/R2 remain open.

The conceptual trunks are: **exact planar reference**, **trustworthy mechanism contracts and numerical evidence**, **generated spatial atlas experiments**, **parent reconstruction/coverage**, and **analytical controls with research interpretation**. They share code and evidence; they need not become five permanent branches. Parent reconstruction retains its existing blockers while the other strands make bounded progress.

A software PR can preserve a negative or unresolved scientific result. Its acceptance requires reproducibility, accurate semantics and clear scope. It does not require a positive speedup, a complete spatial theorem or promotion of L5. Keep merge decisions and scientific claim decisions explicit, then choose the next experiment from the evidence actually obtained.
