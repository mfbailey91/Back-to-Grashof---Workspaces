# 02H.1 · Cartesian voxel baseline

The comparator uses the guarded Typical90 full-pointing predicate at rational
Cartesian nodes. For an arm of total length (L=a+b+c), the unshifted
intervals have width (2L/n) and cover ([-L,L]) along each of X, Y and Z.
The generator extends each axis by two steps on both ends. The diagnostic
origin moves each of its three axes by half a step. The alternate
Freudenthal subdivision reflects the tetrahedron pattern in X and uses the
same node decisions.

The producer evaluates the squared chart residual with outward binary64
intervals. It passes an unresolved sign to the exact-rational chart reader.
The independent reader isolates the sine separately and uses an unsquared
meridian when evaluating the lateral branch. Both use the same physical model,
including the closed shell and chart-domain guards. Every node in a built
field is compared again during readback.

The sampled field and its known mask are separate arrays. A zero field sample
with a false mask is OPEN. All cells incident to OPEN samples are omitted.
The budget counts all tentative tetrahedron faces before mesh construction
and holds an over-budget layer as a whole. The control adopts the existing
six-tetrahedron subdivision and a binary isovalue of 0.5. It keeps analytical
contact and dimension separate from the resulting triangles.

The calibration controls contain a sphere, a concentric shell, an empty set,
a thin shell below the grid spacing and a singleton from two tangent balls.
The last two reveal sampling effects. A true shell can disappear entirely,
and one sampled point can produce a positive-volume numerical contour.

## Replay

Run from the 02H.1 branch with the separately extracted planning kit. These
commands create one new candidate and reopen the sampled arrays and both
wire files in a separate process.

```sh
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
models="$KIT/inputs/treatment_models.json"
python scripts/uru_02h1_voxel.py build --models "$models" --case 02-typical90 \
  --intervals 48 --output "$OUT/arm02-n48"
python scripts/uru_02h1_voxel.py verify --models "$models" --case 02-typical90 \
  --intervals 48 --output "$OUT/arm02-n48"
python scripts/uru_02h1_voxel.py calibration --output "$OUT/calibration.json"
```

The scientific receipt binds the rational axes, physical identity, source
arrays, the known mask and the two wire hashes. Both wires use the inherited
binary32 vertex encoding. The timing record separates construction and
serialization from independent readback. Store the first process and distinct
replicates under separate paths. The method reports numerical triangulation
and section errors. The node predicates provide the analytical grades at their
admitted coordinates.
