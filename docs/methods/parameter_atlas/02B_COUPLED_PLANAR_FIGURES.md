# PA-02B — Explain parameter-space dexterity with motion

**Execution:** Cursor with an ordinary coding model; short mathematical/visual
review at export. **Depends on:** PA-02A. **Deliverables:** static paper figures,
interactive view, and deterministic animation with editable source.

**Status:** All three stages complete. See the [static figure set and captions](../../paper/PARAMETER_SPACE_FIGURE_STORYBOARD.md#5-static-paper-panels),
[Stage 1 receipt](../../paper/figures/PA_02B_STAGE_1_RECEIPT.md), and
[Stage 2 retained views](02B_STAGE2_RETAINED_VIEWS.md), and the
[Stage 3 animation and validation receipt](../../paper/animation/README.md).

## Minimum context

- [Figure storyboard](../../paper/PARAMETER_SPACE_FIGURE_STORYBOARD.md).
- [Paper outline](../../paper/PARAMETER_SPACE_PAPER_OUTLINE.md).
- PA-02A implementation and its exported trajectory.
- `src/grashof_workspace/fourbar_poses.py`, `planar3r.py`, and existing plotting code.

The static paper set and PA-02A-backed renderer are in `docs/paper/figures/`.
Use their geometry, exact state records, and named examples for the later stages.

## The visual story

Use three synchronized views: the physical arm at a fixed target, the planar
workspace with that target highlighted, and the normalized parameter atlas with
the corresponding mechanism point highlighted. Label `Link 1`, `Link 2`, and
`Link 3`; optionally append proximal/terminal descriptions in a legend. Show
virtual ground separately with a dashed line.

The animation must distinguish two operations:

1. **Demonstrate a mechanism:** hold arm lengths and target position fixed while
   sweeping physically feasible terminal headings. Show unavailable headings
   as a gap on a heading ring; the arm must never pass through invalid poses.
2. **Change the mechanism:** move the target radius or morph arm lengths, update
   the atlas point, and pause before the next motion demonstration. Length
   changes are a design comparison, not a motion of one rigid arm.

Suggested sequence: noncomplete target at `r=1.9` for `(1.2,1.0,0.6)`; move to
terminal-complete `r=1.2`; demonstrate full heading coverage; then change one or
more lengths and repeat. Separately show the PA-02A same-length-multiset role
counterexample so the audience sees why Grashof alone is insufficient.

The exact arm path lies on a line in the atlas. Its two task-complete intervals
produce the disk and annulus in physical workspace. Keep the boundary planes
visible, but distinguish assembly degeneracy from change-point/singularity
boundaries. Explain that the displayed static workspace includes feasible
singular endpoints; a nonsingular continuous traversal is a stronger statement.

## Implementation stages

**Stage 1: static paper set.** Export SVG/PDF and a high-resolution PNG, consistent
colors and typography, a caption, raw example data, and a deterministic renderer.
Use actual solved arm poses with forward-kinematic residual checks. Include a
simple 2D section beside a 3D view when it improves legibility in print.

**Stage 2: interactive view.** Add controls for physical lengths, target radius,
play/pause, and a heading slider. Keep one shared state record for every panel.
Display the exact classification; sampling density affects drawing only.
No server or paid service is necessary. Reuse the project's existing presentation
surface where practical instead of introducing a large frontend stack.

**Stage 3: animation export.** Drive the same data/state sequence into GIF or MP4.
Specify FPS, timing, camera, colors, sample resolution, and solver tolerance in a
small sidecar. Export paper stills from named animation states. Preserve branch
continuity where demonstrated; pause/relabel any deliberate assembly-mode change.

Ordinary animation/render time should run as a deterministic command. A model
does not need to remain active while frames are produced.

## Acceptance checks

- Every arm frame has the displayed link lengths and reaches the displayed target
  within tolerance; every panel uses the same example/state ID.
- An impossible heading never appears as a valid arm pose. Rocking motion reverses
  at a feasible bound; no teleport through an excluded interval.
- The displayed analytic classes match PA-02A, including origin and boundaries.
- Morphing lengths is visually labeled as a change of design. Physical scale is
  distinguishable from dimensionless atlas coordinates.
- Inspect representative stills from both classes and one transition; check labels
  at paper scale and verify exported animation duration/frame count.
- The standalone interactive artifact works without its development server and
  has usable controls at the intended screen size. Record actual browser checks.

## Copy-paste tasks: run one stage per session

```text
Implement only PA-02B Stage 1 from
docs/methods/parameter_atlas/02B_COUPLED_PLANAR_FIGURES.md.
Use PA-02A as the exact source of classifications. Finish the static paper figures,
starting with the supplied preliminary renderer. Keep arm/workspace/atlas examples
synchronized. Use solved poses, explicit wrist-locus/heading labels, and impossible
heading gaps. Return SVG/PDF/PNG, editable source, caption and visual checks. Stop
after the static-figure receipt; do not build the interaction in this session.
```

```text
Implement only PA-02B Stage 2. Read the packet and Stage 1 receipt. Build the coupled
interactive arm/workspace/atlas from the exact PA-02A state, with length/radius
controls and play/pause. Clearly distinguish geometry morphing from fixed-geometry
motion. Verify controls and selected rendered poses. Return a standalone artifact
and receipt; stop before animation export.
```

```text
Implement only PA-02B Stage 3. Read the packet and prior stage receipts. Export the
specified incomplete-to-complete-to-new-design animation using the shared state
sequence. Preserve branch continuity, validate frames, and supply deterministic
source plus timing/config metadata and named paper stills. Inspect the export and
return the files and receipt. Do not alter scientific solver thresholds.
```
