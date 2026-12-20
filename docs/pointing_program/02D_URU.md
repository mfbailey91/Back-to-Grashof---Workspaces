# Work 02D · Joint-limited URU reconstruction

The development comparison leaves both reconstruction methods experimental.
The [offline review](../../results/pointing_program/02d_uru/2026-12-17_work02d_review/index.html)
links the cutaways, source decisions, cell records and release gates. The
[Work 02C archive](../../results/pointing_program/02c_uru/2026-12-17_work02c_release_authoritative/manifest.json)
remains the point-solver reference. Its interactive fast mesh and serialized
refined mesh are separate comparators.

## Reference and reproduction

The implementation branch starts from clean commit
`7224bb72973600aa3d7a95a44724583a48551c7e` on `research/uru-02b`.
The extended preflight verified the kit, 311 archived release entries,
28 declared source hashes and 38 pruning-study entries. It replayed the
fast and refined mesh defects, 110,000 FK queries per mesh method, the hidden
transitions, the W ring and pitch controls, and the 220 historical rings.
The fresh baseline also reran the Python and JavaScript position ledgers,
the heading challenge, a focused 50-test Python suite and the archived
offline browser check. The archive's 446 selected tests are a historical count.
The 02D-focused suite passed 42 tests, including the tight Cartesian stress
replay and the retained position tests. New B estimates agreed with frozen
point decisions at all 28,800 four-ring replay queries.

The stage manifests record input and output checksums, commands,
environment, stage scope and source identity. Each stage writes a fresh
directory. Run the [02D entry point](../../scripts/run_pointing_work02d.py)
from the implementation checkout with the frozen reference checkout and
the extracted handoff kit.

```sh
PYTHONPATH=src MPLBACKEND=Agg python -B scripts/run_pointing_work02d.py baseline \
  --reference "$ref" --kit "$kit" --out "$run/baseline"
PYTHONPATH=src MPLBACKEND=Agg python -B scripts/run_pointing_work02d.py sections \
  --reference "$ref" --kit "$kit" --baseline "$run/baseline" --out "$run/sections"
PYTHONPATH=src MPLBACKEND=Agg python -B scripts/run_pointing_work02d.py pilot \
  --reference "$ref" --kit "$kit" --baseline "$run/baseline" --out "$run/pilot"
PYTHONPATH=src MPLBACKEND=Agg python -B scripts/run_pointing_work02d.py report \
  --reference "$ref" --kit "$kit" --baseline "$run/baseline" \
  --sections "$run/sections" --pilot "$run/pilot" --out "$run/review"
```

## Development cuts

| Case | Frozen comparator | Development evidence |
|---|---|---|
| Arm 10 hidden interior | All eight original grid corners are excluded. Fast and refined parity both miss the legal FK target. | Both methods find local inner estimates with independently replayable witnesses. B's radial cut includes the target. The blind cover of the entire fixed-height slice leaves its target cell open. |
| Arm 09 false bridge | Both meshes include the excluded midpoint between two reachable endpoints. | Both methods return inner, outer and inner estimates at the three positions. B brackets changes at heights 0.165577–0.165723 and 0.232548–0.233015. C retains separate wider brackets after reaching open midpoint evaluations. |
| W reentry | Reference signs along the fixed ray are NO, YES, NO, YES, NO. | Both methods reproduce the five tested decisions. B brackets four transitions around 0.44406, 0.71097, 1.64147 and 2.18083 units. C exhausts 65,536 joint boxes at five tight endpoints, including both ends of the first bracket [0.444062042236328, 0.4440628051757811]. |
| Arm 06 deceptive centers | 315 of 96,390 unique edge midpoints fail and implicate 607 faces. All centroids pass. | Independent point replay excludes the selected midpoint. The historical refined mesh remains ambiguous at that surface sample. |
| Arm 02 yaw crease | Refined centered grids have 14 and 13 excluded centroid samples at 52 and 76 divisions. | Across the same two resolutions, half-shifted rebuilds have 263 and 417 exclusions, while grids aligned on X have 14 and 29. Each phase is recorded separately. |
| Arm 10 narrow free wrist | The frozen face counts at 32, 40, 52, 72, 76 and 100 divisions are 0, 0, 0, 88, 0 and 132. | C finds a local inner estimate at every tested scale by using its free-wrist control. B's reviewed wrist reduction leaves this profile unsupported. |

For the blind arm 10 run, only the section height was fixed beforehand.
With a 32,768-tile budget and at most 96 angular tests per tile, B retains
an open cell at radial range `[2.765625, 2.76708984375]` and base-frame
azimuth `[-1.0500098493077212, -1.0492428589137786]` radians.
The nearby positive point is independently witnessed. Detecting it in the
whole section requires tighter resolution of the local yaw-stop image and
automatic coverage across the declared lattice phases.

## Methods and evidence

Track B removes the base rotation and tests every surviving connected
shoulder interval against the elbow interval. The distance extrema include
the four circular edge images and the planar inverse interior minimum.
The periodic yaw sum uses separate unions for inner and outer estimates.
The guarded cell math uses ordinary floating-point arithmetic. Cell
decisions carry a formal open state. An accepted point witness retains actual
legal joint lifts and two FK residuals.

Track C builds independent forward seeds and searches joint boxes by the
downstream-length displacement bound. It attempts a local parameterized
Krawczyk inclusion with three selected Jacobian columns. The free-wrist
control uses the distance range to the connected wrist-center set. The
recorded local enclosures are guarded estimates. Budget exits preserve
pending cells. Neither engine uses the other's discovery data.

The Pointing Lab treats position, the requested direction and full
coverage as separate questions. A verified missing heading excludes full
pointing even when reach is open. The finite mask remains a diagnostic.
Profile-specific proofs cover the empty W ±45° full set, the closed W ±60°
band, the W ±80° band and folded contact sphere, and the W nonnegative
half-pitch reflection. The existing five-stop and locked-zero exclusions
retain their applicability checks. See the [pointing derivations and test commands](URU_02D_POINTING.md).

## Disposition

| Gate | Scope and result |
|---|---|
| G0 Reproducibility | Pass for the pinned archive and recorded baseline replays. |
| G1 Evidence | Pass for the tested point, profile and client controls. Numerical cell classifications retain formal uncertainty. |
| G2 Discovery | Held. Local cuts pass their stated controls, while blind recovery across the required resolutions and phases remains incomplete. |
| G3 Engineering selection | Held. Development results have distinct work quotas. A matched-time frozen confirmation at both budgets is required. |
| G4 Quantitative volume | Held pending reviewed outward arithmetic, branch-complete enclosure replay and the required volume interval. |
| G5 Topology | Held pending resolution of open connections, contact events and boundary branches. |
| G6 Product integration | Pass for the development preview. Chrome reopened the standalone, review directory and extracted offline ZIP. Six cases passed OBJ, CSV and JSON replay and the articulated Lab round trip. The pointing-specific check also covers stale exports, one-ULP provenance and the Atlas 52-request/40-preview distinction. |

The five-stop profile has two experimental candidates and the
narrow free-wrist profile has a local C control. Both volume and topology
need their own acceptance evidence. Physical motion remains `NOT_RUN`.
