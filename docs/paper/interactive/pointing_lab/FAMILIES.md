# Pointing Lab families A–D

Open [the V2 Pointing Lab](index.html?lab=v2) from the checkout. Use the family
switcher to compare physical chains. The lab uses local assets and runs offline.
The [implementation index](FAMILY_IMPLEMENTATION_INDEX.md) covers both the
original implementation and the pane-by-pane parity update.

| Family | Physical order | Parent → frozen child | Ideal pointing workspace | Nominated measured child evidence |
| --- | --- | --- | --- | --- |
| [A](index.html?lab=v2&family=A) | Shoulder U / elbow R / wrist U | SURU → UURU | Existing exact radial set and ordered square bipyramid | Existing saved controls and dispositions |
| [B](index.html?lab=v2&family=B) | Offset base R / shoulder U / wrist U | SRUU → URUU | Exact meridional sphere extremum rule | Returned full-control ray pair, open partial-control ray pair |
| [C](index.html?lab=v2&family=C) | Shoulder U / elbow U / terminal R | SUUR → UUUR | Exact implicit definition, certified cells and unresolved cells | Returned full-control ray pair, open partial-control ray pair |
| [D](index.html?lab=v2&family=D) | Shoulder S / elbow R / wrist R | SSRR → USRR | Exact radial set equal to A for the same lengths | Returned full-control ray pair, open partial-control ray pair |

U and S describe compound centers built out of the five physical revolutes.
The diagrams retain all five instantaneous axes. Dashed gold marks the fixed
virtual ground between the real base O and tool point P. A selected measured
trace shows the frozen virtual U axes at P and the physical source motion.
The translucent comparison arm shows the direct witness for the current request
when one is available. The trace playback uses saved points with their original
geometry and pseudo-arclength order. Changing lengths, target, or frozen azimuth
releases the saved trace. A verified alternate heading can keep the arm visible
at the same target when the requested heading is infeasible.

For source position `p(q)` and the unit tool axis `d(q)`, the direction set at
P is `{d(q): p(q) = P}` across all assemblies. **Full pointing** means that this
set is the whole sphere. At regular parent points the position Jacobian has
rank three and the fixed-position parent has two local degrees of freedom.
Freezing world ZYZ λ gives a one-DOF closure wherever the child closure
Jacobian has rank six. Its designated β determines the direction on one
great circle. See the [parent and child proof](../../../theory/POINTING_FAMILIES_LEAVES.md).

## Read the views

- **Physical arm and decomposition stages.** The articulated 5R facsimile and
  five-axis skeleton show the same verified state. Select a physical joint
  group, show axes through the housings, change housing scale, or enable
  transparent reachable and full-pointing overlays. Four synchronized
  stages show the actual compound joints and virtual closure.
- **Pointing sphere and fixed-λ section.** B and D have continuous section
  intervals under their finite quartic and radial-shell rules. Ill-conditioned
  B boundaries use guarded angular cells. C has exact coplanar and
  whole-sphere cases, and displays conservative arc bounds and unresolved
  cells on generic planes. Shade samples, requested β, equality contacts,
  and saved child points are distinct layers. Purple replay points come
  from saved component states.
- **Physical workspace.** The central meridian, analytical or bounded cutaway,
  and Cartesian sampled mesh share the same orbit camera. Choose a region,
  show mesh lines, or export an OBJ, MTL and provenance. C's cached
  closed-cell map and analytical bounds retain uncertainty. The target
  readout is a separate direct point query.
- **Normalized mechanism space.** The four-radius glyph and square bipyramid
  show ordered `(a,b,c,ρ)/s`, with `s = a + b + c + ||P||`. The extra
  signed inclination of B and C is held fixed on the horizontal and
  along-arm sections. Their full descriptor is `(a,b,c,r,z)/s`, where
  `r = hypot(Px,Py)` and `z` is signed height. A and D are radial. The
  measured child additionally retains λ, the fixed target, frames, the
  designated output axis, and its archived geometry hash.
- **Presentation and motion.** Use the shared dashboard and slides, camera
  presets, and capture or print controls. The animations cover direction,
  virtual-ground radius, 3D target motion, morphing lengths, the guided
  sequence, isolated physical joints and saved pseudo-arclength samples.
  Change an example arm with the target held fixed, or open the offline
  gallery for the complete example query and printable plates.
- **Boundaries.** Contact, directional feasibility, and whole-sphere
  classification have separate readouts. The predicates are closed-set
  statements. Geometric solvers use the documented floating tolerances
  around equality. The strict UI pose residual gate is `4e-8` times the
  world length scale for translation and `4e-8` for the unit axis.
  This display check is separate from the retained child admission gates.

## Compare the controls

- B with lengths `(.5, 1, .2)` is full at `(.8, 0, 0)`. At
  `(1.4, 0, 0)`, +x is feasible and −x is infeasible. B's workspace depends
  on both distance from the vertical axis and height.
- C with lengths `(1, 1, .5)` has a certified full-pointing ball of radius
  0.5. Its **Partial control** sets
  `P=(1.99−56/113, 7.5/113, 0)` and requests `d=(−112/113, 15/113, 0)`.
  C excludes that request by a strict sign bound and reaches P at another
  orientation.
- D's **C comparison** sets exactly that same geometry, target, and request.
  D reaches it and covers the whole sphere at P. The existing Family A
  radial rule also classifies P as full for those lengths.
- In C choose **C-partial** under Measured trace to inspect a reconstruction
  gap. Its section comparison leaves 124 of 339 feasible one-degree bins
  outside a 0.05 rad neighborhood of the recorded rays. The purple samples
  and the direct circle underlay show different evidence.

The [B and D derivations](../../../theory/POINTING_FAMILIES_BD.md) and
[Family C derivation](../../../theory/POINTING_FAMILY_C.md) supply the exact
geometry, formulas, and references. The
[section comparisons](../../../../results/pointing_families/leaves/section_comparisons.json)
and [bounded job ledger](../../../../results/pointing_families/leaves/ledger.json)
contain the measured results. The [review](../../../../results/pointing_families/REVIEW.md)
records the implementation and research dispositions.

## Reproduction

Use the Python project with development dependencies installed and Node.
The following checks read saved evidence and execute zero continuation jobs.

```sh
python -m pytest tests/test_pointing_families_*.py
node docs/paper/interactive/pointing_lab/check_families_leaves.cjs
node docs/paper/interactive/pointing_lab/check_math.cjs
node docs/paper/interactive/pointing_lab/check_workspace.cjs
python scripts/check_markdown_links.py
```

For browser automation use `PA_POINTING_PLAYWRIGHT` for the local Playwright
module if needed, and `PA_POINTING_CHROME` for a local Chrome executable.
Output paths are created for screenshots and the recorded browser poses.

```sh
node docs/paper/interactive/pointing_lab/check_v2_browser.cjs /tmp/pa-a-browser
node docs/paper/interactive/pointing_lab/check_families_browser.cjs /tmp/pa-abcd-browser
python scripts/verify_pointing_family_browser.py /tmp/pa-abcd-browser/browser-poses.json
```

The [C derivation](../../../theory/POINTING_FAMILY_C.md#bounded-meridional-map)
gives the standalone exact-cell export command. The
[leaf proof notes](../../../theory/POINTING_FAMILIES_LEAVES.md#reproduction)
give the explicitly bounded continuation reproduction command for a new
directory. Opening the lab runs no continuation.

General 5R factorization, Family E, the extra virtual dimension hypothesis,
terminal roll, collision/joint-limit studies, neighbor prediction, and 6R
remain deferred. The original L5/L6 and PA numerical evidence remain in their
recorded scope.
