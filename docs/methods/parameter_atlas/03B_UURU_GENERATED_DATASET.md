# PA-03B — Generate and solve a restricted UURU dataset

**Execution:** Ordinary implementation model; strong review of identity/evidence
logic. Cursor is sufficient for the initial code. Codex is useful for later
repeated numerical diagnosis if needed. **Depends on:** PA-03A.

**Status:** The eight-slot PA-03B-1 [development pilot and local review](PA_REVIEW_AND_PILOT_RECEIPT.md)
are complete. The bounded PA-03B-2
[reference qualification run](PA_03B_REFERENCE_QUALIFICATION_RECEIPT.md)
retained both controls as insufficient evidence for signed axis-A winding.
[Resume and saved-return replay](PA_03B_REFERENCE_REPLAY_RECEIPT.md) are
complete. Replay confirmed the fast closure rejections behind the
coarse second-turn return and the finest unresolved return.
Corpus expansion remains gated.

The [overnight preflight](PA_OVERNIGHT_PREFLIGHT.md) verified corrected return
localization from saved brackets. The [six fresh confirmations](PA_03B_CONFIRMED_CONTROLS.md)
qualified two nominated numerical traces. Broader corpus coverage and source
completeness remain open.

## Minimum context

- PA-03A contract and invariance fixtures.
- `src/grashof_workspace/spatial_experiments/l5_behavior_atlas/exporter.py` and `parent_campaign.py`.
- `src/grashof_workspace/spatial_fourbar_solver/source_uuru.py`, `continuation.py`, `behavior.py`, `pilot_checkpoint.py`.
- [Execution guide](README.md), especially the long-run contract.

## Implementation scope

Generate from the manipulator first: select a parent geometry, target position,
and valid leaf parameter; export a reconstructible mechanism; verify the round
trip; then solve that standalone specimen. Preserve the generation failures as
records. A failure to construct a valid child is not a non-Grashof-like class.

Use new files in `parameter_atlas/` for the manifest, dataset adapter and narrow
CLI. Reuse the solver and checkpoint infrastructure. Avoid rebuilding the blocked
parent reconstruction program or silently borrowing unverified component IDs.

Implement the target `run/status/summarize` interface in the execution guide.
Atomic per-case checkpoints must survive cancellation. A run identity includes
the full input geometry, output convention, solver/config/code versions and split.
Resume refuses a stale identity and retains failed/partial attempts.

Start with at most eight development specimens and unrestricted joints. Include
planted/adapted positive controls plus difficult near-transition cases where the
generation domain supports them. Independently verify closure of every admitted
witness. Record discovery/continuation termination, physical-domain admission,
independent residual, observable samples, component scope and unresolved regions.

Use the PA-03A split groups before expansion. Symmetry copies and different leaves
of a parent belong to the same group. Freeze new evaluation inputs independently;
do not consume the existing 384 SF4 held-out specimens for repeated tuning.

## Sampling policy

First cover the generated subset with a reproducible low-discrepancy or structured
development sample. Then prioritize disagreements, observable changes and solver
failures for additional development samples. Keep adaptive sampling metadata so
the resulting bank is not mistaken for a uniform probability sample.

Do not start with a Cartesian grid in every attachment/angle dimension. Numerical
rank or local dimension estimates may describe the sampled generated subset; they
are diagnostics, not proof that all reachable descriptors lie on a globally smooth
manifold of that dimension.

## Acceptance checks

- Every solved record reconstructs its geometry and identifies its source parent,
  task and leaf parameter. Unresolved source component IDs are preserved.
- Direct and independent closure agree for admitted witnesses; input-contract
  rejections are recorded before solving.
- Deliberately interrupt a small run; resume skips matching completed cases, does
  not lose partial records, and refuses changed geometry/config/code identity.
- The summary counts all attempted cases, unresolved cases and generation errors.
  No discarded record quietly improves the reported resolved fraction.
- All records remain `mechanism_explorer_only` and not accepted for reconstruction.
- Provide pilot timings and a justified next batch size before expanding. The
  software can be complete even if the pilot exposes a scientific blocker.

## Copy-paste task

```text
Implement PA-03B using the accepted PA-03A schema. Build the source-generated UURU
dataset adapter and resumable run/status/summarize commands. Reuse existing solver
and checkpoint machinery. Run only the bounded development pilot, verify closure
independently, and report every unresolved case. Demonstrate interrupt/resume and
stale-identity refusal. Preserve historical evidence and held-out tuning boundaries.
```
