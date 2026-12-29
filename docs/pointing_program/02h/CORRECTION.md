# C1 chart refinement

C1 uses the frozen Typical90 seed layout and the 02G.5 registered line geometry.
It keeps the radial, rear, lateral and polar selectors and changes the
realization of marked splits. At each nominal level, the same edge policy is
used on all three ordered arms.

- A lateral planar edge is split at its chord midpoint only when that point
  belongs to the trimmed region. In the middle torus, azimuth and meridian
  parameters are averaged in their signed local chart.
- Edges with two supports use their common curve, such as a fixed shell radius
  or the join height between chart strips. Both incident owners must admit the
  shared point. Near poles the shell-normal and height-deficit criteria remain
  separate from planar accuracy scores.
- The fan check uses the signed altitude relative to the physical chart normal
  in binary64 and after conversion to the emitted binary32 positions. A
  two-edge split can take the other diagonal if the original fan fails this
  check. If neither fan qualifies, the shared split is refused on both
  incident faces and the existing parents are retained. Each resulting
  boundary remains indexed and conforming. Parent IDs and the first
  unresolved split are retained. A candidate that exhausts either limit is
  recorded as partial.

The local angle and altitude checks are numerical tests. They cannot certify
the entire piecewise-flat representation or estimate physical pointing
coverage. Whole-candidate area and section scores and independent geometric
audits remain distinct from construction status. The optional targeted audit
is a post-build diagnostic on all descendants of the identified frozen seed
triangles. It separately checks stored binary64 coordinates, decoded JS and
literal OBJ decimal records with exact rational intersection predicates. A
candidate-pair budget preserves a partial observation when replay runs out of
scope. A verified nonincident intersection vetoes the affected geometry.

Run the isolated driver from the 02H.1 checkout. Each build can run in a fresh
process and saves benchmarks separately from the geometric receipt.

```sh
export PYTHONPATH="$PWD/src" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
prior_run="$PROJECT/outputs/uru_02g2_handoff"
prior_kit="$PROJECT/outputs/uru_02g5_inputs_001/02g2-kit"
parent_receipt="$PROJECT/outputs/uru_02h_0_jqv/handoff.json"
candidate="$OUTPUT/results/correction/02-typical90/L1"
python scripts/uru_02h1_correction.py build --stage 02H.1 \
  --prior-run "$prior_run" --prior-kit "$prior_kit" --parent-receipt "$parent_receipt" \
  --case 02-typical90 --level 1 --output "$candidate"
python scripts/uru_02h1_correction.py verify --stage 02H.1 \
  --prior-run "$prior_run" --prior-kit "$prior_kit" --parent-receipt "$parent_receipt" \
  --case 02-typical90 --level 1 --output "$candidate"
```

The readback report records candidate identity, both wire hashes, core geometry,
topology observation, first and repeated line-query latency and peak memory.
A separate process can add
`--local-review "$PROJECT/outputs/uru_02h_0_jqv/verification/clean-geometry.json"`
to check the known crossing ancestries on Arm 01 or Arm 06, once the candidate
has been built and sealed. The measurements may differ between runs even
when mesh and scientific receipt bytes agree.
