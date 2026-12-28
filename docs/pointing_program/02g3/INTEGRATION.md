# URU 02G.3 · Analytical integration

This work extends `7f0fa55` on `codex/uru-02g3-analytical-integration`. The original rear-seam and single-profile study remains independently reproducible at its source checkout. Its release identity includes the original commit. Here the new entry points independently open the pinned 02G.2 evidence.

## Which question is being answered?

Full pointing means that **every** direction at one tip has a simultaneous legal solution. Each direction may use its own elbow assembly and wrist representative. Position reach only needs one such direction. None of these results imposes a continuous joint trajectory, collision avoidance or a prescribed tool roll.

The command accepts exact decimal and rational coordinates. The variable half ranges are shoulder, swivel and bend in degrees. The other three joint stops are the calibrated Narrow values. The optional `--proof` returns the task-bound record and any positive reach heading used. The analytical reader regenerates and checks its mechanism guards from the declared model.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1
python3 scripts/uru_02g3_query.py --arm 02 --stops 170 165 150 --tip -.894 0 .86
python3 scripts/uru_02g3_query.py --arm 02 --stops 170 150 165 --tip -.894 0 .86
python3 scripts/uru_02g3_query.py --arm 06 --stops 180 150 150 --tip 1.267634 0 0
python3 scripts/uru_02g3_query.py --arm 06 --stops 180 150 150 --tip 1.267635 0 0
```

The first pair is reachable with both wrist designs. Raising the bend limit to 165° restores full pointing at both reflected tips. Raising only swivel leaves a blocked direction. The second pair straddles the analytical double-wrist contact. Both results switch from NO to YES. An unsuccessful finite search for a reach witness returns OPEN.

## Results and interpretation

- [Arm 02](ARM02_FAMILY.md) extends the signed contraction to seven profiles. This includes the earlier 160/150/150 result. The count moves from 87 in 02G.2 to 88 at the first 02G.3 checkpoint and 94 here. A cap proof gives the full region on 170/150/165. The six other profiles retain mixed boundary-height work.
- `point_query` caches only checked full-shoulder chart bounds. A tenth profile admits the new Arm 02 cap clearance. Exact profile and request checks precede reuse. Comparing with the original combined answers gives 600 in-scope decisions, 49 additional analytical decisions and zero conflicts. Other rows retain their existing routes. The campaign is a comparison to a pinned dataset, not a new blind trial.
- [Reach](REACH.md) and the [independent configuration checks](REACH_PROJECTION.md) cover the distinct positional task. Use `reach_v2` for the stronger signed projection guard. The original `reach` run is historical. No reach solid is approved by this study.
- [Endpoint verification](ENDPOINTS.md) recovers the registered cuts and discrepancy witnesses. The finer negative-sheet sweeps independently recover both Narrow strips and reflections. All displayed triangulations stay diagnostic.
- Point-channel substitutions, missing shoulder retries, omitted hybrid setup costs, detached FK witnesses and invalid section exports now fail readback. The fast Typical90 predictor falls back to rational evaluation on switching residuals. The offline atlas source returns NO on an exact-empty layer and surfaces contradictory saved evidence. The previous archive is unchanged. The new reader targets its frozen 10 Narrow transverse-cut download, and rejects unsupported contact layouts.

## Fresh geometry challenge

After fixing the final mesh files, 180 new rear-sphere chords were measured independently from the training roster. For a signed rear cap of radius \(R=b-c\), use the unit radial and tangent directions \((4,3)/5\) and \((-3,4)/5\) in a horizontal-radius and signed-height plane. Starting at the sphere center, place the chord midpoint at \((1-\delta)R\) along the radial vector. Extend by \(0.14R\) on each tangent side. The physical intersections lie at signed distances \(\pm R\sqrt{2\delta-\delta^2}\). Check the whole radial shell, rear strip and both signs. Five depths and six signed bearings give 60 tests per arm. These are deliberately adverse, correlated cuts.

| Arm | Probe grades | Ordered pair | Endpoint width | Both budgets and probes |
|---|---:|---:|---:|---:|
| 01 Typical90 | 48 | 56 | 36 | 24 |
| 02 Typical90 | 36 | 48 | 36 | 0 |
| 06 Typical90 | 36 | 48 | 36 | 24 |

JS and OBJ agree on these counts. Keep the 180 chords fixed. Do not feed them into a refinement selector and then call them independent. The next geometric method should operate on the analytical patch, including tangency, and measure fixed and new cuts separately.

## Reproduction

Use the project Python environment and Node. Set `PREVIOUS` to the verified 02G.2 handoff root, `KIT` to the extracted 02G.2 kit, `OLDER` to the through-02G root containing `stages/02G.1/levels`, and `OUT` to a **new** output directory. Use absolute paths outside the checkout. The integration command regenerates the current result lanes and figure. The verification mode uses the existing outputs and reopens the scientific records. Verification does not regenerate the figure or rerun a live browser.

```sh
sh scripts/uru_02g3_integration.sh
sh scripts/uru_02g3_integration.sh --verify
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1
export URU02G2_TEST_RUN="$PREVIOUS" URU02G2_TEST_KIT="$KIT"
python3 -m pytest -p no:cacheprovider -o addopts= -q tests/test_uru_02f5g.py tests/test_uru_02g2*.py tests/test_uru_02g3*.py
```

The output figure shows the original Narrow 170/165/165 stops. For arm 02, this profile contains the verified 170/150/165 solution set by joint-range inclusion. The yaw wall and outer elbow sphere remain necessary, so the full region is identical. The arm 10 negative sheet is a display of the candidate mesh. Both full reach regions in the background use the signed-shell formula. Analytical traces are sampled for display. All tip coordinates and lengths use shoulder-frame model units.
