# Offline Pointing Lab family parity plan

Baseline `0535978f4f61b74e916f536957d46fd8d850d337` on
`codex/pointing-families-abcd`. Family A is the reference presentation.
B, C and D share one expanded dashboard while retaining their source models,
workspace oracles and measured child artifacts. This update uses saved
continuation data and adds direct display computations.

| Area | Family A reference | B, C and D implementation and checks |
| --- | --- | --- |
| Arm and query | Length, target radius, target azimuth/elevation, pointing polar/azimuth, arm examples and presets | Synchronized Cartesian and spherical target inputs, positive and negative presets, selectable example lengths, verified source FK and independent pose audit |
| Physical arm | Articulated and axis views, housing scale, joint-group inspector, workspace overlays, reference pose | Same views and controls from the actual five axes, with lengths and closure markers preserved. Label the chosen feasible alternate and verify its residual |
| Decomposition | Five axes, grouped joints, parent, one-coordinate slice | Four synchronized scenes with the real B/C/D grouping and J1–J5, physical source correspondence, virtual S or U and measured replay scope |
| Parameter glyph | Four normalized radii | Same ordered a, b, c, ρ glyph. Separately retain signed height and horizontal radius for B/C |
| Parameter solid | Assemblable square bipyramid, optional change-point planes, fixed-arm path and current point | Same ordered geometric four-length envelope. D uses the radial predicate. B/C use an inclination-fixed section of the larger role-aware parameter space. Color by each family's direct predicate and visibly retain UNKNOWN. Boundary/equality planes are geometric guides |
| Parameter slice | Horizontal and along fixed-arm line, follow C, height control, face-on section | Implement both plane cuts against the actual fixed-arm path. Test plane membership, lift of length data, selected point agreement and off-plane section marker |
| Workspace | Central section, analytical and sampled representations, region selection, cutaway, wire, build sampled mesh, export OBJ | Reuse the contour and mesh display/export paths with architecture-specific fields. Document exact radial D, direct B boundary extraction, and C bounds. Display and sampled mesh resolution have separate provenance. Add same controls and test real graph changes and downloads |
| Pointing | Orbitable shaded sphere, face-on great circle, interval strip, full-sphere versus section status, equality and requested markers, saved replay | Use existing D shell interval expression, B finite degree-two trigonometric section via quartic roots, and C exact meridian/whole-sphere cases plus conservative angular enclosures for arbitrary planes. Distinguish sample evidence, certified arcs, equality and unresolved intervals. Replay dots are measured states |
| Animation | Requested direction, move radius, move target in 3D, change lengths, guided sequence, isolated physical joint, speed, scrub, step, pause and reset | Port all modes and test invariants including fixed target, link lengths, real FK source witness and saved trace geometry |
| Presentation and assets | Shared camera presets, drag/zoom, dashboard, slides, capture/print, Atlas / Examples gallery and comparison plates | Same presentation controls, responsive layouts, individual optics and linked offline B/C/D galleries. Generate review captures and comparison assets from the live software at recorded resolution |
| Review | Scoped mathematical evidence and regeneration | Index the original implementation and this update. Record assessed controls, files, how to reproduce, tests and any remaining evidentiary limits |

## Implementation order

1. Add the family-specific atlas, mesh/gallery and real-robot rendering modules
   alongside the current lab. Reuse compatible drawing/export methods.
2. Implement direct section classification and interval visualizations.
   Integrate the controls in the B/C/D shell, including saved replay,
   animation, panel order, and assets. Keep the A entry and established
   source/allowance contracts.
3. Exercise every added pane and control offline. Compare numerical readouts
   to the corresponding direct predicates and verified saved states. Check
   representative desktop and mobile captures. Generate review assets and the
   index, run focused Python and JavaScript, Ruff, strict mypy and local
   Markdown links, then record the exact test source and outcomes.

The claims remain limited to the specified unrestricted ideal 5R models.
An exact fixed-position set relation does not identify all numerical
components. A fully colored display grid does not certify its unsampled
points. A fixed inclination in B or C is indispensable when reading the
four-length glyph and solid. Scientific unknowns remain explicit.
