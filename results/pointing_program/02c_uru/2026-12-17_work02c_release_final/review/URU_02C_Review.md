# Work 02C | URU joint limits and reconstruction review

**17 December 2026 · Family A · Engineering review build**

Use the five-stop solver for pointwise exploration. Use the surfaces to locate features and challenge them. Keep the limited mesh volumes, cavity counts and boundary topology out of quantitative results. In the exported meshes, 1,858 triangle centers are outside the allowed workspace.

## Start here

Unpack Pointing_Lab_02C.zip and open **review.html**. Arm 09 opens first. Rotate either side, switch the cutaway off and use **Next** to select a red center. **Inspect in section** sends the unrounded point, geometry and stops to the explorer. **Open in URU lab** carries them to the articulated model. Only the joint-limited workspace pane applies the stops. The rest of that Lab retains its ideal model. The green ideal full-pointing region and the gray position layer answer different questions.

The separate URU_02C.html runs by itself and starts on the W five-stop example. It provides joint edits, sections, point tests and a fast atlas. Amber means position reach is undecided. Violet means a verified position still needs a full-pointing decision. Click **Inspect unresolved** and save the query JSON to isolate a problem. This single-file version omits the link to the larger Lab. The interactive preview and its OBJ button use the fast mesh. The archived refined OBJ coordinates drive review.html. The live atlas uses up to 40 divisions for previews.

## Review of 02B

The starting point was the corrected local 02B worktree and the release named `2026-12-16_work02b_review_corrections_final`. All 346 files listed by the release checksum manifest passed. The worktree included uncommitted implementation files beyond commit c48dfd9. The patch targets those files. The earlier release and the original worktree were left in place.

1. **The primary residual was reproducible.** The five-stop solver left 98 screened grid positions open. An earlier review ledger had separate evidence for all 98. That calculation needed to be in the production path.
2. **Edited limits lost the strongest solver.** A one-degree edit or even an equivalent 360° shift could send positions back through a finite wrist search. A failed search gives no exclusion.
3. **A complete wrist sphere was sometimes inferred from interval width.** With links (1,1,0.25), yaw ±45°, elbow 15° to 145°, wrist pitch 0° to 180° and the other joints free, the target (1,0,0) admitted −x and excluded +x. The prior FULL label was wrong. The corrected result is PARTIAL.
4. **A radial shell could fill a polar hole.** At (a,b,c) = (0.5,2,1) with q₅ locked to zero, (2,0,0) is reachable while (0,0,2) is excluded. Both have radius 2. Disjoint planar bands need the lateral projection check.
5. **The surface draws chords across concavities.** Resolving every sampled node leaves these chords possible. A visual seam, an unresolved point, an excluded direction and a missing triangle are distinct observations.

## Verification

| Test | Corrected 02B | 02C |
|---|---:|---:|
| Five-stop 3D grid across 11 arms, 52 divisions, 608,463 screened positions | 98 open | 0 open |
| XY, XZ and YZ center sections, 483,228 samples | 65 open | 0 open |
| W center XY, change upper q₁ from 60° to 59° | 3,386 open | 0 open |
| W center XY, tighten q₅ from ±165° to ±164° | 3,402 open | 0 open |
| W center XY, lift all stops by 360° | 3,410 open | 0 open |
| W center XY, only q₅ constrained to ±80° | 14,752 open | 0 open |
| Mixed controls and near-contact targets, 5,973 cases | 4,291 open | 601 open |
| Independently contradicted headings at points labeled FULL | 100 of 18,524 | 0 of 56,564 |

The grid contains 472,427 reachable and 136,036 excluded positions. The 98 changes are all exclusions. At 158 × 158 samples per central section, the total is 288,596 PARTIAL and 194,632 NONE. Individual centers can appear in several section experiments. These counts carry no volume weight. All four W edits above use the same 14,752 ideal-domain positions. The ±80° pitch test divides into 7,876 FULL and 6,876 PARTIAL. Additional analytical profiles can switch to a denser display grid, which is recorded per case.

The historical replay covers 158,385 points originally open before the corrected 02B release. Python and JavaScript each reproduced 22,349 lifted joint solutions with two forward evaluations and 136,036 exclusions. Maximum position residual across those witnesses was 2.37 × 10⁻¹⁵ or less. Each exclusion was separately checked against an integer tree, with 607,262 total boxes, 370,177 distance leaves and 1,472 wrist leaves. Both implementations use related mathematics. Their agreement checks implementation consistency. The ledger is a test input and is never accessed during solving.

The two independently seeded positive-control runs used 4,000 forward-generated positions each across eight classes, including hard stops, narrower profiles, shifted wrist limits and unrestricted turns. All 8,000 recovered witnesses satisfied the joint intervals. Maximum independent residual was below 7.3 × 10⁻¹⁴. The first seed was used during development. The second was held out until the final solver change. A positive-only test cannot establish exclusion accuracy.

The mixed challenge deliberately concentrates on difficult profiles and contacts. Of the 601 remaining classifications, 490 come from the symmetric pitch sweep, 66 from a partial wrist-yaw profile, 42 from a single-pole lock and 3 from a shifted pitch interval. These are point classifications that still need work, including unresolved angular coverage. They are not a field estimate of how often a robot will fail. The independent circular-intersection check reconstructed all 56,564 headings challenged at 928 FULL targets. The project's separate direction solver returned YES for 56,276 and UNKNOWN for 288. Finite directional checks do not establish a complete sphere.

## What changed in the solver

Use the physical z–y–y–z–y convention, a +x tool and closed intervals in degrees. The reviewed stops in joint order are [−60,60], [−135,120], [15,145], [−165,165], [−165,165]. The five-stop missing-direction result is profile-specific. It rules out full pointing and leaves a substantial reachable set. The models cover static configurations across assemblies. They omit collisions, continuous path access, torque, load and prescribed tool roll.

### Direct position and exclusion

For a position p the wrist center w must satisfy ‖p−w‖ = c. Search the proximal distance extrema at yaw endpoints or bearing alignments, elbow and shoulder edges, collinear cases and interior planar inverse roots. Bracket crossing candidates, reconstruct the two local wrist branches, lift into the literal stops and verify through two forward calculations. The Lab also tests the opposite variable ordering, handles locked-pitch contacts and probes surviving boxes for an elbow root. Additional searches can provide positive witnesses only.

When the profile fits the reviewed parent box, let H = x cos q₁ + y sin q₁, t = tan(q₂/2) and u = tan(q₃/2). Clearing the positive denominators of ‖p−w‖²−c² gives a polynomial affine in H and quadratic in both t and u. Bound the two H endpoints and the three Bernstein coefficients in t. Check the quadratic sign over u using both endpoints and any interior extremum. Strict common sign excludes distance closure. A second bound excludes both wrist branches near the forbidden backward direction. Split the remaining boxes. An empty pending list and the complete binary partition identity are necessary for an exclusion certificate. Resource limits leave UNKNOWN.

The Python path uses exact integer ratios for the supplied binary64 coordinates. JavaScript uses BigInt when scaling by 2¹²⁰ is exact, and declines the integer proof otherwise. Both use outward rational trigonometric endpoint bounds. The Lab uses 8,192 boxes for ordinary points and 65,536 during offline boundary refinement. The broader floating-point distance and positive-witness paths retain guards and forward checks. The integer proof applies to its stated parent domain only. Custom-stop shortcuts and the interactive preview are implemented in JavaScript. Python parity is established on the historical replay.

Near ideal and zero-pitch shell boundaries the authored decimal comparison distinguishes the radius 0.2 contact for (1.6,1.2,0.2) from strict outside values. Forward-generated points have a separate rounding allowance in the Lab solver. A lifted endpoint may be proposed after inverse roundoff, but the selected joint must be in range and pass forward verification.

### When the pitch restriction still permits full pointing

For a complete yaw turn at the wrist, pitch must include both poles to use the ordinary full-sphere shortcut. A complete pitch turn can instead work with at least half a turn in wrist yaw. With free base yaw and elbow, the transformation (q₁+π, π−q₂, −q₃) preserves the wrist center. It permits a shoulder range containing both vertical orientations when the wrist sphere is complete.

For a=b, 0<c≤a and q₁ through q₄ free, reflecting the wrist angles too preserves the tool direction. If the pitch interval contains zero modulo a turn, its maximum available absolute excursion A below 90° can therefore be used on either side. The radial minimum follows from the planar q₄=π branch with effective length B = √((a−c)² + 4ac sin²(A/2)). The lower reach radius is max(0,a−B), and the upper radius is 2a+c.

Write R=2a, ρ=‖p‖, w=p−cd, r=‖w‖, δ=acos(r/R). For r>0 let t be the component of the unit direction d along w and h its transverse component in the vertical arm plane. The smaller required absolute local pitch sine over the two elbows is ||t| sin δ − |h| cos δ|. The first term is bounded by √(1−(|ρ−c|/R)²). The second is at most ‖p×d‖/R ≤ ρ/R. An outward radial heading attains the first bound if ρ≠c. This gives a sufficient interior full test and a radial counterexample when |ρ−c| < R cos A and ρ≠c.

For c≤a/2 and R−c < R sin A, the transverse bound is inactive throughout the ideal full ball. Within 0≤ρ≤R−c, retain the closed bands where |ρ−c|≥R cos A. At ρ=c there is also a folded contact if 2c≥R cos A. Indeed for r>0, |t|=r/(2c), so the maximum first term occurs at r=2c in this regime. At r=0 the folded elbow can align with d. Contact markers carry zero three-dimensional volume. Equality-sensitive point queries can still remain open. These special conditions do not extend to arbitrary five-stop arms.

## Mesh assessment and next work

The offline export starts from an even grid, bisects crossed edges seven times and checks the admitted side. Up to four bounded inward passes recheck affected centroids and their neighbors. The fast interactive mesh is intentionally separate. The exporter preserves possible and confirmed node layers, explicit blockers and a full centroid audit. A second script parses the serialized OBJ coordinates at full precision and reruns the position solver at every triangle center.

| Arm | Failed centers | Centers checked | Of failures at x < 0 |
|---|---:|---:|---:|
| 01 | 211 | 68,744 | 198 |
| 02 | 14 | 65,812 | 9 |
| 03 | 121 | 68,496 | 121 |
| 04 | 365 | 65,500 | 365 |
| 05 | 297 | 66,112 | 297 |
| 06 | 0 | 64,260 | 0 |
| 07 | 231 | 67,660 | 218 |
| 08 | 186 | 65,920 | 186 |
| 09 | 381 | 67,356 | 371 |
| 10 | 11 | 64,440 | 0 |
| W | 41 | 69,864 | 31 |
| **Total** | **1,858** | **734,164** | **1,796** |

The failed-center rate is 0.253% of faces, without area weighting. It is neither a volume error nor a guarantee about the remaining triangle interiors. The fast proximal distance check excludes 1,755 of these points. The integer branch check excludes 103. Arm 01 also exceeds the relaxed geometric error budget. A clean grid can produce all of these errors.

A separate arm 02 study found a 0.10% change in the centered reach volume estimate from 52 to 76 divisions. A half-cell shift along all axes exposed 241 and 312 over-budget centroids, respectively. All those over-budget faces crossed x=0. Keeping x=0 on the grid while shifting Y and Z removed these over-budget events. Direct exclusions still occurred. The shift experiment and the negative-X concentration motivate different tests. Neither observation alone proves a mechanism singularity.

**Recommended next sprint.** Start on arms 09 and 04, with 06 as the control. Preserve signed yaw branches during extraction. Split cells that straddle the yaw crease. Refine faces around failed centers, recheck adjacent faces and compare against the 52/76 shifted grids. Track displacement, cavities and independent interior samples. Avoid a global inward bias to reduce the count. In parallel, use the 490 open symmetric-pitch cases to sharpen the angular bound and the 288 direction-solver disagreements with the independent positive reconstruction to test singular and contact branches. Preserve UNKNOWN when no proof or witness is available.

## Reproduction and delivery

The source kit includes a checked patch, current implementation files, two original replay inputs, numerical tests and JSON evidence. From the included source directory, with Python, NumPy and Node available, run the following commands. The prior 02B release runner is historical and is not the acceptance gate for 02C.

```sh
export PYTHONPATH="$PWD/src"
lab=docs/paper/interactive/pointing_lab
python -B tests/replay_uru_02c_bounds.py ../reference-kit --output ../replayed-python.json
node tests/check_uru_02c_ledger.cjs ../reference-kit
node tests/check_uru_02c_centers.cjs "$PWD/$lab"
node tests/check_uru_02c_positive.cjs "$PWD/$lab"
node tests/check_uru_02c_positive.cjs "$PWD/$lab" 20261217
node tests/check_uru_02c_full.cjs "$PWD/$lab"
node tests/check_uru_02c_edges.cjs
node "$lab/check_uru_02c_decisions.cjs"
node "$lab/check_uru_02c_ui.cjs"
node "$lab/check_uru_02c_surface.cjs" --convergence --seam
node "$lab/export_uru_02b.cjs" ../fresh-meshes --refine
node "$lab/check_uru_02b_mesh.cjs" ../fresh-meshes
node scripts/build_uru_02c_review.cjs ../fresh-meshes "$lab/mesh-data"
```

The selected project suite passed 446 Python tests. The browser smoke test covered the W yaw edit, center slices, arm 10 preview and a flagged arm 09 center carried into the section and articulated Lab. The automated Chrome launch aborted, so a complete browser download regression is outstanding. The archived files were checked locally. Some file headers, the URL query key and the export schema retain 02B identifiers for compatibility. Solver identity is V3.
