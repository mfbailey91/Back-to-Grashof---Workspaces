# Typical90 full-pointing interval readback

## Decision

All 396 registered line cuts pass the finite endpoint checks at the final level in both JS and OBJ. All 17 additional tips placed in old physical versus wire disagreement regions now have the physical grade in each representation. Of those 17, the earlier point probes passed on 15. This experiment addresses the specific failure of interior samples to measure an interval's extent.

The surface remains **PARTIAL** and engineering export stays disabled. The same cut geometries determine which neighborhoods receive extra resolution. Scores measure regression recovery on those neighborhoods. They provide no independent estimate of full-workspace accuracy. No release asset or atlas selection changes here.

## Method

1. Load the 02G.2 kit and stage pins with the existing 02G.3 reader. Bind each registered FL segment to its physical ID. The builder receives its two endpoints and physical profile. It receives no desired grades, transition positions or target shifts.
2. Start from the calibrated full-pointing chart at the previous finest background resolution. Intersect the cuts with triangle bounding boxes. Mark each active face and its vertex neighbors. Split both owners of each marked edge and reuse one midpoint. Keep sphere, rear cap, lateral strip and shared seam constraints when relocating vertices. Repeat the neighborhood search after each pass. Serialize nested rounds 2, 3 and 4 independently to diagnostic JS and OBJ files.
3. Reopen the D05 events. Keep actual grade changes, check each side independently using the earlier physical reader, and demand two disjoint isolating intervals no wider than 1e-9 in the segment parameter. Check every stored probe independently.
4. Reopen the two serialized meshes and check coordinate and triangle identity. Accelerate the existing exact triangle test by first applying its line filter to enclosing blocks. Each wire retains its own rational vertex interpretation. Reject unresolved membership, extra contacts, endpoint hits and unordered events.
5. For each ordered pair of physical brackets [a,b] and [c,d], let e be the maximum distance in parameter space between each measured root and either end of its corresponding bracket. Demand 10e ≤ c − b and e²‖q − p‖² ≤ (L/4000)², where L is the sum of the three link lengths. Both decisions use rational arithmetic. This second bound measures distance along the cut. It cannot establish bidirectional surface distance.
6. For each earlier D08 width violation, choose a tip halfway between the displaced endpoint and the center of its physical bracket. Compare the physical result to independent membership on each new final mesh using the unaccelerated triangle reader. Record final winding and mesh connectivity separately.

## Measured results

Both formats have the same pass counts. Percentages and distances below are rounded measurements on the final meshes.

| Arm | Round 2 | Round 3 | Round 4 | Largest shift / interval | Largest along-line shift in model units | Recovered discrepancy tips |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 | 135/135 | 135/135 | 135/135 | 0.11227% | 0.0000861271 | 6/6 |
| 02 | 116/118 | 118/118 | 118/118 | 0.42425% | 0.0000479979 | 6/6 |
| 06 | 143/143 | 143/143 | 143/143 | 0.21056% | 0.0000161862 | 5/5 |

Round 2 recovers every stored grade and meets the relative-width test. The two arm 02 rear cuts exceed the absolute distance budget at that level. All three final meshes have consistent winding, zero degenerate faces and zero boundary or nonmanifold edges in the connectivity audit. Self-intersections, isolated contacts, sections away from these line neighborhoods, containment, component volumes and full-surface distances still need separate qualification. In particular the exact rear singleton falls outside the two-transition contract.

## Replay

Use the project's Python environment and the pinned 02G.2 kit. Set PREVIOUS to the 02G.2 handoff or verified equivalent run directory, KIT to the extracted kit and OUTPUT to a new directory outside the source and inputs. To recheck existing results, run only the second invocation.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 scripts/uru_02g3_endpoints.py --previous "$PREVIOUS" --kit "$KIT" --output "$OUTPUT"
python3 scripts/uru_02g3_endpoints.py --previous "$PREVIOUS" --kit "$KIT" --output "$OUTPUT" --verify
python3 -m pytest -q -p no:cacheprovider -o addopts= tests/test_uru_02g3_endpoints.py
```

The verifier reconstructs the physical references and scores from the submitted geometry. It requires byte-identical canonical measurement records. It does not replay the mesh generator. The directory contains `endpoints.json`, `regressions.json` and the nine paired diagnostic meshes in `assets/`.
