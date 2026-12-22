# Current Scientific Status

**Status:** ACTIVE ledger (snapshot, not a plan)
**Last updated:** 2026-12-16 (H13H remains a documented stop; corrected diagnostic software was exercised into review-corrected H13H-2/3/4 receipts under separate paths; historical H13H-0…6 receipts remain authoritative for the stop; independent source refinement failure ~0.5229 vs 0.02 joins unresolved intervals; source policy not validated; no frozen H13H config; H12 compact hub remains the current closeout at `STITCHING_CONTROL_BLOCKED`; L5 remains `parent_incomplete`)

This is the only live status ledger. Future work belongs in [ROADMAP.md](ROADMAP.md).

## Parameter Atlas spatial controls

As of December 11, 2026, two nominated numerical UURU controls have
three-resolution signed axis-A winding of −1 and 0. PA-04 Pass 1 has four
measured attempts across these two training controls. One assisted candidate
had a numerical anchor encounter and one required direct fallback. Neither
assisted attempt was faster. The subsequent six-parent direct transect used
18 jobs with zero retries, giving 40 cumulative charges. Its six reported
ray span comparisons agreed within the receipt tolerances. Source-component
correspondence, broader corpus coverage and reconstruction acceptance remain
open. The [ten-arm workspace atlas](paper/interactive/pointing_lab/workspace_atlas/index.html)
validates analytical reference workspaces for the restricted control and
adds an FK-driven facsimile. See the [current PA checkpoint](methods/parameter_atlas/PA_CURRENT_CHECKPOINT.md)
and [mesh integration receipt](paper/interactive/pointing_lab/MESH_ROBOT_RECEIPT.md).

## Six-family offline pointing controls

The December 12 Pointing Lab implementation adds the RSR and axial RRS
families to the existing A–D controls. F shares the ideal direction set
of B and has independent source lifts and returned control traces.
G's axial wrist has an empty regular full-pointing set and exceptional
point and surface strata. Its measured return visits one of the two
isolated directions in the nominated fixed-azimuth section. The measured
children support local control evidence. See the
[offline lab and implementation index](paper/interactive/pointing_lab/FAMILY_IMPLEMENTATION_INDEX.md)
and [six-family review](../results/pointing_families_six/REVIEW.md).

## Pointing research releases 01A–05

The December 16 source program remains separate from the stopped L5
reconstruction campaign and from historical six-family evidence. The
[review-corrected 01A–05 bundle](../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/manifest.json)
is the current implementation reference. Its independent diagnostic moved from
2/25 on the recorded old behavior to 25/25 after correction, and its focused
source suite passed 389 tests. The pre-review release directories remain intact
as historical evidence; they are not the corrected reference solvers. The
current component manifests are [01A hardening](../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/work01a/manifest.json),
[02 physical limits](../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/work02/manifest.json),
[03 B/C exact sections](../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/work03/manifest.json),
[04 B/C limits](../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/work04/manifest.json),
and [05 planar embeddings](../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/work05/manifest.json).

- Work 02.1–02.3 pass. Certified adaptive sphere bounds (02.4) and the
  separate physical-motion study (02.5) remain unimplemented/`NOT_RUN`.
- Work 03 has exact Python and DOM-free browser source for the two B rings,
  plus C zero-tool, axial and pointwise equatorial sections. The generic
  positive-offset C cap cover, Lab integration and reconstruction remain
  skipped.
- Work 04.1–04.2 pass for limited B/C source queries. Profile-aware Lab work
  and D/F/G comparisons remain separate.
- Work 05 source records, oriented frames, A/B/C lifts and counterexamples
  pass while preserving all six legacy leaf identities. The parameter-plot
  UI and yoke/offset continuation are `NOT_RUN`; the universal length-only
  criterion remains open.

**Work 02C restricted URU reconstruction.** The
[Work 02C authoritative release](../results/pointing_program/02c_uru/2026-12-17_work02c_release_authoritative/manifest.json)
is the current implementation reference. The
[review-corrected 02B release](../results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_review_corrections_final/manifest.json)
and its earlier V2 release remain intact as historical review evidence. The
earlier 02C packaging candidates likewise remain separate historical evidence. Solver
V3 keeps direct position independent of direction sampling and adds the complete
integer half-angle partition required for the retained five-stop cases. Across
the 608,463 screened grid positions it records 472,427 constructive `YES`,
136,036 proved `NO` and zero open nodes. The historical 158,385-row replay is
22,349 `YES`, 136,036 `NO`, zero `UNKNOWN` and zero disagreements. These are
point decisions, not whole-cell or volume claims.

The three central sections contain 288,596 `PARTIAL` and 194,632 `NONE`
samples with zero position-open nodes. Two independently seeded positive runs
recover all 8,000 forward-generated configurations. An independent
circular-intersection challenge reconstructs all 56,564 headings at 928 points
labeled `FULL`; the separate project direction solver still returns `UNKNOWN`
for 288 of those headings. The mixed 5,973-case challenge deliberately retains
601 `UNKNOWN` classifications. Neither finite challenge is a complete-sphere
certificate.

The exact reviewed five-stop missing-direction result remains profile-specific:
it proves an empty **full-pointing** workspace, not empty reach. The locked
$q_5=0$ W shell and the offset-pitch and polar-hole counterexamples remain
separate exact controls. Solver V3 also covers edited and turn-shifted limits,
locked-pitch contacts and authored decimal boundaries while declining an
exclusion whenever its complete partition cannot be established.

The fresh export reproduces 59 OBJ files, but full-precision replay finds 1,858
of 734,164 limited-reach triangle centers outside the allowed workspace. The
smallest nonzero arm defect is arm 10 with 11 excluded centers; arm 06 is the
zero-defect control. Limited mesh volumes, cavities and boundary topology remain
`BLOCKED`. Resumption requires signed-yaw-preserving extraction, splitting cells
at the yaw crease, local neighbor refinement, shifted 52/76-grid comparisons and
independent interior samples. No sampled direction set, node grid or mesh is
promoted to a global certificate. Work 02.5 physical motion remains `NOT_RUN`.

The dedicated Solver-V3 offline-browser gate passes the arm 09 refined-atlas
handoff through the exact `NO` section and articulated two-pane Lab, downloads
all 1,858 flagged centers, and confirms arm 06 as the zero-defect control. Its
four screenshots record zero network requests and zero console errors.

Each release separates analytical references, measured returns and new
numerical estimates. None promotes a sampled grid, local trace or planar
restriction to a global spatial certificate. The historical corrective 01A–05
browser replay and replacement screenshot remain `BLOCKED`; the new 02C
interface instead has its own passing offline-browser evidence and does not
rewrite that earlier gate.

**Work 02D development comparison.** The independent cylindrical and
Cartesian paths recover an arm 10 interior on the targeted cut, retain the
arm 09 midpoint exclusion between reachable endpoints and reproduce W's
separated ray intervals. The blind full arm 10 cut leaves the target's cell
open. The baseline and point-evidence gates pass for their exercised
scope. Discovery, matched-cost selection, quantitative volume and topology
remain held. The 02C solver stays the point reference. The Atlas and Lab
apply profile-specific full-pointing proofs and exclusions before displaying
sampled candidates. See the [02D methods and disposition](pointing_program/02D_URU.md)
and [offline review](../results/pointing_program/02d_uru/2026-12-17_work02d_review/index.html).

**Work 02D.1 development checkpoint.** The pointing tools separate reach,
requested heading, coverage and the finite sample result. The W theorem
handles symmetric pitch and lifted half-pitch containment under their
respective premises. The B1 strip runs recover the arm 10 pocket at the
reviewed height in all three 2,048-strip phases. A blind 3D run still leaves
the pocket open. See the [methods and disposition](pointing_program/02D1_URU.md)
and [offline comparison](../results/pointing_program/02d1_uru/2026-12-17_work02d1_review/index.html).

## Machine-readable rung labels

```text
trusted_exact_reference
local_only
parent_incomplete
scaffold_only
deferred
rejected_hypothesis
mechanism_explorer_only
```

## Rung ledger

| Rung | Label | Current evidence | Missing gate | Strongest supported statement |
|---|---|---|---|---|
| L3 planar 3R | `trusted_exact_reference` | Exact fixed-position four-bar reduction; designated-link rotatability; independent validation | None for reference role | Exact fixed-position four-bar reduction and designated-link rotatability recover planar dexterity |
| L4 spatial 4R | `local_only` | One-DOF source mechanism and local orientation-curve machinery; proximal exact-U traced-arc match | Global component-complete certificate | One-DOF source mechanism and local orientation-curve machinery exist; global certification remains incomplete |
| L5 spatial 5R | `parent_incomplete` | Source-parent atlas, images, fibers, hardening infrastructure (V06A–E / H0–H6); R3A five-point SURU positive-control software; R3A-H0–H12 evidence law, package authority, grid-local strict Hausdorff, and semantic closeout recomputation; frozen `--mode full` five-probe hub at `results/l5_reconstruction/r3a/` with `package_kind=full_closeout` and `semantic_revalidation=true` records `campaign_blocker=STITCHING_CONTROL_BLOCKED` and `accepted_reconstruction=false`; all five probes have `direct_complete=true` with zero fine/coarse Hausdorff and zero refinement; R3A-H13 §1 locked invariants recorded; H13A analytical c-domain dispatch, H13B projected-seed discovery, H13C honest trace termination, H13D resolution-aware curve rasterization, H13E diagnostic source-control pilot config, H13F five-probe source-control config, and H13G evidence-safe corrective software exist without replacing the H12 hub; H13H closed as a documented stop retaining `REQUIRED_INTERVALS_UNRESOLVED` after bounded continuation escalation, with source policy not validated and no frozen H13H config | Source `h=c` stitching control (unresolved `c` intervals and failed source-vs-direct reconstruction); natural column is not interpreted; no accepted child reconstruction | Positive-control geometry, oracle, direct IK, h=c control, frozen-lambda UURU branches, confirmation-cell column, re-seeding, child-Jacobian neighbor transversality, source-Q chart overlap, family/source-control interval gaps, reconstruction-pass law, and evidence readout exist; empty reconstruction cannot pass; a finite sample bank is not a complete global foliation; campaign closeout is `STITCHING_CONTROL_BLOCKED`; five-point accepted cover is not a complete parent or a foliation |
| L6 spatial 6R | `scaffold_only` | Dimensional/task contracts and L6 scaffold stubs | Independent full-`SO(3)` reference and proven nesting | Dimensional/task contracts exist; independent full-`SO(3)` reference and reconstruction are not implemented |
| L7 spatial 7R | `deferred` | Dimensional/gauge framing only | L6 completion and redundancy contract | Redundancy/gauge formulation is architectural only |

## Required negative statements

- No fixed-axis `UUUR` child is accepted (`REJECTED` / `rejected_hypothesis`).
- No L5 child family is currently accepted for reconstruction; an exact returned component is not admissible until R3A-H family gates pass.
- A finite sample bank of `h=c` fibers or frozen-lambda leaves is not a complete global foliation.
- Campaign factorization remains `unresolved`; empty accepted children do not earn `no valid recombination`.
- V07 / L6 implementation is held pending parent/continuation completeness and an independent orientation reference.
- Spatial-four-bar explorer outputs are `mechanism_explorer_only` laboratory evidence, not manipulator-workspace evidence, until source-chain provenance and reconstruction exist.
- A numerical mechanism predicate may support a semi-analytical method only when numerical status, confidence, and exact fallback are explicit.
- The planar 3R case remains the trusted calibration reference; it is not proof of a universal spatial Grashof inequality.

## V06 / L5 closeout line (H7–H10 follow-up)

```text
current fixed-axis UUUR construction rejected as h=c fiber equivalence;
R3A SURU→UURU positive-control software implemented at five frozen points;
R3A-H0–H12 evidence law, package authority, and grid-local strict comparison landed;
frozen full-mode closeout records STITCHING_CONTROL_BLOCKED;
accepted_reconstruction remains false;
L5 remains parent_incomplete;
R3A-H13 locked invariants recorded; H12 hub remains current;
H13A analytical c-domain dispatch exists;
H13B projected-seed discovery exists;
H13C honest trace termination exists;
H13D resolution-aware curve rasterization exists;
H13E diagnostic source-control pilot config exists;
H13F five-probe source-control config exists;
H13G evidence-safe corrective software exists;
H13E P1/P4/P5, H13F P1–P5, and H13G P1/P4/P5 diagnostic campaigns remain `STITCHING_CONTROL_BLOCKED` under gitignored `outputs/`;
H13H closed as a documented stop with `REQUIRED_INTERVALS_UNRESOLVED`;
H13H review corrections landed for replay/gate/study trustworthiness without regenerating historical receipts;
corrected software was exercised into review-corrected H13H-2/3/4 receipts (separate paths); historical H13H-0…6 identities remain the stop authority;
an independent source fine/coarse refinement failure (~0.5229 versus the 0.02 limit) remains alongside unresolved intervals;
source policy is not validated; no frozen H13H config was created;
H13I remains blocked on source-policy validation;
the H13 freeze rule is not claimed;
general 5R factorization remains unresolved;
R3B and L6 remain held;
V07A held pending parent/continuation completion.
```

See ADR-047, ADR-051, ADR-055, ADR-056, ADR-057, ADR-058, ADR-059, ADR-060, ADR-061, ADR-062, and ADR-063 in [reference/DECISIONS.md](reference/DECISIONS.md). Package authority: [methods/R3A_H11_ACCEPTANCE_AUTHORITY_HARDENING.md](methods/R3A_H11_ACCEPTANCE_AUTHORITY_HARDENING.md). Metric repair: [methods/R3A_H12_DIRECT_COMPARISON_METRIC_REPAIR.md](methods/R3A_H12_DIRECT_COMPARISON_METRIC_REPAIR.md). H13 locked invariants and H13A–H13F source-control work: [methods/R3A_H13_SOURCE_CONTROL_COMPONENT_AND_COVERAGE_CLOSURE.md](methods/R3A_H13_SOURCE_CONTROL_COMPONENT_AND_COVERAGE_CLOSURE.md). H13G corrective follow-up: [methods/R3A_H13G_NARROW_CORRECTIVE_FOLLOW_UP.md](methods/R3A_H13G_NARROW_CORRECTIVE_FOLLOW_UP.md). H13H documented stop: [methods/R3A_H13H_DOCUMENTED_STOP.md](methods/R3A_H13H_DOCUMENTED_STOP.md). H13H review corrections: [methods/R3A_H13H_REVIEW_CORRECTIONS.md](methods/R3A_H13H_REVIEW_CORRECTIONS.md). Review-corrected study: [methods/R3A_H13H_REVIEW_CORRECTED_CONVERGENCE_STUDY.md](methods/R3A_H13H_REVIEW_CORRECTED_CONVERGENCE_STUDY.md). Hub: [results/l5_reconstruction/r3a/index.html](../results/l5_reconstruction/r3a/index.html).

## What is not claimed

- Complete 5R fixed-position parent component
- Conforming global parent triangulation
- Accepted UUUR or other L5 child equivalence
- Complete \(S^2\) coverage
- Complete `h=c` or natural-lambda foliation
- Descriptor discovery or broad spatial-four-bar atlas as workspace method
- Authorization to begin V07A
