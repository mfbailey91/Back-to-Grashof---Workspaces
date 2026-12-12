# Six-family Pointing Lab implementation review

**Review date** December 12, 2026

PL-ABCDFG is complete for the stated implementation controls. The shared offline
lab opens with A and adds the F and G source arms, workspace sets, normalized
parameter sections, and independently checked source-derived motions. The
numerical evidence supports local component results. Parent-wide numerical
reconstruction remains unresolved.

Open the [offline lab](../../docs/paper/interactive/pointing_lab/v2.html) or the
[implementation index](../../docs/paper/interactive/pointing_lab/FAMILY_IMPLEMENTATION_INDEX.md).
The [phase receipt](PLAN_STATUS.md) and [machine-readable review](review.json)
record the implementation and research dispositions separately.

## Comparison and acceptance

| Family and source order | Direct workspace result | Admitted child and evidence |
| --- | --- | --- |
| A · U–R–U | Existing exact radial bands and square bipyramid reference | Preserved UURU controls and V2 route |
| B · R–U–U | Exact finite-extrema meridional criterion, including full, partial and unreachable controls | Preserved URUU full return and partial open trace |
| C · U–U–R | Exact implicit direction criterion. Workspace view retains a certified inner/outer envelope and unknown cells. A feasible target inside the A/D ideal envelope has a missing direction. | Preserved UUUR full return and partial open trace and local certificates for this ordered C construction |
| D · S–R–R | Exact radial bands match A at equal lengths and target | Preserved USRR full return and partial open trace and a matched A preset |
| F · R–S–R | Exact target and direction sets match B at equal ordered lengths and Cartesian target. F has its own physical inverse and explicitly handles a zero base. | Independent URSR full/partial returns. Full control has unit-magnitude pointing winding. Partial control has zero winding and about 4.094 rad span. |
| G · R–R–S axial | Exact ordinary position set. With positive a and c, full-pointing set is empty. With a=0, b=c and c>0, the origin is an isolated full point. With c=0, the wrist surface is the full set. | Independent URRS regular partial return. Fixed-section pointing consists of two isolated directions. An analytic roll and the measured return each visit one of the two. |

The family guide preserves geometry order, roles, axis conventions,
closure transforms, dimensionless query maps and matching controls. For B,
C, F and G, the descriptor keeps signed target height. The plots expose cuts
through this descriptor. A and D retain the four-radii and square-bipyramid
representations. The G gallery shows workspace reachability separately from
the full-pointing strata. Exported G geometry preserves surface and point
dimension. The limb renderer displays the five source axes, physical joint
groups, tool and virtual ground, workspace overlays, the direction sphere,
and linked section controls. See the [family guide](../../docs/paper/interactive/pointing_lab/FAMILIES.md),
[F derivation](../../docs/theory/POINTING_FAMILY_F.md),
[G derivation](../../docs/theory/POINTING_FAMILY_G.md),
[F plates](../../docs/paper/interactive/pointing_lab/workspace_atlas/family_plates_six/F-comparison.pdf),
[G plates](../../docs/paper/interactive/pointing_lab/workspace_atlas/family_plates_six/G-comparison.pdf),
and [motion companions](../../docs/paper/interactive/pointing_lab/family_captures_six/README.md).

## Measured scope

At G's regular target `(1.7, 0.2, 0.2)` with lengths `(1, 0.6, 0.3)`,
the physical position, task and fixed-section ranks are 3, 4 and 4. Both
measured rays return with zero β winding and unit-magnitude α winding.
The observed β span is at most `1.633e-9 rad`. G's exact signed β roots
are `0.84106867057` and `1.55497292056 rad`. The measured cloud is within
`8.99e-10 rad` of the first root. The second root is `0.71390425 rad`
from that cloud. The strict direct equality query excludes 30 of 192 raw
rounded measured headings. All 192 pass the independent measured-lift
checks and the `2e-9 rad` exact-root proximity comparison. The lab keeps
both diagnostics visible. The 129-frame analytical roll has constant
pointing and a distinct provenance record.

F's finite measured sample clouds have circular Hausdorff distances
`0.02453 rad` and `0.01933 rad` against their exact full and partial
sections. The 1° proximity grid uses a `0.05 rad` radius. It reports six
false-positive proximity bins for F partial and G regular. The raw equality
and isolated-point comparisons govern interpretation of the G section.
The analytical chart union is established from the ordered source/child
coordinate maps, including compatible lifts at poles. Numerical replay
is `LOCAL_ONLY`. See the [map and return proof notes](../../docs/theory/POINTING_FAMILIES_EXTENDED_LEAVES.md),
[section comparisons](leaves/section_comparisons.json), and
[analytic roll record](leaves/G-analytic-roll.json).

The separate [job ledger](leaves/ledger.json) carries six earlier B/C/D
jobs and records three allocated F/G attempts, each returned on its first
attempt. Per-attempt limits were 192 steps per ray, 90 seconds, and
524288 KiB RSS. The three workers used 4.237051 CPU seconds and at most
106640 KiB RSS. Capture, verification and the analytic roll used zero
continuation jobs. No unresolved attempt was dropped. The unvisited G root
and the missing all-component numerical census remain visible.

## Verification

- The supplied ZIP and five companion files matched their internal
  manifest. The standalone fixture check passed with maxima `1.59e-14`
  for position, `5.32e-14` for unit direction and `4.26e-10` for the
  finite-difference Jacobian. See the [baseline record](baseline.json).
- All 106 native family and focused SF4 unit tests passed. Ruff, strict Mypy
  across 154 source files, Markdown links, and `git diff --check` passed. The existing archived B/C/D child geometries
  kept their exact identities and the section comparison JSON regenerated
  byte-for-byte for both evidence sets.
- Offline Chromium tests checked A before and after, navigated all six
  routes, and checked representative overlays, axes, articulation,
  camera/parameters, workspace strata, source-lifted playback and file
  downloads. The two new galleries verified all 20 rows and 14 artifacts.
  The standalone browser verification checked 11 interactive F/G poses
  and 248 capture poses through independent Python FK. Acceptance bounds
  are `1e-8` for position and direction and `5e-14` for link length.
- Deterministic browser-side checks made 34,290 directed-section comparisons
  plus tangency, thin arcs, off-plane and C/D controls. Independent replay
  compared 772 numerical samples and the separate 129-frame analytic roll.
  Recorded worst numerical FK discrepancies were `1.43e-10` position and
  `8.08e-11` direction. The F/G arm, section and workspace figures were inspected
  as Chromium captures and as print plates.
- The original A/B/C/D assets and evidence kept their bytes. All 521
  historical saved-run hashes matched their previous audit manifest.
  This isolated branch was tested locally. Hosted CI and the full research
  campaigns were outside this verification scope.

```sh
export PYTHONPATH=src
lab=docs/paper/interactive/pointing_lab
out=$(mktemp -d)
python results/pointing_families_six/CHECK_ANALYTICAL_CONTROLS.py.txt
python -m pytest -p no:cacheprovider -o addopts='' -q tests/test_pointing_famil*.py \
  tests/spatial_fourbar_solver/test_rank_and_chart_controls.py \
  tests/spatial_fourbar_solver/test_directed_loop_contract.py \
  tests/spatial_fourbar_solver/test_reduced_s_center.py
ruff check --no-cache .
mypy src
python scripts/check_markdown_links.py
node "$lab/check_families_atlas.cjs"
node "$lab/check_families_sections.cjs"
node "$lab/check_families_robot.cjs"
node "$lab/check_family_workspace.cjs"
node "$lab/check_families_leaves.cjs" > "$out/bcd-sections.json"
node "$lab/check_extended_families_leaves.cjs" > "$out/fg-sections.json"
cmp "$out/bcd-sections.json" results/pointing_families/leaves/section_comparisons.json
cmp "$out/fg-sections.json" results/pointing_families_six/leaves/section_comparisons.json
node "$lab/check_v2_browser.cjs" "$out/a"
node "$lab/check_families_browser.cjs" "$out/abcd"
node "$lab/check_families_six_browser.cjs" "$out/six"
node "$lab/check_extended_family_gallery.cjs" "$out/gallery"
python scripts/verify_pointing_family_browser.py "$out/six/browser-poses.json" --families F G
git diff --check
```

A local Chromium and Playwright installation are needed for the browser
commands. Set `PA_POINTING_PLAYWRIGHT` and `PA_POINTING_CHROME` if they
are installed outside the default locations. The motion and plate READMEs
give the capture commands. The review bundle records the clean delivered
commit and tree and the separately identified runtime snapshot.

## Provenance and retained gates

The branch `codex/pointing-six-families` starts at `37f2ccaa4a2b`
(tree `27f90987b37e`). This is the clean descendant of the V2 checkout
named in the packet at `43d6745222d0` and includes the completed A–D parity
work. The tested lab runtime and galleries are from `fa58c2bcbf5d`
(tree `1781552dbfe0`). The motion asset audit is at `8dac718d069c`.
The [baseline](baseline.json), committed source
hashes in both capture manifests, and the exported review manifest
provide the bytes and identities used for those checks.

The earlier pointing-first and PA-04 reviews dated December 11 informed
the choice of a direct family control before any new parameter-neighbor
research. The six-family extension uses the same separation of source
kinematics, fixed-position closure and verified mechanism evidence. The C
bounds and its discriminating witness remain in scope, while E, off-axis
RRS, extra dimensional studies and 6R orientation are deferred. The L5
ledger stays `parent_incomplete` and L6 stays `scaffold_only`. The prior PA
and H13 dispositions still apply. See the [science ledger](../../docs/CURRENT_STATUS.md),
[parameter progression](../../docs/research/PROGRESSION_TO_PARAMETER_SPACE.md),
[planar-spatial bridge](../../docs/theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md),
[fixed-position formulation](../../docs/theory/FIXED_POSITION_KINEMATIC_DECOMPOSITION.md),
[decomposition ladder](../../docs/theory/DECOMPOSITION_LADDER.md),
and [ADR-047 and ADR-049](../../docs/reference/DECISIONS.md).

The F/G set constructions and their rank or degeneracy arguments are
project derivations. Background references cover serial-chain FK and
Jacobians, linkage closure and real-root tools. [Lynch and Park, *Modern Robotics*](https://modernrobotics.northwestern.edu/nu-gm-book-resource/),
[Murray, Li and Sastry, *A Mathematical Introduction to Robotic Manipulation*](https://www.cds.caltech.edu/~murray/books/MLS/),
[McCarthy and Soh, *Geometric Design of Linkages*](https://link.springer.com/book/10.1007/978-1-4419-7892-9),
[Basu, Pollack and Roy, *Algorithms in Real Algebraic Geometry*](https://link.springer.com/book/10.1007/3-540-33099-2).
