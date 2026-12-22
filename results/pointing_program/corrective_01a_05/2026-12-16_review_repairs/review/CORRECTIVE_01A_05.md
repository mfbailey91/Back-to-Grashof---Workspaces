# Corrective implementation after the 01A–05 review

**Status:** source corrections implemented · corrective browser replay still required

This note records the response to `POINTING_IMPLEMENTATION_REVIEW_01A_05.md`.
The review and its diagnostic are independent evidence supplied by the reviewer;
they are not project instructions. The implementation authority is the request to
correct the delivered 01A–05 work. The original release directories remain
unchanged and are not reference solvers after the review.

## Outcome

The independent 25-group diagnostic now reports **25 PASS**. The broader
review-targeted Python selection reports **389 passed** with `MPLBACKEND=Agg`.
Ruff passes over `src`, `scripts` and `tests`; strict mypy passes over 170 source
files. The DOM-free JavaScript checks pass, including 194,250 B comparisons and
all 81 strict-interior exceptional-ring controls.

The first broad Python attempt reached 92% and aborted when Matplotlib selected
the macOS GUI backend in the headless test process. No assertion failed. The
documented `MPLBACKEND=Agg` rerun completed cleanly. This environmental abort is
kept separate from the passing rerun.

## Corrected behavior

### 01A

- Cartesian coordinates produced by cardinal rotations retain the intended
  fixed radius; authored exact values remain available through strings or
  explicit binary64 tokens.
- Full-array copies of a generated direction retain its bounded trigonometric
  provenance.
- Periodic closed intervals admit both `0` and `2π` at the seam.
- Sphere-area enclosures are derived from exact rational data when the amplitude
  has a rational square root. The exact `299/39800` control is enclosed.
- A nonempty PARTIAL singleton may have exact zero measure.
- Artifact validation binds every referenced pose to its profile/query and
  reruns the production source FK on the referenced joint angles.
- The linked Lab mode can represent a derived plane angle with an explicit
  radian uncertainty. The specific `(1,.5,.5)`, `p=(2,0,0)`,
  `λ∈[-1e-16,1e-16]` case is displayed as unresolved and never assembled.

The opening `λ=0` section has closed intervals
`[0, asin(7/9)]` and `[π-asin(7/9), 2π]`. Their combined measure remains
`2π-2 acos(7/9) = 4.923837669363099 rad`.

### 02

- Set intersection, containment and membership now share one closed periodic
  endpoint convention.
- Literal stop admission no longer inherits a search tolerance.
- Tiny positive tool lengths and near-fold radial images use signed squared gaps
  and stable half-angle forms.
- Negative calibration retains the physical component index and active bound.
- Limit records require complete, nonduplicated query coverage and explicit
  category payloads.

Certified adaptive sphere bounds (02.4) and physical continuation (02.5) remain
outside the delivered scope.

### 03

- B events carry exact squared radii and branch conditions. Irrational display
  coordinates are rounded only after algebraic membership is established.
- Python and JavaScript recover 81/81 strict-interior exceptional rings for the
  integer 1–12 control and preserve the same event types under rescaling.
- B point, ray and direction results agree at the exceptional contact.
- C axial containment uses exact authored comparisons; zero-tool vertical
  contact uses factored triangle gaps.

The generic positive-offset C cap cover, Lab promotion and reconstruction remain
held.

### 04

- Limited B/C decisions enforce ideal-set containment before accepting a
  numerical witness.
- Near-tangent triangle angles use factored half-angle constructions and retain
  both distinct roots until equality is established.
- An unresolved root census cannot produce an exhaustive NO.
- The eight-branch export gate checks the exact branch identities, uniqueness,
  literal stop admission, production FK and independent fixed-pin FK.

Profile-aware Lab work and the separate D/F/G study remain held.

### 05

- Inversion labels now require assembly and the appropriate Grashof class.
  Nonassembled, non-Grashof and change-point records have distinct labels.
- Analytical winding is present only when the strict whole-turn record supports
  it. Local regularity is a separate field.
- Near-contact elbow branches use stable half-angle geometry.
- Tilted-plane extrema use a direct cross product on a private copy, preserving
  small spans and caller array ownership.
- Every lift export carries replayable geometry, target, section angle and query
  identity. The release gate exercises all 20,736 actual marked records.

The parameter UI, changed-yoke/offset reconstruction and any universal
length-only spatial criterion remain held.

## Remaining evidence boundary

The corrective Lab source and browser test encode the specific derived-plane
case, but this environment did not permit a fresh local-file browser run: the
allowed browser surface rejected `file://` control, and no permitted renderer
was available through that surface. A replacement screenshot is therefore not
claimed. Resume by running `check_uru_hardening_browser.cjs` offline with the
approved Playwright/Chrome paths, then inspect the generated physical panel and
direction-space panel for the specific uncertainty query.

No measured physical-motion campaign was run. No local trace, sampled grid,
rounded event coordinate or planar restriction is promoted to a global spatial
certificate.
