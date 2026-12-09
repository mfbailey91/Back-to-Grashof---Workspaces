# PA-01B — Reject directed loops the fast solver cannot interpret

**Execution:** Ordinary coding model in Cursor or Codex.
**Deliverable:** corrective patch, supplied with this handoff.

## Minimum context

- `src/grashof_workspace/spatial_fourbar_solver/models.py`: geometry validation.
- `src/grashof_workspace/spatial_fourbar_solver/constraints.py`: ordered loop product.
- `src/grashof_workspace/spatial_fourbar_solver/geometry.py`: valid family adapters.
- `tests/spatial_fourbar_solver/test_geometry.py` and `test_constraints.py`.

## Reproduce the defect

In a planted UURU mechanism, swap a single R joint's `body_a/body_b` and its two
attachment frames. The undirected incidence graph remains a four-cycle and its
physical zero-angle assembly still exists. The old validator accepts it, but
the fast ordered transform product no longer represents the same traversal.

## Implementation contract

After the existing incidence checks, require

```python
joints[i].body_b == joints[(i + 1) % 4].body_a
```

for all four joints, including the closing edge. Raise a clear `ValueError`
naming the mismatched joint/body pair. Enforce the same contract during import
through the geometry constructor.

Do not reorder joints, flip signs, swap U axes, or invert arbitrary transforms
automatically. A future conversion adapter would need its own proof of coordinate
and output-map preservation. This patch simply makes the accepted input contract
match the solver's existing implementation.

## Owned files

`src/grashof_workspace/spatial_fourbar_solver/models.py` and
`tests/spatial_fourbar_solver/test_directed_loop_contract.py`.

## Acceptance checks

- The reversed R edge is rejected through direct construction and JSON import.
- Swapping same-kind joints cannot pass merely because the family word matches.
- All six valid family adapters and all four ground choices still work.
- Geometry round trips preserve hashes, coordinate order, and designated axes.
- Independent and fast closure agree on the valid planted assemblies.

```bash
PYTHONPATH=src python -m pytest \
  tests/spatial_fourbar_solver/test_directed_loop_contract.py \
  tests/spatial_fourbar_solver/test_geometry.py \
  tests/spatial_fourbar_solver/test_constraints.py \
  tests/spatial_fourbar_solver/test_source_uuru.py
```

## Copy-paste task

```text
Apply or review PA-01B in docs/methods/parameter_atlas/01B_DIRECTED_LOOP_FIX.md.
If the supplied validation patch is present, validate it. Reject incompatible
directed traversal at geometry construction; do not attempt canonicalization.
Keep all valid family, ground, joint-sign, and designated-axis conventions intact.
Return the patch and focused regression results.
```
