# Pointing Lab implementation and review index

Open the [offline V2 lab](v2.html) and select any family in the header.
Family A is the original route. B, C, D, F and G share the expanded
presentation and expose their own direct and measured evidence.

## Six-family extension

| Review item | Entry point |
| --- | --- |
| Scope, provenance and decision record | [Phase status](../../../../results/pointing_families_six/PLAN_STATUS.md) · [Implementation review](../../../../results/pointing_families_six/REVIEW.md) |
| Matched B and F observations | [F source and workspace proof](../../../theory/POINTING_FAMILY_F.md) |
| G section, rank obstruction and exceptional full sets | [G derivation and controls](../../../theory/POINTING_FAMILY_G.md) |
| URSR and URRS source maps and numerical scope | [Leaf proof and returned controls](../../../theory/POINTING_FAMILIES_EXTENDED_LEAVES.md) |
| Exact analytic roll and separate continuation | [Analytic roll record](../../../../results/pointing_families_six/leaves/G-analytic-roll.json) · [Measured comparisons](../../../../results/pointing_families_six/leaves/section_comparisons.json) · [Three-job ledger](../../../../results/pointing_families_six/leaves/ledger.json) |
| Interactive galleries and plates | [F gallery](workspace_atlas/families.html?family=F) · [G gallery](workspace_atlas/families.html?family=G) · [F plates](workspace_atlas/family_plates_six/F-comparison.pdf) · [G plates](workspace_atlas/family_plates_six/G-comparison.pdf) |
| Offline animation and printable slides | [F/G capture index](family_captures_six/README.md) |
| Native verification and browser test | [F fixtures](../../../../tests/test_pointing_families_f.py) · [G fixtures](../../../../tests/test_pointing_families_g.py) · [Leaf checks](../../../../tests/test_pointing_families_extended_leaves.py) · [Six-family browser](check_families_six_browser.cjs) |

## A–D parity update

| Review item | Entry point |
| --- | --- |
| Scope and parity checklist | [Implementation plan](FAMILY_PARITY_PLAN.md) |
| Run and status receipt | [Parity review](../../../../results/pointing_families/PARITY_REVIEW.md) |
| Physical 5R facsimiles, inspection and decomposition | [Renderer](families_robot.js) · [Focused checks](check_families_robot.cjs) |
| Four normalized radii and bipyramid cuts | [Atlas](families_atlas.js) · [Focused checks](check_families_atlas.cjs) |
| Sphere, directed great circle and angular strip | [Section definitions and bounds](FAMILY_PARITY_METHODS.md#direction-sections) · [Evaluator](families_sections.js) |
| Workspace overlay, contour, sampled mesh and OBJ | [Shared workspace pipeline](families_workspace.js) · [Export methods](workspace_atlas/FAMILY_MESHES.md) |
| Dashboard, inputs, animations, slides and saved playback | [Shared panes](families_panels.js) · [Offline interaction code](families_lab.js) |
| Interactive workspace galleries | [Original A gallery](workspace_atlas/index.html) · [B](workspace_atlas/families.html?family=B) · [C](workspace_atlas/families.html?family=C) · [D](workspace_atlas/families.html?family=D) |
| Pointing and articulation motion assets | [Offline GIFs, slides and source](family_captures/README.md) |
| Comparable printable assets | [B plates](workspace_atlas/family_plates/B-comparison.pdf) · [C plates](workspace_atlas/family_plates/C-comparison.pdf) · [D plates](workspace_atlas/family_plates/D-comparison.pdf) |

## Original A–D implementation

| Review item | Entry point |
| --- | --- |
| Original Task 7 scope, checks and completion | [Task 7 review](../../../../results/pointing_families/REVIEW.md) · [Machine-readable result](../../../../results/pointing_families/review.json) |
| Source families, exact and bounded workspace rules | [Family guide](FAMILIES.md) · [B and D derivations](../../../theory/POINTING_FAMILIES_BD.md) · [C derivation](../../../theory/POINTING_FAMILY_C.md) |
| Five physical axes and geometry roles | [Browser FK](families_source.js) · [Python FK](../../../../src/grashof_workspace/pointing_families/source.py) |
| Fixed-position parents, frozen children and role maps | [Equivalence and scope](../../../theory/POINTING_FAMILIES_LEAVES.md) · [Child model](../../../../src/grashof_workspace/pointing_families/leaves.py) |
| Measured component evidence | [Six-job ledger](../../../../results/pointing_families/leaves/ledger.json) · [Section comparison](../../../../results/pointing_families/leaves/section_comparisons.json) · [Browser replay bundle](families_evidence.js) |
| Baseline and scientific limits | [Original phase status](../../../../results/pointing_families/PLAN_STATUS.md) · [Baseline identity](../../../../results/pointing_families/baseline.json) |

Read the [method notes](FAMILY_PARITY_METHODS.md) for how to compare the screen
evidence across families. B and C have architecture-dependent target-inclination
sections. C's bounds and unknown regions remain visible. The displays and
animations preserve the distinction between the ideal all-assembly workspace,
direct heading evaluation, and the observed image of one measured component.
