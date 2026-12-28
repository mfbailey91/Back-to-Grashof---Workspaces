# What was verified

**Reference tree** · `codex/pointing-six-families` at `c48dfd9ef38c2e7bb345f313b107a472b17e2d2a`. Tested 15 December 2026 with Python 3.14.0, NumPy 2.5.1, SciPy 1.18.0 and Node 24.24.0. The script names below refer to this package. The production paths refer to the reviewed checkout. The tests exercise the existing software and the separate research controls. No new continuation campaigns were started.

## Reproduce the main checks

With the package applied, run from the six-family tree. To run against an unmodified checkout, substitute the absolute path to the package's `docs/pointing_program` directory for `program`. The commands assume installed dependencies and Python plus Node on PATH.

```sh
set -eu
export PYTHONPATH="$PWD/src"
export MPLBACKEND=Agg
export PYTHONDONTWRITEBYTECODE=1
lab=docs/paper/interactive/pointing_lab
program=docs/pointing_program
out=$(mktemp -d)
export MPLCONFIGDIR="$out/mpl"
git rev-parse HEAD
python -c 'import grashof_workspace as g; print(g.__file__)'
python -m pytest -p no:cacheprovider -o addopts='' -q \
  tests/test_pointing_families_*.py tests/test_parameter_atlas_planar.py \
  tests/test_planar3r.py tests/test_l5_pointing_oracle.py \
  tests/test_l5_positive_control_geometry.py tests/test_spatial_v06_corpus.py \
  tests/test_spatial_v06_parent_local.py tests/test_spatial_v06d1_level_sets.py
for test in check_families_leaves check_extended_families_leaves \
  check_families_atlas check_families_sections check_family_workspace \
  check_workspace check_v2_pose
do
  node "$lab/$test.cjs"
done
node "$lab/check_math.cjs" "$out/pose.json"
python "$lab/check_source_fk.py" "$out/pose.json"
python "$program/verify_controls.py" --source
python "$program/limited_controls.py"
python "$program/c_polar_probe.py"
```

The operational checks in part 01 include a second archive-dependent replay procedure. The direct comparison in part 03 and the snippets in parts 07, 08 and the sources note are separate, short reproducibility experiments.

| Evidence | Observation | Boundary of the claim |
|---|---|---|
| Combined targeted Python run | 153 passed in 33.30 s | Includes the smaller subsets in chapters 01 and 07. This is a targeted run. |
| Existing analytical, section, mesh and pose checks | 34,290 section comparisons, ten frozen A workspaces, 30 workspace control classes, 14 controls and 80 properties passed | Exercises current saved and direct paths. An omitted isolated ring remains possible. |
| Baseline A poses | 3,984 verified by the project FK, max position error 1.09 × 10⁻¹⁵ | Existing construction and reference frames |
| Saved PA exports | 1,617 displayed samples and six transect rows reproduced byte-for-byte against their respective files | Requires original untracked archives. Existing measurements only |
| Marked Grashof | 20,736 ordered positive integer quadruples through length 12, 6,084 designated full, no disagreements with planar code | Includes ties. Proof in 05 covers positive real lengths |
| Embedded motions | 4,332 FK and virtual-frame checks over A/B/C, two geometries, two signs, 361 headings including seam. Largest error 9.46 × 10⁻¹⁶ or less | The A transverse loss had rank three instead of four at the specified pose |
| Joint stops | Five standalone test groups passed, including turn lifts, alternate postures, isolated rings, and contact | Selected stops only. Near-boundary trigonometry uses floating point |
| RUU and UUR | 194,250 B classifications agreed. C horizontal positive-offset check had 40,641 agreements. Five of 7,853 zero-offset comparisons unresolved | The unknowns lie on a tangent. See 03 for exact cases |
| C inclination proposal | 912 feasible and 76 excluded direction checks agreed with the current source equation | Fixed relative angle away from the predicted transition. No validated global search |
| Rotating prefix | 320 cases with 4,102 sampled wrist directions each. No sampled margin below the analytic minimum outside tolerance. Largest optimistic grid error 0.04921 length units | Sampling can miss the extremum. The proof of the ball is independent |
| Two-prefix construction | 1,024 full position and rotation queries verified with the original A FK, base transform and final roll. Largest error below 1.01 × 10⁻¹⁵ | Synthetic 7R, two opposite prefix values. No path or collision claim |
| Other small controls | 2,048 offset forward witnesses, 1,024 terminal rigid-transform identities, rail bounds on 72 geometries | These test the stated calculations. No device-specific models or performance study |

## 16 December implementation addendum

The 01A–05 implementation was exercised in the descendant worktree without a
commit, merge or push. A repository-wide run collected 1,096 tests. Excluding
only `test_stronger_from_candidate_preserves_192_steps`, whose fixed historical
output directory is read-only in the worktree sandbox, 1,094 passed and one
expected test skipped. The excluded contract passed with its generated output
redirected to `/private/tmp`; its SHA-256 was byte-identical to the preserved
gitignored file (`e99f7cf6bc40ba7263013a5bda424a82507451e06750354f4518c10d222b868a`).

| Release | New checks | Result and boundary |
|---|---:|---|
| [02 · URU limits](../../results/pointing_program/02_uru_limits/2026-12-16_work02_release/manifest.json) | 74 focused Python tests; 15 checksummed files | 02.1–02.3 pass. 02.4 is not certified and 02.5 returns are `NOT_RUN` |
| [03 · B/C exact sections](../../results/pointing_program/03_family_atlases/2026-12-16_work03_release/manifest.json) | 47 focused Python tests; 194,250 browser-source B comparisons; 8 checksummed files | Exact Cartesian-decimal B signs and C exact sections pass. Generic positive-offset C caps remain UNKNOWN |
| [04 · B/C limits](../../results/pointing_program/04_family_limits/2026-12-16_work04_release/manifest.json) | 91 focused Python tests; 8 checksummed files | Limited B/C source gates pass. Singular free-set/root exclusions remain explicitly UNKNOWN |
| [05 · planar embeddings](../../results/pointing_program/05_planar_slice/2026-12-16_work05_final/manifest.json) | 71 focused Python tests; 20,736 role controls; 4,332 source poses; 7 checksummed files | A/B/C embeddings and counterexamples pass. UI and yoke/offset continuation remain `NOT_RUN` |

The existing atlas, section, workspace, measured-leaf and robot Node suites
also passed after the new DOM-free B boundary module was added. All local
Markdown links, strict mypy checks over the changed source modules, Ruff and
`git diff --check` passed. Each release was independently regenerated in a
path containing spaces and compared byte-for-byte. These checks do not turn a
finite grid, event-root approximation, planar circuit or local trace into a
global spatial certificate.

## 16 December corrective-review addendum

The supplied independent review diagnostic first ran against the recorded old
behavior and passed 2 of 25 groups. After the 01A–05 corrections, the same
unchanged diagnostic passed 25 of 25. The current evidence is the
[fresh corrective bundle](../../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/manifest.json),
which includes the review inputs, complete logs, five component releases, a
48-file source archive, checksums and reproducible commands. The earlier release
directories were not edited.

| Corrective check | Result | Boundary |
|---|---:|---|
| Independent review diagnostic | 25/25 groups passed | The recorded baseline was 2/25; the review script itself is preserved unchanged |
| Focused Python source/export suite | 389 passed with `MPLBACKEND=Agg` | An earlier run reached 92% and then aborted when the macOS GUI backend initialized; it is retained as an environment failure, not a test failure |
| DOM-free Node controls | 194,250 B comparisons and all 81 exceptional-ring controls passed, with 01A exact-decision and record checks | Source-level browser logic only; this is not a visual browser pass |
| Static checks | Ruff passed; strict mypy passed over 170 source files | Implementation and release scripts covered |
| Fresh release replay | Rehearsal and final corrective trees compared byte-for-byte | New directory only; historical artifacts preserved |
| Corrective offline browser replay | `BLOCKED` | The approved browser surface rejected local-file control; no replacement screenshot or visual-inspection pass is claimed |
| Physical motion | `NOT_RUN` | Measured returns remain separate from analytical references and new numerical estimates |

The corrected implementation checks exact contacts, periodic seams, all
relevant branch records, unit rescaling, explicit counterexamples and the
free-limit or zero-perturbation limits. Passing local and sampled controls does
not make a global certificate. No commit, merge, push or history rewrite was
performed for this implementation.

## 16 December Work 02B addendum

The [review-corrected Work 02B release](../../results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_review_corrections_final/manifest.json)
was built from `research/uru-02b` without a commit, merge, push, reset or stash.
It retains the byte-identical section-0 probes, verifies and preserves the
independent review kit, and records the overlay manifest and patch hash. The
[earlier V2 release](../../results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_v2_lab_release/manifest.json)
remains unchanged as historical evidence. The corrective manifest is the
authority for final test, browser-capture and checksum totals.

The first checksummed corrective candidate remains preserved. Its direct visual
inspection exposed a presentation-only scope error in the custom $q_5=0$ view:
the empty full-pointing layer was correctly computed but called a five-stop
proof. The final package names the locked-pitch meridian proof and its offline
browser gate asserts that exact wording while rejecting the five-stop label.

| Work 02B gate | Result | Boundary |
|---|---:|---|
| Review position ledger | 22,349 `YES`; 135,938 distance `NO`; 98 `UNKNOWN` | Results at the 158,385 reviewed nodes only; the 98 refinement cases require outward-rounded bounds |
| Decision controls | Passed | Corrected signed yaw, literal locks, tangent endpoints, long terminal link, nested exclusion and exact contacts |
| Request provenance | Solver V2 | Authored decimals survive Lab, atlas, history and saved JSON; V1 evidence remains historical |
| Mesh release | 59 meshes for ten arms plus W | Exact references, constructive evidence and numerical tessellations remain separate |
| Thin physical control | Zero tested predicate violations at resolution 128 | Full-volume error 0.807186%; radial-heading lower bound 0.187007812253 exact and 0.186974957527 tessellated |
| Quantitative limited meshes | `BLOCKED` | No sampled node grid or triangle surface is a whole-cell, volume or topology certificate |
| Offline browser and static checks | See corrective manifest | The manifest records the fresh commands, captures, downloads and tool results without duplicating run totals here |
| Physical motion | `NOT_RUN` | No measured-return or continuous-path claim |

The exact theorem applies only to the recorded five-stop domains and proves an
empty full-pointing set, not empty reach. The smallest remaining mesh case is
arm 02: four unknown nodes, a 0.0068127862 confirmed/possible volume gap, two
centroids over the declared reach budget and 62 of 512 diagnostic centroids
classified direct `NO`. Resumption requires outward-rounded resolution of the
four wrist boxes and shifted/refined whole-cell reconstruction whose
all-vertex/all-centroid audits remove those violations. No sampled grid, finite
direction set or tessellated surface is treated as a global certificate.

## 17 December Work 02C addendum

The [Work 02C authoritative release](../../results/pointing_program/02c_uru/2026-12-17_work02c_release_authoritative/manifest.json)
was built over the unchanged reviewed head and uncommitted corrected 02B tree.
The attached patch matched every declared preimage and all 28 post-application
hashes. Earlier releases, both earlier 02C packaging candidates and both
attached review archives remain unchanged.

| Work 02C gate | Result | Boundary |
|---|---:|---|
| Selected Python suite | 446 passed with `MPLBACKEND=Agg` | The first unchanged run reached 98% before the macOS GUI backend aborted; that environment event is not a solver failure |
| Historical replay | 22,349 `YES`; 136,036 proved `NO`; zero `UNKNOWN`; zero disagreements | 158,385 supplied points only; the ledger is never read by the solver |
| Central sections | 288,596 `PARTIAL`; 194,632 `NONE`; zero position-open | 483,228 displayed samples with no volume weight |
| Positive controls | 8,000/8,000 valid witnesses across two seeds | Positive controls do not establish exclusion completeness |
| `FULL` challenge | 56,564/56,564 independently reconstructed headings; zero contradictions | Project direction solver returns 56,276 `YES` and 288 `UNKNOWN`; finite headings are not a sphere proof |
| Mixed challenge | 601 `UNKNOWN` of 5,973 | 490 symmetric-pitch, 66 partial wrist-yaw, 42 single-pole and 3 shifted-pitch cases remain open |
| Refined export | 59 OBJ files; 70/70 raw checksums reproduced | Full-precision replay excludes 1,858 of 734,164 limited-reach triangle centers |
| Quantitative mesh/topology | `BLOCKED` | The 0.253% failed-center rate is unweighted and is neither a volume error nor an interior guarantee |
| Dedicated offline 02C browser | Passed | Arm 09 refined atlas, exact `NO` section and articulated two-pane Lab round-trip; all 1,858 flagged centers downloaded; arm 06 clean control; zero network or console errors |
| Physical motion | `NOT_RUN` | Static configurations only; no collision, torque, load or continuous-path claim |

The smallest unresolved classification cluster is the three shifted-pitch
cases. It requires a branch-complete angular/contact proof or a verified
witness; `UNKNOWN` remains the only supported label meanwhile. The smallest
nonzero mesh defect is arm 10 with 11 excluded centers. Mesh resumption requires
signed-yaw-preserving extraction, yaw-crease cell splitting, local neighbor
refinement, shifted 52/76 comparisons and independent interior samples. A
global inward bias is not an acceptable repair, and no local trace or sampled
grid is promoted to a global certificate.

For a portable check with NumPy only, run `python verify_controls.py` without the source option and `python limited_controls.py` from this directory. With SciPy and the lab source also available, the inclination script compares against C's separate direction solver. Keep assertions enabled. The three scripts are review controls outside the production package.

## Remaining uncertainties

The source-fiber reconstruction is blocked. Numerical agreement on selected branches cannot certify that every component was reached. General joint-limit domains, collision, arbitrary skew chains, certified generic C boundaries and matched timing studies need further implementation. A zero-volume full set needs an event representation and a display convention. A finite successful sample does not establish continuous path lifting or every roll. The guide makes these limitations acceptance tests for the proposed work.

## Reader checks

The companion HTML contains the complete chapters and linked example controls. Its JavaScript was checked with a standalone test harness for six presets, both elbow signs and 361 integer heading values per preset. The layout could not be inspected in a live browser because local file previews were blocked. Open the saved HTML in a browser with JavaScript enabled for the controls. Equations and figures are embedded. The Markdown sources in the archive are an independent reading copy.
