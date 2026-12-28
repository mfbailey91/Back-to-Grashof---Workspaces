# URU 02G.4 · Analytical boundaries and workspace inspection

The verified 02G.3 integration commit is
`079441db4357c4877be750c6aeea2ae6153aeafd`. The point task asks whether
every tool direction at one fixed tip has a simultaneous legal mechanism
configuration. A direction can use either elbow or any legal wrist
representative. Reach requires one direction and has a separate reader.

## Physical cuts

The calibrated Typical90 family uses typed radial spheres, signed rear
caps, lateral transition patches and shared seams. Each request names the
ordered physical mechanism, shoulder frame, task, explicit exact segment
and closed endpoint semantics. An isolated point has dimension zero.
A positive-width result has two physical endpoint enclosures. A clipped
result can have multiple intervals, a singleton or OPEN portions.

The fast closed rear chart intersects a line with a signed sphere using
its exact discriminant. The reader projects the sphere center onto the
line independently and verifies adjoining physical grades. Other admitted
segments partition at the chart events. The independent meridian reader
checks these intervals and their boundary witnesses. The baseline
`(-1, 0, 8/5)` contact is a physical singleton even if a display polygon
has no crossing. The analytical run records it alongside the reflected
case, 396 registered cuts and 180 prior holdout cuts.

## Numerical surfaces

The mesh constructor starts from the 02G.3 registered-edge seed and splits
conforming rear-cap edges by local physical chord length. The three
maximum chord lengths in the rear cap are its radius divided by 64, 128
and 256. Shared boundary vertices are projected with both incident chart
labels. The constructor receives only physical parameters and the original
396 registered segment coordinates. The archived holdout and new cuts
are used by the reader after both candidate wire files are sealed.

The new cut roster compares oblique chords and rear/lateral seam clips.
The numerical audit independently decodes JS and OBJ and records physical
grades, ordered intervals, both endpoint budgets, additional section
measurements, component volume, sampled containment and both directions
of rear-cap distance. The exact singleton controls are measured separately
from transverse roots. Distance and containment measurements cover
sampled scopes. All candidate meshes are diagnostic, with engineering
solid export withheld.

## Coupled stop profiles

The [Arm 06 and Arm 10 proof](COUPLED_06_10.md) checks the old held cells
and the whole two calibrated profiles. It retains both signed elbow
bands and independently reads strict mixed exclusions, their legal
reach witnesses and the full-turn controls. The exact clipped height
envelopes remain OPEN.

## Reproduction

Use the project Python environment with assertions enabled, from the
dedicated 02G.4 branch. Set `PREVIOUS` to the verified 02G.2 release,
`INTEGRATION` to the full 02G.3 local run, `KIT` to the extracted 02G.2
kit, and `BRIEF` to the extracted 02G.3 handoff package. The larger
parent geometry comes from the local integration run. Each output
directory must be outside all source and input trees.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python scripts/uru_02g4_study.py --previous "$PREVIOUS" --integration "$INTEGRATION" --kit "$KIT" --brief "$BRIEF" --output "$OUT/analytical" --stage analytical
python scripts/uru_02g4_study.py --previous "$PREVIOUS" --integration "$INTEGRATION" --kit "$KIT" --brief "$BRIEF" --output "$OUT/surface" --stage surface
python scripts/uru_02g4_topology.py --previous "$PREVIOUS" --integration "$INTEGRATION" --output "$OUT/topology"
```

Add `--verify` to each command to reopen existing files. The offline
research atlas has its own builder and browser checks. The source changes
are confined to the successor research surface and the original Pointing
Lab does not consume this release.
