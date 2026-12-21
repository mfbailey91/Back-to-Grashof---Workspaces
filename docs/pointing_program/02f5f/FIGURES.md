# 02F.5F research figures

The five plates share the shoulder frame, calibrated Narrow profiles and independent continuous topology certificates. The radial data contain 33 exact radii per arm with 99 reopened edge bounds. Each radius carries the original producer packet, checked intervals, active candidates and the separate shoulder reading. Connecting the sampled bounds forms a numerical illustration. The independently verified topology counts come from the complete wrist-domain covers and disk witnesses.

The Arm 06 contact plate contains separately admitted reach and full-pointing evidence. Its curve plots the lower-bend upper height at the same radius as the lost tip, based on the original unsquared radius equation. The neighboring verified full-pointing tip has a different radius. The section and radial plates show only the yaw and shell envelope or full-pointing estimates. No unvalidated positional membership is drawn.

The residual figure covers 46,950 unique frozen physical requests across 47,034 registrations, 300 fresh challenges and 627 earlier comparison probes. All analytical grades in those cohorts resolved, so the figure contains no OPEN markers. The plotted dots are independently verified topology witnesses.

## Replay

Set `out` to a new directory, `evidence` to the admitted 5F run, `release` to the preserved 5E release, and `kit` to the verified 5F kit. Run from the recovered source root.

~~~sh
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python scripts/assemble_uru_02f5f_plot_observations.py "$evidence" "$out/observations.json"
python scripts/render_uru_02f5f_research.py \
  --registry "$release/prepared/registry.json" \
  --topology "$evidence/topology/topology_package.json" \
  --edge-fixture "$kit/edge_control.json" \
  --residual-observations "$out/observations.json" \
  --out "$out/figures" --count 33 --budget 64 --workers 4
~~~
