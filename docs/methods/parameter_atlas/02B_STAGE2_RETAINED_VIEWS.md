# PA-02B Stage 2 — Linked planar demonstration

**Status:** Implemented and browser checked. [Standalone HTML](../../paper/interactive/planar_parameter_space.html) ·
[Stage 2 receipt](../../paper/interactive/PA_02B_STAGE_2_RECEIPT.md).

The [visual selection](../../paper/PARAMETER_SPACE_VISUAL_SELECTION.md) specifies
the two retained ratio views. PA-02A supplies the canonical classifications and
Stage 1 supplies the static examples and geometry.

## Interaction contract

- Play or scrub a feasible heading with lengths and target fixed. The physical
  branch moves while the markers and fixed-arm line stay fixed in the 2D slice
  and the 3D atlas.
- Change target radius to move the marker along the same fixed-arm line. Change
  a physical link length to recompute the line and workspace for a different arm.
  Both actions pause playback.
- Play around the whole heading circle when feasible. On a restricted arc, reverse
  at the endpoints. Choose disconnected arcs explicitly. At the coincident wrist
  fold, hold the one-sided limiting elbow at the end and reverse on that branch.
- Identify the full-boundary and full-strict cases separately. A target outside
  the reachable interval replaces the arm with the target and disables heading
  controls. At the origin use the wrist test and label coincident ground.

The HTML embeds an offline numerical adapter. The build generates reference
fixtures from PA-02A, the planar wrist solver, and the existing four-bar input
angle bounds. Fixture and browser checks are listed in the receipt.
