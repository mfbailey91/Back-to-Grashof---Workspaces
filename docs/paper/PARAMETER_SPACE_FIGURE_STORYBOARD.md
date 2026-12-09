# Coupled planar arm, workspace, and parameter-space figures

**Status:** Figure implementation contract and storyboard; 2026-12-08.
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

### Figure 1: the exact example

Use two rows for the same arm: reachable incomplete \(r=1.9\), then complete
\(r=1.2\). Each row contains the three synchronized views. Keep physical and
parameter-space scales identical across rows. Show a solved configuration and
the attainable terminal-heading set, rather than presenting the arm's single
drawn pose as the whole motion.

Suggested caption:

> A planar 3R arm induces a virtual four-bar when the tool point is fixed. Changing
> the task-point radius traces a straight line in normalized four-bar parameter
> space. Intersections with the designated-terminal behavior region recover the
> arm's full-orientation workspace. The upper point is reachable with restricted
> terminal headings; the lower point admits every heading. Equality cases and
> singular-free traversability are separate from the reachability classification.

### Figure 2: preserving roles

Compare \((l_1,l_2,l_3,r)=(1,3,2,2.5)\) and \((2,3,1,2.5)\). Their sorted lengths
and Grashof class agree, while terminal dexterity differs. Label the designated
terminal link and its heading image. This is the bridge to spatial descriptor
design.

### Figure 3: changing the arm

Overlay radial trajectories for the two geometry presets in the same parameter
chart and place their exact radial workspace profiles below. Show the animation's
geometry-change stage as two or three static keyframes. Do not imply that scalar
length ratios will be a sufficient general spatial descriptor.

## 6. Deliverables and reproducibility

A preliminary exact static example is already available as
[SVG](figures/parameter_space_concept.svg),
[PDF](figures/parameter_space_concept.pdf), and
[PNG](figures/parameter_space_concept.png), with
[editable source](figures/make_parameter_space_concept_figure.py) and
[metadata](figures/parameter_space_concept.json). Regenerate it from the repository
root with `python docs/paper/figures/make_parameter_space_concept_figure.py`.
It uses the first geometry preset and the two task points above. The colored
octahedron faces indicate the adjacent interior sectors; the faces themselves
are degenerate assembly boundaries. Analytic wrist-annulus tests determine
classification; heading samples illustrate the motion and are not the proof.
The circle around the fixed tool is the wrist locus
\(p-l_3(\cos\phi,\sin\phi)\), not a set of terminal-direction arrows. Its radial
vector from the tool points opposite the terminal heading. A full attainable
wrist circle is equivalent to all headings being attainable; a partial wrist
circle records restricted headings. Figure labels make this convention explicit.
Animation and further figure layouts remain the next implementation packet.

Deliver editable plotting/animation source, small versioned preset JSON, and one
command that regenerates the figures. Export static **SVG**, **PDF**, and **PNG**;
export animation **MP4** plus a **GIF** preview where the environment supports
those encoders. Keep mathematical data independent of camera and layout choices.

Every export should record geometry, sampled states, branch selection, predicate
version, tolerances, dimensions, frame rate, and source revision. Store figure
data separately from final image files so captions and layouts can be workshopped
without rerunning spatial solvers.

Do not regenerate historical reconstruction results to make these figures. The
planar demonstration is an exact explanatory control with its own output paths.

## 7. Implementation and review assignment

An ordinary coding model in Cursor or Codex can implement the renderer and exports
after the equations and label semantics are frozen. Human review should focus on
whether the motion teaches the intended distinction, whether the three panels
remain legible, and whether the geometry-change transition is honest.

A strong reasoning review is warranted for changes to the exact task predicate,
new singular/equality claims, branch-connectivity assertions, and any proposed
spatial replacement for these analytical controls. Long unattended computation
is unnecessary for the planar visual sequence.
