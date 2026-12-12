# Offline Pointing Lab parity review

Baseline `0535978f4f61b74e916f536957d46fd8d850d337`.
The [implementation index](../../docs/paper/interactive/pointing_lab/FAMILY_IMPLEMENTATION_INDEX.md)
covers this update and the original family work. The
[pane-by-pane plan](../../docs/paper/interactive/pointing_lab/FAMILY_PARITY_PLAN.md)
records the reference controls and validation criteria. The
[machine-readable receipt](parity_status.json) records the test and asset counts.

## Implemented and exercised

| View | B, C and D parity |
| --- | --- |
| Physical arm | Articulated 5R facsimile and parallel link/axis view, joint-group selector, actual housing-axis toggle, two housing styles, independent transparent reachable and full overlays, and verified heading or position references |
| Decomposition | Four coordinated stages from five physical revolutes through the frozen-λ child, plus source-verified saved replay and closure/rank readouts |
| Four normalized radii | Ordered length glyph and the full family query descriptor, with separate physical radius and signed height |
| Square bipyramid | Fixed-arm trajectory, direct-status target marker, change-point overlay, horizontal or along-line plane, follow/manual height, and face-on cut |
| Recovered workspace | Section, analytical or bounded mesh and independently sampled Cartesian mesh. Region selection, cutaway, wireframe, mesh build, OBJ, MTL and provenance JSON |
| Pointing | Shaded orbitable sphere, directed section, angle strip, sample overlays, exact contacts when available, independent sphere and circle readouts, and saved component samples |
| Arm and query | Physical length numbers and sliders, Cartesian and spherical target controls, polar/azimuth and directed-angle modes, full and partial presets, and arm-only gallery examples |
| Animation | Play, pause, speed, scrub, step and reset for moving radius, moving target in 3D, morphing link lengths, direction sweep, guided sequence, isolated source FK and saved trace |
| Presentation and assets | Shared drag/zoom and four camera presets, dashboard, seven slides, capture and print. Thirty gallery cases, three sets of printable comparison plates, and three sets of motion companions and pointing slides |

The offline browser changed the actual facsimile pixels for each axis, housing,
focus and workspace operation. It checked both plane cuts, both mesh routes
and downloads, adjustable queries, pose references, all animation modes,
trace locking and the seven slides. The source pose, workspace, and
mechanism-marker displays use the same current review query unless a separate
reachable reference position is labeled. Gallery hardware and workspace
panels use a common world scale.

## Scientific distinctions

- **A.** The original A page and V2 route passed their existing browser
  regressions. The shared mesh modules gained additive contour export and
  an optional uncertainty layer for the new routes. The A oracle, saved
  motion, captures, cases, and gallery assets retained their bytes.
- **B.** The four-length envelope shows the active signed inclination.
  Its physical workspace uses the original exact meridional predicate.
  The analytical display extracts a meridional contour. The directed
  section uses quartic candidates and refines crossings on the independent
  unsquared clearance. This preserves thin arcs that a root-residual filter
  could discard. Poor conditioning falls back to guarded angular cells.
- **C.** The normalized cut samples the original family predicate. Its
  certified inner workspace, necessary envelope and unresolved part are
  distinguishable. Coplanar meridians and decidable whole-sphere cases
  give exact sections. Other planes show conservative arc bounds, unresolved
  intervals and directly evaluated sample marks. A pointwise full or partial
  direction result has a separate role from the observed component samples.
- **D.** The workspace still agrees with A's radial set at the same lengths.
  The physical arm, compound joints, saved traces, and winding remain D's.
- **Measured evidence.** The original six continuation jobs and 2,028 stored
  ray states provide all replay samples. Direct animations and asset builds
  made zero new continuation calls. Collective numerical reconstruction
  retains its open status.

## Verification and reproduction

- 65 focused Python tests passed. Ruff, strict mypy over 153 files and local
  Markdown links passed.
- The section check compared 34,290 deterministic directions, plus explicit
  tangent, thin-arc, nearly coplanar and architecture-separation fixtures.
- The atlas and robot checks audited ordered coordinate recovery, both
  section planes, instantaneous axes, the workspace overlay callback,
  common gallery scaling and all five isolated physical revolutes.
- Offline Chromium checked all four lab routes. Independent Python FK
  verified 25 displayed browser poses, including saved frames, alternate
  headings, nearby reachable references and articulation. Max errors were
  7.39e−12 in position, 4.08e−16 in unit direction and 2.78e−16 in link length.
- Gallery verification covered 30 query controls, closed indexed mesh
  boundaries, exports and 12 hashed static assets. The companion manifest
  records nine more assets, with 372 captured poses independently checked.
- The 521 retained PA output hashes and the original lab's tracked evidence
  matched their previous records.

Use the installed project dependencies, local Playwright and Chrome.
`PA_POINTING_PLAYWRIGHT` and `PA_POINTING_CHROME` select the local browser
toolchain. The focused browser commands work offline.

```sh
lab=docs/paper/interactive/pointing_lab
node "$lab/check_families_browser.cjs" /tmp/pointing-parity-browser
PYTHONPATH=src python -B scripts/verify_pointing_family_browser.py /tmp/pointing-parity-browser/browser-poses.json
node "$lab/check_v2_browser.cjs" /tmp/pointing-parity-a
node "$lab/check_families_atlas.cjs"
node "$lab/check_families_robot.cjs"
node "$lab/check_families_sections.cjs"
node "$lab/check_family_workspace.cjs" --browser
python scripts/check_markdown_links.py
```

[Companion captures](../../docs/paper/interactive/pointing_lab/family_captures/README.md)
and [gallery mesh notes](../../docs/paper/interactive/pointing_lab/workspace_atlas/FAMILY_MESHES.md)
give generation commands and asset manifests.
