# Coupled planar arm, workspace, and parameter-space figures

**Status:** Static paper figures, linked interactive demonstration, and animation are complete.
**Purpose:** Make the exact parameter-space formulation understandable before
introducing spatial reconstructions.
**Mathematics:** [Formulation](../theory/PARAMETER_SPACE_WORKSPACE_FORMULATION.md).
**Paper use:** [Outline](PARAMETER_SPACE_PAPER_OUTLINE.md).

## 1. Three synchronized views

Show the same state simultaneously in three panels:

1. **Physical arm and virtual closure.** Fixed base, numbered links, selected tool
   point, and the virtual ground from base to tool. The real links move while the
   two ground endpoints remain fixed during an orientation demonstration.
2. **Workspace.** Reachable region, exact full-orientation region, selected point,
   and any exact radial boundaries relevant to the current geometry.
3. **Mechanism parameter space.** The octahedron, Grashof/task regions, the full
   radial trajectory of this arm, and the current normalized mechanism point.

Use one common state object, not separate animations with approximately matched
timing. Its fields include link lengths, tool point, desired/actual heading,
assembly branch, reachability status, normalized tuple, contrast coordinates,
and exact classification margins.

Label physical links **Link 1**, **Link 2**, **Link 3**. The optional legend may
explain “Link 3: terminal link.” The virtual ground is a separate dashed segment;
do not call it physical Link 4. Keep the four-bar API's different \(a,b,c,d\)
convention out of the visible figure.

## 2. Core animation sequence

| Stage | Action | What the viewer should learn |
| --- | --- | --- |
| A. Reachable but incomplete | Move to a reachable non-dexterous task point, then sweep the actually attainable terminal headings | Reaching a point does not imply every heading is available |
| B. Complete orientation | Move to a dexterous point, hold it fixed, and sweep the terminal link through a full revolution | The same arm enters a different mechanism-behavior region |
| C. Change geometry | Pause the heading sweep, change the numbered link lengths, and recompute all three panels | A different arm generates a different line through the atlas |
| D. Repeat | Demonstrate an incomplete point and a complete point for the second arm | The atlas organizes behavior across manipulator geometries |

Start with \((l_1,l_2,l_3)=(1.2,1.0,0.6)\). Its full-orientation radii are
\([0,0.4]\cup[0.8,1.6]\). A clear outer incomplete point is \(r=1.9\); a complete
point is \(r=1.2\). The inner gap near \(r=0.6\) is an optional later comparison,
not a necessary complication in the first animation.

A useful second arm is \((1.0,1.0,0.4)\), whose complete-orientation radial set is
\([0,1.6]\). Compare \(r=1.9\) and \(r=1.2\) again. These presets retain clear
reachable incomplete and complete examples, while exposing the first arm's
disconnected radial topology versus the second arm's disk. Verify every preset
through the analytical predicate at generation time.

The first export can use a short edit or visibly labeled “geometry change” between
arms. A continuously morphing mechanism is an illustration of design variation,
not motion of a rigid physical robot. Label that transition and solve its IK
frame-by-frame if it is animated.

## 3. Kinematic rendering rules

For a tool point \(p\) and terminal heading \(\phi\), compute
\(p_w=p-l_3(\cos\phi,\sin\phi)\). Solve the two-link IK analytically:

\[
\cos q_2=\frac{\|p_w\|^2-l_1^2-l_2^2}{2l_1l_2},\qquad
q_1=\operatorname{atan2}(p_{w,y},p_{w,x})
-\operatorname{atan2}(l_2\sin q_2,l_1+l_2\cos q_2),
\]

\[
q_3=\phi-q_1-q_2.
\]

Keep the elbow sign consistent on each demonstrated component. Use analytic
feasibility before applying a floating-point clamp to \(\cos q_2\); a clamp may
correct roundoff near a valid endpoint, but must not manufacture a solution to an
unreachable heading. Recompute forward kinematics and assert the tool-point and
heading residuals for every rendered frame.

For an incomplete point, display its exact attainable heading interval(s) or a
clearly labeled numerical preview checked against the exact predicate. Animate
within each interval and reverse at its boundary. If displaying a full desired
heading sweep, distinguish the desired ghost arrow from the actual solved arm;
unreachable headings must remain visibly unreachable.

Do not teleport between elbow branches, snap a failed solve to a target, draw an
unattainable continuous arm pose, or hide singular endpoints. A branch reset, if
necessary, is an explicit edit. Equality configurations receive a boundary label.

At a fixed tool point, the virtual ground remains fixed. Motion is the physical
arm's self-motion; the entire four-bar must not drift around the image.

## 4. Geometry and visual scales

- Use equal aspect ratio and common physical units for arm and workspace panels.
- Keep a fixed world camera and a common axis extent across the two geometry
  presets. Optional zoom is a separate labeled illustration.
- Parameter-space coordinates are dimensionless. Label \(u,v,w\) and explain their
  pair-sum definitions in the caption or adjacent text.
- Use consistent category colors for full terminal orientation, other Grashof
  behavior, non-Grashof behavior, and non-assemblability. Pair colors with labels
  and line styles.
- Boundary planes and singular points are distinct from open-region fills.
- Changing radius traverses a straight normalized path with nonlinear speed in
  \(r\); never describe equal slider increments as equal distance in the atlas.
- Uniformly scaling every physical link and the selected point preserves the
  normalized location. Include this as a short optional invariance demonstration.

## 5. Static paper panels

| Figure | Exports |
| --- | --- |
| 1. Same arm, two task points | [SVG](figures/parameter_space_concept.svg) · [PDF](figures/parameter_space_concept.pdf) · [PNG](figures/parameter_space_concept.png) |
| 2. Fixed arm through the atlas | [SVG](figures/parameter_space_fixed_arm.svg) · [PDF](figures/parameter_space_fixed_arm.pdf) · [PNG](figures/parameter_space_fixed_arm.png) |
| 3. Role dependence | [SVG](figures/parameter_space_role_dependence.svg) · [PDF](figures/parameter_space_role_dependence.pdf) · [PNG](figures/parameter_space_role_dependence.png) |

**Figure 1.** The same planar arm reaches targets at \(r=1.9\) m (A) and
\(r=1.2\) m (B). The solved arm, tool marker in the physical workspace, and
mechanism dot identify the same state in each row. The dashed segment closes
the virtual loop. The green wrist locus shows the wrist positions that the
first two links can reach. The arrow on Link 3 points from wrist toward tool.
A lies in a non-Grashof sector and covers only a subset of headings. B lies in
a strict Grashof sector with full heading coverage. The 2D slice contains the
fixed-arm line and the origin of the contrast chart, so the dot has the same
region membership in the slice and in the 3D view.

**Figure 2.** The path of a fixed arm is a line in the dimensionless pair-sum
contrasts \(u,v,w\). The octahedron bounds the strict assemblable interior.
Tinted faces identify the adjacent interior sectors, and the slice in Figure 1
shows the change-point planes as sector edges. The face itself lies on the
degenerate assembly envelope, which includes zero-ground limits. The strip
connects the normalized path parameter \(t=r/(l_1+l_2+l_3+r)\) to physical
radius \(r\). Its green closed components \([0,0.4]\) and \([0.8,1.6]\) m
sweep out the inner disk and outer annulus. The gap between them is reachable
with incomplete heading coverage. Change points at \(0.4,0.8,1.6\) m include
singular headings. At \(r=0\) the virtual ground coincides and wrist margins
are strict. At \(r=2.8\) m the assembly is collinear. The dashed extension
beyond maximum reach is non-assemblable.

**Figure 3.** The ordered tuples \((1,3,2,2.5)\) and \((2,3,1,2.5)\) m
have the same sorted lengths and both are strict Grashof. With Link 3
designated as the terminal link, C covers two heading arcs and D covers the
whole circle. In C the wrist ranges from 0.5 to 4.5 m from the base and the
first two links reach only 2 to 4 m. In D the wrist range of 1.5 to 3.5 m lies
entirely within the proximal annulus of 1 to 5 m. The angular strips mark the
same feasible heading in both arm panels. Sorting the lengths erases the link
assignment that determines these wrist bounds.

## 6. Deliverables and reproducibility

The [editable renderer](figures/make_parameter_space_concept_figure.py) writes
all nine images and the [example data and metadata](figures/parameter_space_concept.json).
The JSON includes ordered lengths, fixed targets, illustrated poses, exact
atlas labels and trajectory, heading intervals, tolerances, and source hashes.
The figures are 7.2 inches wide and the PNGs are rendered at 450 dpi.

Regenerate from the repository root with the project dependencies installed:

```bash
PYTHONPATH=src MPLBACKEND=Agg python -B docs/paper/figures/make_parameter_space_concept_figure.py
```

Pass `--output-dir DIRECTORY` to build a separate proof set. See the
[Stage 1 receipt](figures/PA_02B_STAGE_1_RECEIPT.md) for the checks performed.

## 7. Implementation and review assignment

Open the [offline interactive view](interactive/planar_parameter_space.html) for
the [two retained ratio views](PARAMETER_SPACE_VISUAL_SELECTION.md) and
linked controls. The [Stage 2 receipt](interactive/PA_02B_STAGE_2_RECEIPT.md)
records the browser checks and screenshots.
See the [animation and named stills](animation/README.md) for the deterministic
36-second sequence and its frame checks.

An ordinary coding model in Cursor or Codex can implement the renderer and exports
after the equations and label semantics are frozen. Human review should focus on
whether the motion teaches the intended distinction, whether the three panels
remain legible, and whether the geometry-change transition is honest.

A strong reasoning review is warranted for changes to the exact task predicate,
new singular/equality claims, branch-connectivity assertions, and any proposed
spatial replacement for these analytical controls. Long unattended computation
is unnecessary for the planar visual sequence.

## Spatial positive-control companion

The [PA-04 closeout](../methods/parameter_atlas/PA_04_CLOSEOUT.md) adds three
companion visuals: a parameter slice with known-family feasible circles,
synchronized returned-trace views, and a saved-prefix diagnostic. The
parameter slice holds the source witness fixed and varies the FK target with
geometry. The sphere and unwrapped A plots use the same saved trace samples
as the motion. The analytical coverage labels concern the known family.
The numerical trace provenance and source-component uncertainty are unchanged.

The [analytical bridge](../theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md)
pairs the planar heading and structured spatial pointing predicates. Its
moving-target panel distinguishes the full sphere from the full fixed-lambda
circle and marks the two retained controls and six measured transect designs.
The [transect and 3D pointing companion](../assets/parameter_space_bridge/transect_slice_and_3d_pointing.pdf)
shows exact coordinates T1–T6 in two zooms. T2 and T5 occupy the amber
full-circle, partial-sphere band. T3 and T6 lie in the partial-circle region.
The matching 3D panels show saved positive h/4 pointing samples and label
observed A winding separately from the span proxy. The [original saved trace
overlay](../assets/parameter_space_bridge/fixed_lambda_trace_overlay.pdf)
and synchronized 3D mechanism views remain part of the figure set.

### Interactive direction-space section

The [Pointing Laboratory](interactive/pointing_lab/index.html) keeps the
3D arm, direction sphere and parameter-space bipyramid. It adds the
face-on circle and exact interval strip. With the same arm and target at
ρ=0.3, the selected circle is partial at λ=0° and full at λ=90°.
The parent sphere is partial in both views. The
[figure and playback notes](interactive/pointing_lab/README.md)
distinguish analytical requests from the two archived measured traces.


### Ten-arm workspace plates and articulated 5R

The [workspace atlas and print view](interactive/pointing_lab/workspace_atlas/index.html)
show the ten frozen ordered arms at equal scale. Gray shows reachable
boundary geometry, teal shows full pointing, and the central sections expose
the excluded gaps. Plate 1 includes the separate inner ball and shell in
cases 03 and 05. Plate 2 contrasts case 07's empty full-pointing set with
case 09's isolated origin and sphere. The latter has zero full-pointing volume.

The [laboratory](interactive/pointing_lab/index.html) shows the five source
revolute joints and their mechanical facsimile at the same query as the
bipyramid and selected great circle. Each yoke joins two intersecting
revolute axes. The independent-joint animation follows FK with a moving
tool target. The fixed-target great-circle sweep and archived sample replay
remain separate. The [integration receipt](interactive/pointing_lab/MESH_ROBOT_RECEIPT.md)
links the export commands, validation and interpretation limits.
