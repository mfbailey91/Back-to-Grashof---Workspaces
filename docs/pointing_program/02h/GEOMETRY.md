# 02H.0 mesh geometry verification

`uru_02h.validation.audit` tests a closed indexed triangular mesh in the coordinates supplied to it. Pass decoded binary coordinates for a JavaScript wire and the original decimal tokens for an OBJ wire. The reported mesh digest binds the vertex values and ordered face indices. When face ancestry is available, pass one source identity for each face. The audit binds their sequence and attaches the relevant identities to each finding. `first_invalid` applies the same checks independently to ordered construction or export stages.

The broad phase builds a balanced tree of triangle bounding boxes and visits each overlapping pair once. Rounding rational bounds to binary64 is monotone. The tree prunes only boxes with a strict gap in those rounded coordinates. The narrow phase uses a guarded binary64 plane-side filter and exact rational arithmetic for uncertain signs, intersections and incidence. Noncoplanar intersections are evaluated from the two plane slices. Coplanar intersections are evaluated in a coordinate projection that preserves the triangle area. A pair with shared IDs may intersect on its shared simplex. Contact elsewhere rejects the mesh. Unindexed tangent triangles therefore stay distinct from an indexed seam.

The independent combinatorial checks cover duplicate and collapsed faces, edge incidence and orientation, and a single cyclic link at each used vertex. Per-shell Euler characteristic is reported. For valid disjoint shells, exact ray intersections decide nesting and signed volume checks the expected orientation by depth. The verifier tries alternate rays at degenerate incidences and records an unresolved nesting query when its retry budget ends. An explicitly supplied physical shell count detects a missing or extra shell. An independently supplied chart normal provides a local inversion check at the caller's evaluation site. Both results have the scope of those physical inputs.

The geometry verdict concerns the supplied triangles. Workspace membership, smooth boundary coverage, a physical shell count and face orientation between sampled chart normals require separate evidence. A candidate-pair budget yields `PARTIAL` when the unchecked pairs could change the conclusion. An actual defect yields `REJECT` even with a budget limit.

## Replay the 02G.5 negative controls

From the 02H.0 worktree, use the checked 02G.5 installation and the extracted research kit. The supplied roster selects pairs for diagnosis. The detector computes each result from the emitted coordinates. Optional prior fixture paths reconstruct binary64 source arrays, compare their cast and face ordering to the emitted JavaScript bytes, and follow the selected ancestry across the recorded refinement steps.

```sh
project=$(git rev-parse --show-toplevel)/../../..
kit="$project/outputs/pointing_program_02h_001"
PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  "$project/.venv/bin/python" -B scripts/uru_02h_geometry_replay.py \
  --run "$project/outputs/uru_02g5_002" \
  --roster "$kit/evidence/uru_mesh_readback.json" \
  --prior-run "$project/outputs/uru_02g2_handoff" \
  --prior-kit "$project/outputs/uru_02g5_inputs_001/02g2-kit"
PYTHONPATH=src "$project/.venv/bin/python" -B -m pytest \
  -p no:cacheprovider -o addopts='' -q tests/test_uru_02h_geometry.py
```

The recorded paired trace localizes the first observed defect along two selected face lineages. A whole-mesh local correction and quantitative retessellation comparison are subsequent work.

### Selected baseline findings

| Arm and L3 treatments | First crossing along the selected ancestry | Defect in reconstructed binary64, decoded JS and literal OBJ |
| --- | --- | --- |
| 01 RL and RLP | First L3 treatment round in each branch | Strict piercing in all three representations |
| 06 R, RL, RP and RLP | Fourth endpoint refinement round in the base construction | Strict piercing in all three representations |

The four Arm 06 exports share stable face IDs 493486 and 493448. The Arm 01 pairs are on the signed middle strip. Full reconstructed face-array digests and binary32 vertex-array digests agree with the matched JavaScript wires. The selected ancestry rules out a wire-encoding origin for these defects. A repair experiment can test the fourth endpoint refinement on Arm 06 and the first L3 treatment round on Arm 01 independently.
