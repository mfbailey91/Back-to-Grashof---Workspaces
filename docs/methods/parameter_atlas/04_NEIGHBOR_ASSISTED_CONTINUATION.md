# PA-04 — Benchmark neighbors as solver assistance

**Pass 1 complete.** The [closeout](PA_04_CLOSEOUT.md) records the reciprocal
comparison, offline diagnostics, and review fixes. Neither assisted control
ran faster. Pass 2 remains optional and staged. The proposed
[direct transect](PA_04_DIRECT_TRANSECT_PROPOSAL.md) awaits its own authorization.

**Execution:** Strong model for algorithm/controls and difficult continuation
diagnosis; ordinary model for retrieval and benchmark plumbing. This is the best
candidate for a longer resumable Codex task after the contracts are fixed.
**Depends on:** PA-03B pilot and identity/evidence checks.

**Status:** The four-job [reciprocal development comparison](PA_04_RECIPROCAL_RECEIPT.md)
completed on the two trained controls. It yielded one numerical anchor
encounter and one fallback. Broader performance evidence and Pass 2 remain
open.

## Minimum context

- PA-03A descriptor/output contract and PA-03B manifests.
- `spatial_fourbar_solver/continuation.py`, `constraints.py`, `behavior.py`, and `pilot_checkpoint.py`.
- [Derivative policy](../JACOBIAN_AND_DERIVATIVE_POLICY.md) and the exact planar atlas as a control.

Module paths are under `src/grashof_workspace/`.

## Question

Does retrieving nearby **compatible** solved mechanisms reduce the cost of
obtaining independently verified solutions of a new mechanism, without hiding
failures or inventing component correspondence?

## Implement in two small passes

**Pass 1: direct warm starts.** Partition by ordered architecture, ground/axis
roles, output convention and domain. Retrieve neighbors using the PA-03A metric.
Transport candidate coordinates only through an explicit coordinate map, correct
them on the target geometry, independently check closure, then continue. Always
retain a direct target-solve fallback. Neighbor labels are hints, not target truth.

**Pass 2: parameter continuation, only if useful.** If a valid intermediate
geometry path can be constructed, continue a solution from neighbor geometry to
target with correction and adaptive steps. Interpolating raw descriptor entries
need not preserve physical U axes, rigid frames, or the source-generated family.
Validate every intermediate geometry and its output map, or fall back. Singular
events, branch switches and lost tracks remain explicit.

Do not run Pass 2 merely because it is more sophisticated. Proceed when the
warm-start benchmark exposes a specific recoverable failure or cost bottleneck.

## Fair comparison

Compare on the same frozen target set and hardware/settings:

- direct solve from scratch;
- retrieved warm starts plus fallback;
- parameter continuation plus fallback, if implemented.

Include retrieval/index build cost and amortization assumptions, residual/Jacobian
evaluations, wall time, number of attempted starts, resolution rate, and failure
types. Report medians and tail costs alongside every-case accounting. Compare
equal total budgets or present the budget/accuracy tradeoff explicitly.

Score agreement only on observables with reference evidence. A direct numerical
solve is not automatically complete ground truth. Label known component witnesses
separately from component-completeness claims. Neighbor assistance must not cause
an unexplored component to disappear from the denominator.

Stress controls: representation seams, nearby but different role assignments,
transition/singular neighborhoods, far-out queries, missing neighbors, and no
usable transferred seed. Keep tuning targets disjoint from evaluation parents.

## Acceptance checks

- Every accepted target witness passes target-geometry and independent closure
  checks; labels are never copied from the retrieved neighbor.
- Failed transfer triggers honest fallback or unresolved status. A successful
  trace on one component does not establish whole-mechanism completeness.
- The planar control recovers exact labels away from boundaries and exposes
  expected ambiguity near them.
- Run identity, bounded budgets, interruption/resume and all-case accounting work.
- Publish the actual speed/resolution result, including a negative result. There
  is no required speedup number to encourage threshold tuning.

## Long-run handoff

Write one compact failure report per bounded batch. Group failures by concrete
cause: invalid geometry path, failed projection, singularity, exhausted budget,
component ambiguity, or output inconsistency. Escalate one class at a time.
Stage geometry/config/logs plus a minimal reproducer for a strong-model session.
Do not keep the model active merely to wait on the solver.

## Copy-paste tasks: launch Pass 2 separately when justified

```text
Implement PA-04 Pass 1 first. Use compatible nearest neighbors only to propose
target-geometry seeds, correct and independently verify them, and keep a direct
fallback. Benchmark equal budgets with honest unresolved/component accounting.
Checkpoint every target. Report the measured result and a concrete recommendation
about whether parameter continuation addresses a remaining bottleneck. Stop after
Pass 1; do not tune to a promised speedup.
```

```text
Implement PA-04 Pass 2 using the bottleneck and valid-path contract recorded in the
Pass 1 receipt. Preserve valid intermediate geometry, output maps, branch events,
independent target validation and direct fallback. Checkpoint every target and
compare against the frozen Pass 1 baseline. Report actual utility and unresolved
cases, including a negative result if parameter continuation does not help.
```
