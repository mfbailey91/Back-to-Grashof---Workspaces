# Pointing research program · implementation review through Work 05

**16 December 2026 · Decision — Request changes before using the releases as reference solvers**

Work 05's test for full planar heading agrees with the existing planar oracle. The three explicit embeddings work on the strict interior controls. The most consequential failures concern which motions the software labels as cranks, whether isolated rings survive atlas construction, and whether the limited solvers accept or exclude configurations correctly. Those failures affect the interpretation of the research.

**Basis.** I reviewed the modified and untracked files in `codex/pointing-program-01` at `c48dfd9ef38c2e7bb345f313b107a472b17e2d2a`. That commit alone contains the earlier six-family baseline. The current snapshot includes the Work 01A receipt, the Work 02–04 directories ending in `_release`, and the Work 05 directory ending in `_final`. I made no project edits, commits, pushes or continuation runs. The reviewed worktree is `/Users/mikebailey/.codex/worktrees/pointing-program-01/Back-to-Grashof---Workspaces`. Family modules are under `src/grashof_workspace/pointing_families/`, record validators under `src/grashof_workspace/pointing_program/`, and JavaScript under `docs/paper/interactive/pointing_lab/`.

## Findings that affect the research

### 1 · Work 05 assigns global rotation to a local pose — P1

For $(a,b,c,g)=(1,0.8,0.3,2)$, the linkage assembles at $\theta=0$ with wrist radius 1.7. At $\theta=\pi$ it needs radius 2.3, exceeding the maximum 1.8. Its Grashof index is −0.5. A full turn is impossible. The production record correctly sets `designated_full=False` and leaves winding unset. It also labels the inversion `TERMINAL_CRANK`. For each of A, B and C, **both** individual elbow solutions at zero heading report `planar_winding=1`.

I compared the production record against `classify_planar` over all ordered integer quadruples in 1–12. The original 20,736-case control uses a separate short formula, so exercising the actual record fields matters.

| Check | Observed |
|---|---:|
| Full-heading decisions matching the planar oracle | 20,736 / 20,736 |
| Full terminal-heading cases | 6,084 |
| Crank or double-crank labels on cases without full heading | 2,970 |
| Of these, assemblable with negative Grashof index | 2,340 |
| Of these, unassemblable | 630 |

The ten release examples do not exercise this false crank combination. The release's 36 main lift rows use a strict full-turn fixture, where analytical winding is supported. Their validity does not extend to every input of the lift API. The exported motion-return category correctly remains `NOT_RUN`.

**Repair.** Check assembly, degeneracy and Grashof class before assigning inversion names. Use the record's strict whole-turn test for winding, or attach winding solely to an identified circuit. Retain local regularity as its own field. Distinguish analytical winding from measured return throughout.

**Source** — `planar_slice.py` lines 137–147, 180–199, 322 and 384. Compare `scripts/run_pointing_work05.py` lines 194–213 and 272–313 with `docs/pointing_program/verify_controls.py` lines 214–222.

### 2 · Work 03 loses isolated rings even when the point test is exact — P1

For B (RUU), the inner equatorial full-pointing condition gives $r^2=a^2+c^2-b^2$. I enumerated all 1,728 positive integer triples in 1–12. Restricting to $0<r^2<\min(a^2,c^2)$ leaves **81** triples with a strictly interior exceptional ring, away from the origin and the branch switch. Both implementations recovered **11**. All 70 missing radii are irrational. This diagnostic covers that specific family of isolated rings. It is not a frequency estimate for general queries.

| Arm | Expected feature | Observed |
|---|---|---|
| $(5,7,5)$ | Equatorial rings at 1 and 7 | Both recovered |
| $(0.5,0.7,0.5)$ | Same geometry, scaled rings at 0.1 and 0.7 | Only 0.7 recovered |
| $(3,4,3)$ | Inner exceptional ring at $\sqrt{2}$ | Missing from the ray. The exact Cartesian point $(1,1,0)$ is FULL. |

The event generator takes a floating square root and the point classifier reinterprets the rounded result as an exact decimal. An irrational root cannot pass that exact equality test. A denser grid cannot repair this loss. Keep the squared root and branch conditions with each event, determine membership algebraically, and round only for the displayed coordinate. Test both Python and JavaScript.

A second inconsistency occurs for $(0.1,0.2,0.1)$ at $(0.2,0,0)$. The point is FULL and the physical configuration $(0,0,0,\pi,0)$ realizes $-x$, yet the B direction routine says NO.

**Source** — `b_atlas.py` lines 243–259 and 367–414, `families_b_atlas_exact.js` lines 222–264.

### 3 · Works 02 and 04 give contradictory physical-limit decisions — P1

**Work 02, closed seam.** For A with lengths $(1,1,0.25)$, target $(1,0.25,0)$, yaw $[-0.5,0]$ rad and free elbow, the sphere routine says NONE. The same code verifies $+y$ and excludes $-y$. The correct answer is PARTIAL. The closed endpoint at $2\pi$ is lost when it is compared to zero. Give intersection, containment and point membership the same periodic endpoint convention.

**Work 02, invalid witness.** With the same lengths, target $(1.25,0,0)$, request $+x$ and only yaw constrained to $[10^{-12},0.5]$, the inverse returns YES with yaw zero. The supplied profile's own literal admission check returns false. Exact geometry requires yaw zero or $\pi$ modulo a turn. A search tolerance must not enlarge a physical stop.

**Work 02, folded and unrestricted limits.** For $(1,1,2^{-54})$ at $(2,0,0)$ the exact $-x$ wrist radius is $2+2^{-54}$. The 01A result is PARTIAL / NO. The two-stop and general Python paths accept the excluded request and the two-stop sphere is FULL. Near the equal-link fold, $1+\cos q_3$ also rounds to zero and erases a nonempty radius interval. Use factored distances and the half-angle form of the elbow radius.

**Work 04, unreachable target accepted.** At $(a,b,c)=(1,1,0.5)$, $p=(2.5,0,10^{-8})$, $d=+x$, the required wrist radius squared is $4+10^{-16}>4$. Work 03's exact B classifier returns NONE. Both Work 04 solvers with free travel return YES. A small FK residual alone cannot override the strict shell exclusion.

**Work 04, admissible roots rejected.** Set $r$ to the binary64 predecessor of 1.5 and lengths to $(1,0.5,0.25)$. I computed the two-circle angle with a factored half-angle formula and verified the following witnesses through production FK and literal stop checks. The script prints the joint tuples.

| Family | Target and request | Sole stop, radians | Result | Witness position residual |
|---|---|---|---|---:|
| B | $(r+0.25,0,0)$, $+x$ | $q_1\in[10^{-9},10^{-7}]$ | NO | $3.76\times10^{-24}$ |
| C | $(r,0,0.25)$, $+z$ | $q_5\in[-\pi/2+10^{-8},-\pi/2+5\times10^{-8}]$ | NO | $2.78\times10^{-17}$ |

Resolve the triangle dimension from signed squared gaps before evaluating angles. Preserve both branches until equality is established. An unresolved root count must block an exhaustive NO. Enforce ideal-set containment, literal witness admission and free-travel recovery across implementations.

**Source** — `limited_a.py` lines 216–225, 298–311, 407–415, 482–506. `limited_a_inverse.py` lines 149–150, 194, 234–251. `limited_b.py` lines 435–478, 660–669. `limited_c.py` lines 395–406, 434–475.

### 4 · Other boundaries still change the physical answer — P1

| Area | Reproduction and consequence | Source |
|---|---|---|
| 01A radial target | At $(1,1,0)$ and radius 2, changing the azimuth from 0° to 90° should preserve FULL. Passing the lab's Cartesian conversion to the production predicate changes FULL to NONE. | `v3_base.js` line 22, `pointing_math.js` lines 94–100, 194–198 |
| 01A direction copy | $(1,0.25,1)$, $p=(-0.75,0,0)$, $\lambda=90°$, $\beta=45°$. A direction object gives YES, its copied array gives NO. The copy loses the uncertainty metadata. | `v3_base.js` line 23, `pointing_math.js` lines 257–280, 341–349 |
| 01A closed arc | $(0.5,0.25,0.25)$, $p=(-0.75,0,0.25)$, $\lambda=0$. The interval ends at $2\pi$ but membership excludes both 0 and $2\pi$. | `pointing_math.js` lines 446–452, 564–567 |
| 03 C sections | $(1,1,0.5)$ at axial height 1.50000000000001 returns FULL although $-z$ requires more than 2. The exact zero-tool contact $(0.2,0.3,0)$ at height 0.5 raises ValueError. | `c_sections.py` lines 192–194, 234, 303–322 |
| 05 tilted section | $p=(10^{-10},0.75,0)$, $c=1$, normal $+y$. The function returns both squared extrema as 1.5625. Their actual values are $1.5625+10^{-20}\pm2\times10^{-10}$. Computing the projected length by subtracting nearly equal squares loses the entire variation. | `planar_slice.py` lines 423–428 |
| 05 distinct elbows | $(1,0.5,0.5)$ at a target radius one binary64 step below 2 and heading zero. Both distinct elbows are collapsed into OUTER_WRIST. | `planar_slice.py` lines 284, 310–320 |

For authored values, preserve the input representation that defines the question. For a derived target, preserve its radius and the numerical provenance of the rotation. Use a direct in-plane projection or cross product with justified error bounds. Reserve equality for established contacts. Show UNKNOWN where arithmetic cannot settle the comparison.


### 5 · Evidence can pass validation without answering its query — P2

The released directories all passed their checksum checks. The following mutations were made in memory only. They test what the pipeline would catch in the next release.

| Test | What passed | Required check |
|---|---|---|
| 01A pose substitution | I replaced the opening $+y$ witness ID and pointer in both categories with those of C1 $+x$. The artifact validator accepted the unrelated real pose. | Bind the pose to the query, geometry and direction. Rerun source FK on the referenced angles. See `records.py` lines 1003–1026. |
| Work 02 empty record | I removed both arrays of cases while leaving the query list intact. Parsing still succeeded. | Enforce required query coverage and category-specific payloads. Make a skipped query explicit. See `limit_records.py` lines 168–195. |
| Work 04 branch count | The eight-branch control accepts a YES even when its accepted solutions are reduced to one. The exporter prints PASS for the eight-branch gate. | Check the expected branch identities, uniqueness, literal stops and FK. Fail export if one is lost. See `scripts/run_pointing_work04.py` lines 599–612 and 709–718. |

**Further corrections to the evidence**

- **01A area.** For $(1,0.5,0.5)$ and $p=(1.99,0,0)$ the exact area fraction $299/39800$ falls outside the reported interval $[0.007512562814070366,0.007512562814070368]$. Padding the final result by one floating-point step fails to cover upstream subtraction error. Bound the calculation from the input or use exact fractions when possible. Also allow a nonempty PARTIAL singleton to have exact zero measure. See `pointing_math.js` lines 403–410 and `records.py` lines 671–672.
- **01A documentation.** In `CASE_TABLE.md` line 25, the opening plane's first arc should end at $\arcsin(7/9)$, with the next arc beginning at $\pi-\arcsin(7/9)$. The printed total measure is correct. The linked derived-plane image shows the small-tool 60° case and the fallback image uses radius 1.68. Neither establishes the specific unresolved $\lambda\in[-10^{-16},10^{-16}]$ case. Compare `check_uru_hardening_browser.cjs` lines 84–107.
- **Work 02 calibration.** With sign −1 and physical domain $[0,1]\cup[3,4]$, selecting a lift of $2\pi-1$ gives physical angle 1. It reports component 1 with no active upper bound. It belongs to component 0 at its upper bound. Map sorted source components back to their physical indices. See `limits.py` lines 216–229, 268–272 and 298–313.
- **Work 05 replay.** The 36 lift rows rely on the exporter's embedded geometry, target and plane angle. Include a resolvable query ID or those inputs on every row. Compute release gates from the asserted cases, including inversion and winding. See `scripts/run_pointing_work05.py` lines 272–313 and 485–490.
- **Work 05 array ownership.** The tilted-plane helper normalizes its input in place. A caller's NumPy vector $(0,2,0)$ becomes $(0,1,0)$ and a read-only vector raises an exception. Normalize a private copy. See `planar_slice.py` lines 415–423.

## What the research can support

**The marked planar criterion survives review.** For positive members in cyclic order $g,a,b,c$ with $g$ grounded, ask whether $c$ takes every heading relative to $g$. The wrist conditions are

$$
\lvert g-c\rvert\ge \lvert a-b\rvert,\qquad g+c\le a+b.
$$

For an assembled four-bar this is equivalent to a nonnegative Grashof index with a shortest member in $\{g,c\}$, including ties. At equality, a set of feasible headings alone does not settle regular traversal or winding.

**The strongest spatial result is specific to URU.** In A, the vertical plane containing the target also contains both extreme wrist directions. The proximal chain covers all intermediate wrist radii and the distal universal joint realizes the requested heading. That makes full coverage of this particular circle equivalent to full pointing on the sphere for the ideal, unrestricted model.

The most informative control uses $(1,1,0.5)$ at $P=(0.25,0,0)$. Both planar margins are strictly positive. Request $d=(1/2,0,-\sqrt{3}/2)$.

- **B (RUU)** has every heading in the horizontal circle. This request puts the wrist on the vertical axis. Its squared distance to every shoulder center is $19/16$, whereas $b^2=1$. B excludes the request.
- **A (URU)** realizes that direction. On both elbow signs the fixed-position section Jacobian drops from rank four to three. The explicit planar motion still exists. A continuation run stopping here would not establish a physical endpoint.
- **C (UUR)** has a separate off-axis counterexample. With the same lengths, take $P=(1.99-56/113,7.5/113,0)$ and $d=(-112,15,0)/113$. Its vertical target plane has full heading, yet the spatial polynomial excludes this direction with a positive lower bound of 0.030453. A admits it.

These examples separate planar rotation, spatial pointing and regular continuation. They rule out transferring the same four-length test to all three architectures without additional geometric information. The general classification and any priority claim remain open.

## Delivery status by work item

| Work | Demonstrated on the released controls | Remaining scope |
|---|---|---|
| 01 and 01A | Opening sphere $8/9$, selected circles 282.115° and 360°, C1–C3, inner and outer contact triplets, previous false-full control, saved replay | Correct derived-coordinate handling, closed arcs, area bounds and query binding |
| 02 | 02.1–02.3 shared physical domains, two-stop cases and regular inverse including alternate wrist posture | 02.4 certified adaptive bounds and 02.5 physical-motion study are deferred |
| 03 | 03.1–03.3 comparator checks, Python and JavaScript B predicates, zero-tool, axial and equatorial C controls | 03.4 generic positive-offset C cap coverage, 03.5 lab integration and 03.6 reconstruction are deferred |
| 04 | 04.1–04.2 limited B pitch and base cases, C terminal-hinge filtering on the same root | 04.3 profile-aware lab and 04.4 D/F/G comparisons deferred. Some singular roots remain UNKNOWN |
| 05 | 05.1–05.2 marked records, A/B/C embeddings, rotated B frame, six preserved legacy hashes and the source counterexamples from 05.5 | 05.3 parameter plot, 05.4 changed yoke or offset and the integrated exit check are outstanding. Measured return remains NOT_RUN |

Treat the skipped work as documented scope. The findings above concern code in the delivered scope.

## Recommended order of repair

1. **Work 05 semantics.** Keep all 20,736 correct full-heading decisions. Require zero contradictory crank labels and no local winding guarantee on the partial-turn example. Include tied, zero-length, nonassembling and near-contact cases.
2. **Work 03 event geometry.** Recover 81/81 exceptional rings in both languages and preserve the same event types under rescaling. Require point, ray and direction results to agree at the exact event.
3. **Shared numerical decisions.** Use signed distance gaps and stable triangle constructions across A, B and C. Require free profiles to recover ideal decisions, every accepted lift to satisfy the literal domain, and every exhaustive exclusion to account for all branches. Run the listed rotation, fold, seam and tangent cases.
4. **Release checks.** Reject the altered evidence, export replayable inputs and derive PASS from tests of the named claims. Regenerate to fresh directories, compare reviewed changes and preserve the previous releases. Capture the implementation in a reproducible Git revision or archive.
5. **Then resume the plot and physical experiment.** Start with one independently reconstructed yoke-clock or axis-offset variant that changes physical geometry. Record signed turn, return, rank loss, unvisited components and unresolved arcs. Independent analytic work on 06 can proceed without treating these solvers as reference data.

## Verification and replay

I used Python 3.14.0 and Node 24.24.0. The targeted Python suite passed **366 tests in 71.42 s**. Ruff, mypy over 166 source files, the local Markdown link checks and `git diff --check` passed. I did not rerun the entire repository suite.

- All 188 listed checksums verified across the five releases, respectively 150, 15, 8, 8 and 7. I independently regenerated Works 02–05 into fresh paths containing spaces. Each directory was byte-identical to its release. Work 02 used the captured baseline snapshot. Repeated output establishes reproducibility for these fixtures.
- The Node checks covered the 01A hardening cases, URU methods, general math, v2 poses, workspace, B atlas and the Work 03 baseline. The B comparison grid passed 194,250 checks. A grid rarely lands exactly on an isolated ring.
- Production FK verified 3,984 generated JS poses and six saved browser poses, with maximum position errors of $1.09\times10^{-15}$ and $4.48\times10^{-16}$ respectively. Existing archives reproduced 1,617 displayed samples and six transect rows byte-for-byte. No new physical trajectory study was run.
- Work 05's 4,332 source checks exercise the supplied construction. I separately called the actual `planar_lifts` API on 2,166 strict interior poses, spanning A/B/C, both signs and 361 headings. The maximum position or direction residual was $8.01\times10^{-16}$.
- Chrome aborted at launch during the fresh Playwright run. The slider and copied-direction findings use the production JavaScript functions and the lab's conversion in Node. The saved poses were rechecked. Live rendering and interaction remain unverified.

### Reproduce the review

Use the project environment with Node on PATH. From the implementation worktree, point the first command to the downloaded script. It can also take an explicit worktree root as its first argument. The script uses the current files plus the 01A and 02 release records. It edits neither the project nor the records.

```sh
python -B /path/to/review_pointing_01a_05.py
PYTHONPATH=src python -B -m pytest -p no:cacheprovider -o addopts='' -q -rs \
  tests/test_pointing*.py tests/test_parameter_atlas_planar.py tests/test_planar3r.py \
  tests/test_l5_pointing_oracle.py tests/test_l5_positive_control_geometry.py \
  tests/test_spatial_v06_corpus.py tests/test_spatial_v06_parent_local.py \
  tests/test_spatial_v06d1_level_sets.py
```

The first command deliberately exits 1 when a discrepancy is detected. Its 25 targeted groups include two positive controls and 23 reproductions of problems selected during review. Several concern the same underlying issue. Their ratio is not an estimate of accuracy. The regular test suite is a separate command.

### Reviewed manifest fingerprints

These SHA-256 digests identify the releases despite the uncommitted source state. The paths are relative to the reviewed worktree.

```text
7a982cbfe772517f6217f3aa99a0e53c24c82e46c7ad067e281d70999d161f79  results/pointing_program/01a_uru_hardening/2026-12-16_work01a/manifest.json
13aa79e9aaa951c000ad34ccdef4d0bd4643539f47df474b80b794b74f571284  results/pointing_program/02_uru_limits/2026-12-16_work02_release/manifest.json
88de28fab83c124792c5674727a4a718a1765d2cc4d3fd5a47529b2e94f77528  results/pointing_program/03_family_atlases/2026-12-16_work03_release/manifest.json
4846e513837b6cbd79e36b2676e515557578fe4478dfb9144c497e792ca6afa3  results/pointing_program/04_family_limits/2026-12-16_work04_release/manifest.json
ab4a7b04ea9b60a3bb109cd3e04251c73936810e45efcaac62f58ed5d189c340  results/pointing_program/05_planar_slice/2026-12-16_work05_final/manifest.json
5554637d938078489d341f32a92fb877e2d6fee0eee7250d8ff7350c8a23c8c3  review_pointing_01a_05.py
```

### Diagnostic output on the reviewed tree

```text
FAIL 01A fixed-radius rotation | ['full', 'none']
FAIL 01A rotated contact after copying | ['yes', 'no']
FAIL 01A closed seam | [False, False]
FAIL 01A area enclosure | (0.007512562814070366, 0.007512562814070368, 'exact 299/39800')
FAIL 01A rejects mismatched pose | C1 +x witness substituted for opening +y in memory
FAIL 02 closed yaw seam | ['NONE', 'YES', 'NO']
FAIL 02 unrestricted recovery | {'01A': ['partial', 'no'], '02': ['FULL', 'YES', 'YES']}
FAIL 02 literal yaw stop | ('YES', 0.0, False)
FAIL 02 folded radial image | ('NONE', (ClosedInterval(low=0.0, high=0.0),))
FAIL 02 negative calibration | AdmissibleLift(source_angle=-1.0, physical_angle=1.0, turns=-1, component_index=1, active_lower=False, active_upper=False)
FAIL 02 rejects empty evidence | removed both case arrays in memory
FAIL 03 B isolated rings under unit scaling | {'Python': [[1.0, 7.0], [0.7]], 'Node': [[1, 7], [0.7]]}
FAIL 03 B strict interior rings, integer lengths 1..12 | {'Python found': 11, 'JS found': 11, 'expected': 81, 'irrational_misses': 70}
FAIL 03 B full set implies contact heading | ['FULL', 'NO']
FAIL 03 C outer exclusion | FULL
FAIL 03 C zero-tool vertical contact | Target does not form the proximal triangle
FAIL 04 global reach upper bound | ['NONE', 'YES', 'YES']
FAIL 04 B distinct roots | {'decision': 'NO', 'q_rad': (1.2166747166629524e-08, -3.650024149988857e-08, 0, 2.4333494333259047e-08, 0), 'position_error': 3.7640938619934464e-24, 'direction_error': 1.1102230246251568e-16}
FAIL 04 C distinct roots | {'decision': 'NO', 'q_rad': (0, 1.2166747166629524e-08, 0, -3.650024149988857e-08, -1.5707963024614022), 'position_error': 2.7755575615628914e-17, 'direction_error': 1.255351202064677e-16}
PASS 05 full-heading predicate | {'tested': 20736, 'full': 6084, 'disagreements': 0}
FAIL 05 inversion labels | {'false_crank_labels': 2970, 'unassemblable': 630}
FAIL 05 local lifts do not imply a circuit | {'designated_full': False, 'record_winding': None, 'lift_windings': {'A': [1, 1], 'B': [1, 1], 'C': [1, 1]}}
FAIL 05 tilted plane spans both sides | TiltedCircleInterval(minimum_wrist_squared=1.5625, maximum_wrist_squared=1.5625)
FAIL 05 just inside outer contact | ['OUTER_WRIST', 'OUTER_WRIST']
PASS 05 strict interior lifts | {'poses': 2166, 'max_position_or_direction_residual': 8.005932084973442e-16}
Passed 2 of 25 targeted diagnostic groups.
```
