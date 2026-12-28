# Family workspace meshes

Open the offline [Family B atlas](families.html?family=B), [Family C atlas](families.html?family=C), or [Family D atlas](families.html?family=D). Each has two comparison plates, one section plate, and ten labeled queries. The [Family A atlas](index.html) retains its original plates and assets. The family links carry dimensions and Cartesian target coordinates back to the V2 lab.
The extended [Family F gallery](families.html?family=F) and [Family G gallery](families.html?family=G)
each add ten labeled queries, with [separate comparison plates and manifest](family_plates_six/README.md).

| View | B | C | D |
| --- | --- | --- | --- |
| Direct query | Exact finite meridional extrema | Exact position shell and certified full, partial or unresolved pointing | Exact radial intervals |
| Analytical display | Boundary crossings in a 40 × 80 meridional grid, refined 23 times along each crossing edge, then revolved about world +z | Exact position shell, certified inner shell bound, and unresolved rational cells for the nominated geometry. Other lengths show the necessary outer shell minus the certified inner subset | Common analytical-radius mesh and central section implementation |
| Cartesian sampled mesh | Binary interior samples of the finite-extrema predicate | Binary reachable and certified full samples, with unresolved samples separate | Binary interior samples of the radial predicate |
| Section | Display raster of the direct meridional test | Exact shell outlines, certified inner bounds and unresolved meridional cells | Exact radial bands, zero-volume contacts marked distinctly |

The default C geometry loads the existing rational whole-cell certificate. Its exact certified radius is 0.5 physical units. For custom lengths a sufficient C ball inequality is evaluated before an inset radius is used as the inner bound. Purple indicates unresolved volume and can include cells straddling a boundary. For arbitrary lengths the necessary outer bound is a superset. It is also the D full-pointing set at those lengths because both rules require the displaced wrist sphere to lie inside the proximal shell. C uses its own stronger tests for the teal subset. Axial full queries can be certified independently of any positive-volume region in the plot.

F uses the exact finite-extrema scalar decision and display construction of B
at matched lengths. Its source arm and verified witness use the actual
R–S–R physical joints. G evaluates the ordinary workspace with the exact
distance interval from the target to its wrist surface. At nominal positive
offsets the full-pointing layer is empty. The zero-base matched-offset
exception exports one point at the origin, and the zero-tool exception exports
a tessellation of the wrist surface. Neither exact stratum is inflated into
occupied Cartesian cells. The guide and provenance distinguish sampled
ordinary hull extraction from these analytical zero-volume features.
[Family F theory](../../../../theory/POINTING_FAMILY_F.md) ·
[Family G theory](../../../../theory/POINTING_FAMILY_G.md)

The Cartesian route uses the same marching-cubes-style extractor as the A lab, on an 81³ grid for the workspace galleries and a 41³ grid for live length edits in the dashboard. Adjacent cubes share edge midpoints and resolve alternating face signs consistently. It independently samples physical Cartesian locations. Its spacing is reported with each export. It can miss thin features, singleton spheres, isolated points, and other zero-volume features. B’s meridional contour is likewise finite-resolution geometry. The direct query at the orange marker retains the exact or certified predicate. These states concern all-assembly task feasibility. The independently measured frozen-leaf motions have their own evidence and scope.

Sections and meshes share one physical scale per gallery. Mesh display clipping removes a front wedge. It leaves exported faces unchanged. OBJ exports are indexed physical-coordinate meshes with named groups. Download the companion MTL to load layer colors. The JSON provenance export includes dimensions, target, requested direction, exact or bounded class, the route and resolution, and per-layer geometry counts.

To reproduce, load the HTML at a local file URL. The print action generates PDF-ready plates. Add `&raster=2` for higher-resolution canvases. To verify classification and mesh provenance with Node, and interactively exercise the galleries in local Chromium, run the following commands from the repository root.

```sh
node docs/paper/interactive/pointing_lab/check_family_workspace.cjs
node docs/paper/interactive/pointing_lab/check_family_workspace.cjs --browser /tmp/pointing-family-workspace
```

To regenerate the bundled comparison sheets, run the offline capture command.

```sh
node docs/paper/interactive/pointing_lab/workspace_atlas/capture_family_plates.cjs
```

The [B–D asset manifest](family_plates/assets.json) records output dimensions, page counts, and SHA-256 identities.
For F/G reproduction and offline checks, see the [extended plates](family_plates_six/README.md).

For browser verification, `PA_POINTING_PLAYWRIGHT` and `PA_POINTING_CHROME` may identify local copies of Playwright and Chromium. The optional output directory receives screenshots and verified downloaded OBJ, MTL and JSON evidence. See also the [family guide](../FAMILIES.md), [B/D derivations](../../../../theory/POINTING_FAMILIES_BD.md), and [C derivation](../../../../theory/POINTING_FAMILY_C.md).
