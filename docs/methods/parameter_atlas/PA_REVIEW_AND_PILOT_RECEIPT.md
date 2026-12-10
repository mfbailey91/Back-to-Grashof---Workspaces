# PA local review and first spatial pilot

## Entry and review

The acting worktree was `codex/parameter-space-handoff` at `3dc392e2ffc6`,
with PA-02A, PA-02B, and the initial PA-03A implementation in the working tree.
That local state is the review base. The earlier research SHA `88506a1` is
historical context. The review bundle includes initial staged and unstaged
patches, untracked hashes and baseline copies, plus the final changes and the
solver producer snapshot.

| Unit at entry | Verified scope |
| --- | --- |
| PA-01A/B | Physical-domain and directed-loop repairs were present. The focused regressions passed, including periodic lift admission and inconsistent directed traversal. |
| PA-02A | Analytic planar controls, origin and equality bands, and designated terminal coverage passed the focused suite. |
| PA-02B 1/2/3 | Static and interactive receipts were present. The animation's existing 1,080-frame ledger and both MP4 sample tables were rechecked. The retained slice and square bipyramid stay in the existing assets. |
| PA-03A | The original witness and invariant checks were present. The independent review found the axis correspondence and period issues below. |
| PA-03B-1 | Eight input-generation checks existed. No prior continuation attempt or budget ledger was present. |

### Findings and repairs

| Severity | Reproducer and consequence | Correction |
| --- | --- | --- |
| High | In `source_uuru.adapt_source_uuru_problem`, finite offsets of the legacy observation axes disagreed with the corresponding changes in `SphericalClosureChart.compose` at nonzero frozen lambda. The planted closure at zero did not reveal the discrepancy. | The pilot opts into `fixed_lambda_extrinsic_zyz_v2`. For the extrinsic chart, SF4 axis A is the beta increment and B is alpha. Reversed physical axes are mapped with the appropriate sign and order. A separate review and the recorded regression compared both open paths for 224 offsets across eight source cases, with agreement at floating-point precision. Historical callers keep the legacy adapter default. |
| Medium | In `parameter_atlas.uuru.features`, a half-turn coordinate period could pass unrestricted admission and produce the same features as a full-turn joint. | The pilot requires ordinary 2*pi revolute periods, and coordinate scope participates in compatibility. The half-turn substitution is rejected in a focused regression. |
| Medium | The first complete resume saved all case receipts, then `uuru_pilot.main` tried to overwrite the earlier one-case summary through the immutable report writer. | Summaries now have content-addressed names. Recorded-mode audit checks the frozen input and receipt identities without changing the producer or spending another job. Tests cover interrupted and lost attempts, stale identities, tampered receipts, and multiple summary snapshots. |

The authoritative geometry, source-conditioned query, retrieval features, and
distance policy retain separate versions. Source-chart correspondence for each
recorded configuration supports a measured pointing sample. Cross-trace and
parent component correspondence remain unresolved.

## PA-03B-1 result

The input manifest is `dbc6deb39ee83d6e7453859c2ed7acd4910838bb49f9f0eab336590`.
Run identity is `8c446d13597a337e855d130e0a6e04a6c1b4d4b7bebe4466fd1e504457c369e7`.
The eight slots are identical to the prior frozen training allocation. Their
geometry and query identities changed under the corrected source map. The
remaining input slots are untouched.

- Eight independent seed checks and eight numerical returned traces. Seven
  returned in both directions. For `uru-0.68-0.14-2`, the positive ray returned
  and the opposite ray exhausted its continuation step allowance.
- 3,101 motion samples beyond the duplicated ray seeds. Maximum audited source
  position error was 9.35e-11 m, orientation error 7.22e-11 rad, and pointing
  vector error 8.18e-11.
- Eight initial jobs, zero recovery jobs. Total worker wall time was 25.94 s,
  with 1.22–5.13 s per job and 146.3 MiB peak sampled RSS rounded up. The launcher
  used one worker, a 120 s per-job deadline, and sampled RSS against the 4 GiB cap.
- Eight local numerical behavior records passed their identity check. Winding
  remained unknown for all 16 axis records because the refinement schedule was
  outside this pilot. The pointing data are sampled images of the returned
  trajectories, with mechanism-explorer-only authority.

The example includes a ground-fixed GIF, the actual plotted pose and joint axes,
and the source-frame pointing samples for `uru-0.68-0.14-0`. The review bundle
contains the immutable attempt receipts, cumulative budget ledger, input data,
and both the intermediate and final summary evidence. The separately named
`REVIEW_BUNDLE_REQUIREMENTS.md` was unavailable. Bundle contents follow the plan's
explicit closeout list.

The final focused suite passed 106 tests. The animation frame-oracle check,
MP4 table checks, Ruff, and the Markdown-link checks also passed.

## Commands and next step

```bash
export PYTHONPATH=src
python -B -m grashof_workspace.parameter_atlas.uuru_manifest \
  --output outputs/parameter_atlas/uuru-pilot-input-v3
# Executed from the bundled solver producer snapshot:
# python -B -m grashof_workspace.parameter_atlas.uuru_pilot run --inputs outputs/parameter_atlas/uuru-pilot-input-v3 --run-dir outputs/parameter_atlas/uuru-pilot-v1 --limit 1
# python -B -m grashof_workspace.parameter_atlas.uuru_pilot run --inputs outputs/parameter_atlas/uuru-pilot-input-v3 --run-dir outputs/parameter_atlas/uuru-pilot-v1 --limit 7
python -B -m grashof_workspace.parameter_atlas.uuru_pilot summarize --recorded \
  --inputs outputs/parameter_atlas/uuru-pilot-input-v3 \
  --run-dir outputs/parameter_atlas/uuru-pilot-v1
python -B scripts/render_parameter_atlas_pilot_example.py \
  outputs/parameter_atlas/uuru-pilot-v1/uru-0.68-0.14-0/1/receipt.json \
  outputs/parameter_atlas/uuru-pilot-v1/example
```

The producer snapshot in the bundle contains the exact run code. For auditing the
finished evidence using the current code, `status --recorded` reads receipts
without launching a worker. The next research gate is **PA-03B-2 design and
reference qualification**. Freeze an observable and its refinement requirements
before authorizing any expansion.
