# PA-04 Pass 1 closeout

PA-04 Pass 1 is complete. The reciprocal comparison found one local numerical
anchor encounter and one returned candidate that required direct fallback.
Neither assisted run was faster. Four recorded winding scores agreed with
the frozen references. This closeout started zero research solves and the
ledger remains 12 historical + 6 confirmation + 4 reciprocal charges.

| Target | Direct | Assisted | Recorded result |
| --- | ---: | ---: | --- |
| uru-0.68-0.14-0 | 4.4259 s | 8.1405 s | The candidate returned with raw A winding +1 and no anchor match. Direct fallback produced the accepted −1. |
| uru-0.98-0.24-0 | 7.4289 s | 7.5507 s | The candidate reached the nominated anchor locally, aligned to winding 0, and used no fallback. Both methods took 526 accepted steps per ray. |

These are two reciprocal training controls. The unmatched candidate's raw
winding remains unaligned, unscored, and supported at one resolution. Its
relationship to the nominated component remains unresolved.

## Review repairs

- **Portable capsule admission.** The exact source and standalone hashes still
  bind the bytes in a stored capsule. Body and joint order, kinds, attachments'
  connectivity, ground, roles, coordinate declarations, and designated axes
  must match the regenerated declarations. The serialized source joint map
  and output map must also match. Reference length and body-local translations
  are compared at up to \(10^{-9}\) times the regenerated reference length.
  Relative attachment rotations use a geodesic angle of up to \(10^{-9}\) rad.
  Each bound is capped by its corresponding SF4 independent physical
  tolerance. The zero anchor, source residual, fast closure, and independent
  body checks still apply at their original tolerances.
- **Timed scoring.** A returned receipt and final returned evidence with
  admitted witness, verified behavior, source verification, and an aligned
  anchor result are required to score winding. An unfinished computation can
  retain its result under the diagnostic `partial_result` field. Timeout
  score and agreement are null even if worker output was computed before
  the receipt closed.

The independent Linux review reproduced a hash-only rejection from 30 and 28
changed floating values of at most \(2.36\times10^{-16}\). The archived fixture
replays the first case's recorded Linux fields and reproduces its exact
regenerated hash on this host before exercising the live loader. It also
checks rejection of changed maps, changed stored hashes, and a material
elbow-frame change that preserves the zero assembly. The shipped reciprocal
audit succeeds on this Mac. The independent Linux stderr and the successful
audit are preserved separately in the closeout archive.

## Offline diagnostics

| Target | Closest pair | Candidate → direct median | Candidate → direct max | Direct → candidate max |
| --- | ---: | ---: | ---: | ---: |
| uru-0.68-0.14-0 | 0.59752274 | 1.35790636 | 2.15041001 | 2.21047469 |
| uru-0.98-0.24-0 | 0.00088363 | 0.00371512 | 0.01080882 | 0.01156991 |

Distances are discrete nearest-sample measurements on both saved rays in
each target geometry. The physical state metric is the maximum of normalized
body translation, body rotation in radians, and U-cross rotation in radians.
The closest pair was checked with the scalar implementation. Wrapped chart
distances are separate diagnostics. The space between sampled states and
continuous component connectivity remain unresolved. Direct-target
trajectories are offline scoring data.

**Candidate prefixes.** Each ray shows the current and running-minimum physical
gap to its known anchor against accepted steps and arclength. Initial gaps
were 3.1246 and 2.1526. For the second candidate's positive ray, the minimum
saved-point gap was 0.01610, and the archived localized gap on segment 74–75
was \(6.16\times10^{-16}\). The diagnostic uses the recorded localization
as-is. These two observations leave both a prospective step budget and an
initial-distance cutoff unvalidated. Step count and arclength measure saved
work, with no per-step wall times available.

## Figures and evidence scope

**Analytical positive-control parameter slice.** At fixed source witness
\(q_0=(0.4,-0.6,1.25,0.45,-0.35)\), each design uses its own forward-generated
tool point \(p(r,t)\), where \(r=L_2/L_1\), \(t=\mathrm{offset}/L_1\), and
\(L_1=1\) m. The known unrestricted U-shoulder/R-elbow/U-wrist 5R oracle
evaluates both wrist-shell margins. Parent sphere coverage is COMPLETE at
\((0.68,0.14)\) and PARTIAL at \((0.98,0.24)\). The contour interpolates the
zero margin over the display grid. The solver's measured A winding remains
a separate trace property.

**Feasible fixed-lambda circle.** In ZYZ_WORLD with identity basis and
reference and local direction \(e_z\), the output lies in the great-circle
plane spanned by \(e_z\) and \((\cos\lambda,\sin\lambda,0)\).
Both examples use \(\lambda=0.8343065114048661\) rad and
\(\beta=\beta_0+A\). The analytical feasible arc is \(2\pi\) for the first
case and 4.6120599985 rad for the second. The second endpoints in relative
A are −2.4965581939 and 2.1155018046 rad. The colored dots are saved positive
h/4 ray samples. The second unwrapped span is 4.6119273897 rad. The first
unwrapped span of about 6.28366 rad includes a numerical overshoot and the
circle coverage is \(2\pi\).

**Confirmed motion.** Each row synchronizes the mechanism, unwrapped A, and
source pointing on the sphere. The mechanism panels use the same metre scale
and fixed camera, with one constant center per row. The dashed virtual ground
is fixed. Joint glyphs identify the U and R axes, with A on the virtual U.
Arrows indicate traversal. The 33 GIF frames select actual accepted samples
by normalized arclength on each positive h/4 ray. Playback phase describes
arclength, independent of physical time.

All three figures are available as SVG and 300 dpi PNG, with JSON data. The
motion figure also has a synchronized GIF. Commands, render checks, and
provenance are in the archive. The measured producer remains `1a5a816` and
the frozen producer source identity remains
`3b333afc5e1f4f4454b4372c3006d9b7a58998ee4dec5144038dd42d258e7eca`.
The live fixes and plots are later code.

The numerical results retain `mechanism_explorer_only`,
`UNRESOLVED_SOURCE_COMPONENT`, and `accepted_for_reconstruction=false`.
The analytical controls cover this known family across admissible assemblies.
General UURU classification, nominated source-component completeness,
and reconstruction qualification remain open. The selected planar 2D slice,
four normalized radii, and square bipyramid are retained.

## Next experiment

A [bounded direct transect](PA_04_DIRECT_TRANSECT_PROPOSAL.md) is proposed.
It awaits its own authorization and remains unexecuted.
