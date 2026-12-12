# PA-01A — Enforce physical domains at witness admission

**Execution:** Ordinary coding model in Cursor or Codex; narrowly review angular
representation and boundary cases. **Deliverable:** corrective patch, supplied
with this handoff. This task does not study constrained workspaces.

## Minimum context

- `src/grashof_workspace/spatial_fourbar_solver/models.py`: coordinate and interval semantics.
- `src/grashof_workspace/spatial_fourbar_solver/continuation.py`: seed correction, point admission, physical-limit events.
- `src/grashof_workspace/spatial_fourbar_solver/backends/scipy_discovery.py`: witness validation and domain ledger.
- `tests/spatial_fourbar_solver/test_continuation.py` and `test_global_accounting.py`.

## Reproduce the defect

Take the planted UURU geometry. Replace the first coordinate's declaration with
`periodic=False` and physical interval `[1, 2]`. The zero-angle planted assembly
still satisfies the closure equations, but violates the declared interval.
Before the repair, seed correction accepts it, continuation can leave it accepted,
and the Sobol discovery path can report it as a feasible witness. Closure alone
is insufficient for physical witness admission.

## Implementation contract

1. Add a shared, finite, dimension-checked physical-domain helper. Check limits
   using a documented numerical tolerance. Report the offending coordinate;
   avoid silently clipping a large violation into feasibility.
2. At a seed boundary, an explicitly periodic coordinate may select an equivalent
   admissible `2*pi` lift. A nonperiodic coordinate must retain its supplied lift.
   A limited interval with no admissible equivalent rejects the seed.
3. Recheck after numerical projection and before accepting a discovery witness.
   A projected closure solution outside the domain is still inadmissible.
4. Once continuation has chosen a physical lift, preserve it. Do not jump across
   a physical stop by rewrapping each new point. Validate accepted steps and
   localized returns. Use the existing limit-event machinery for an admissible
   boundary termination; fail conservatively if boundary localization fails.
5. Discovery checks candidates against the declared physical intervals, and its
   domain ledger records those intervals. Existing reduced searches may still
   use principal angular charts; record that constrained search and additional
   nonperiodic lifts are not covered. An incomplete or unsuccessful search stays
   unresolved; filtering every candidate must not produce an empty certificate.
6. Preserve existing unrestricted defaults and provenance. Do not add limit
   dimensions to the planned research corpus or modify old results/configs.

The supplied patch preserves an already-admissible lift and permits a periodic
shift only when its declared period agrees with `2*pi`. Seed correction and
continuation use `event_localization_tolerance` (default `1e-8`); discovery
admission uses zero tolerance. These are explicit current semantics, not a new
constrained optimizer. Record any later tolerance change separately.

## Owned files

`physical_domain.py` (new shared helper), `continuation.py`,
`backends/scipy_discovery.py`, and
`tests/spatial_fourbar_solver/test_physical_domain_contract.py`.

## Acceptance checks

- The reproduced nonperiodic zero seed is rejected before it can be a witness.
- Projection cannot turn an out-of-domain solution into an accepted witness.
- An in-range solution remains accepted, including a valid boundary within the
  declared tolerance.
- Periodic limited coordinates admit a valid equivalent lift; nonperiodic ones
  do not. A continuation lift cannot jump to another winding to evade a stop.
- Discovery admits only domain-valid independently checked witnesses, reports
  its supplied bounds, and leaves unsuccessful limited searches unresolved.
- Existing unrestricted continuation and global-accounting tests still pass.

```bash
PYTHONPATH=src python -m pytest \
  tests/spatial_fourbar_solver/test_physical_domain_contract.py \
  tests/spatial_fourbar_solver/test_continuation.py \
  tests/spatial_fourbar_solver/test_global_accounting.py
```

## Copy-paste task

```text
Apply or review PA-01A in docs/methods/parameter_atlas/01A_PHYSICAL_DOMAIN_FIX.md.
If the supplied physical-domain patch is already present, validate it instead of
rewriting it. Keep scope to witness/continuation admission and honest search-domain
reporting. Use the reproduced UURU violation and independent closure checks.
Return the patch, focused test results, and any remaining limit-semantic risk.
```
