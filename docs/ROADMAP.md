# Roadmap

## Parameter-space checkpoint — 2026-12-11

The [current PA checkpoint](methods/parameter_atlas/PA_CURRENT_CHECKPOINT.md)
records the portable capsule and timed-score repairs, completed reciprocal
comparison, and offline evidence. The [review and staged plan](methods/PARAMETER_SPACE_CHECKPOINT_REVIEW_AND_PLAN.md)
and the [research progression](research/PROGRESSION_TO_PARAMETER_SPACE.md)
preserve the relationship to the reconstruction program. The
[planar/spatial bridge](theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md) describes
the restricted analytical control. The authorized direct transect completed
18 jobs, and the [analytical slice](assets/parameter_space_bridge/transect_slice_and_3d_pointing.pdf)
shows the six measured designs. The [ten-arm pointing atlas](paper/interactive/pointing_lab/workspace_atlas/index.html)
provides analytical parent reference sets for the structured control.
Existing H13I, L5 and other scientific gates apply.

**Status:** ACTIVE (future dependency gates only)
**Authority:** This file is the sole forward plan. Historical sprint numbering lives under `archive/`. Current evidence lives in [CURRENT_STATUS.md](CURRENT_STATUS.md).

---

## Pointing Lab research program · 15 December 2026

The [eight-part program](pointing_program/README.md) extends the analytical and
experimental work on the six-family Pointing Lab at `c48dfd9`. It preserves the
distinction between exact set membership, measured components and reconstruction
of a parent. The [Codex guide](pointing_program/CODEX.md) orders the following work.

1. Record the URU derivation, parameter maps, numerical methods and replay.
2. Introduce joint limits in physical source coordinates, starting with yaw and elbow.
3. Resolve RUU boundary events and bound UUR pointing by target inclination.
4. Transfer joint limits after each matching ideal reference is verified.
5. Extract the planar motions and test designated Grashof behavior.
6. Compare transported direction sets with the sweep of distal dexterous positions.
7. Reproduce URU without grouping axes, then separate the shoulder axes.
8. Retain roll and test offset terminal axes through a moving 5R query.

The analytical controls in 02, 03 and 05 can proceed after 01. Work on 06–08
starts with the isolated comparisons described in the program. H13H remains a
documented stop. H13I is conditional, L5 is `parent_incomplete`, and L6 remains
`scaffold_only`. The R3–R6 requirements below still govern numerical reconstruction.

**December 16 corrective checkpoint.** Review-driven corrections for 01A–05
now pass all 25 independent diagnostic groups and 389 focused source tests. The
[fresh corrective bundle](../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/manifest.json)
is the current implementation reference; the earlier release directories are
preserved as historical evidence. Corrective browser replay remains blocked,
so no replacement visual-inspection pass is recorded. The next scientific
gates remain certified 02.4 sphere patches, the 03.4 positive-offset C cap
cover, reviewed profile-aware Lab integration, and a separately authorized 05
yoke/offset continuation. These are not bypassed by the passing pointwise or
planar controls.

**December 16 Work 02B checkpoint.** The restricted Family-A atlas now has
direct position reconstruction, a verified locked-wrist shell, and an exact
five-stop full-pointing exclusion. The
[review-corrected 02B release](../results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_review_corrections_final/manifest.json)
preserves the ideal atlas, all ten frozen arms and W, and supersedes the
[historical V2 release](../results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_v2_lab_release/manifest.json)
without rewriting it. Solver V2 resolves the signed-yaw, literal-lock,
long-tool, nested-coverage and authored-provenance controls. Of the review's
158,385 screened-in former unknown nodes, production records 22,349
constructive `YES`, 135,938 distance `NO` and 98 guarded refinement
`UNKNOWN`; these are node decisions, not whole-cell coverage.

The thin-shell physical control now passes its vertex and centroid audit, but
all limited meshes remain blocked from quantitative promotion. Arm 02 is the
smallest residue, with four unknown nodes, a 0.0068127862 envelope gap, two
centroids over budget and 62 of 512 diagnostic centroids classified direct
`NO`. The next mesh gate is outward-rounded resolution of those wrist boxes
plus shifted/refined whole-cell reconstruction and all-vertex/all-centroid
containment. This remains a restricted 02.4 advance, not completion of the
general adaptive sphere-patch gate: arbitrary continuous wrist boxes, other
profiles, certified direction-patch coverage, collision and global topology
remain open. Work 02.5 physical motion remains separately `NOT_RUN`.

**December 17 Work 02C checkpoint.** The
[Work 02C authoritative release](../results/pointing_program/02c_uru/2026-12-17_work02c_release_authoritative/manifest.json)
is now the implementation reference; all 02B releases and earlier 02C packaging
candidates remain historical and unchanged. Solver V3 closes the 98-node five-stop position residue: the
158,385-row replay is 22,349 `YES`, 136,036 proved `NO` and zero `UNKNOWN`, and
the 608,463-position grid has no open nodes. Central XY/XZ/YZ sections likewise
have zero position-open nodes. Two seeds recover 8,000/8,000 forward positives.

Coverage remains deliberately incomplete. The mixed challenge retains 601
`UNKNOWN` cases, and the project direction solver retains 288 `UNKNOWN`
headings even though an independent construction finds witnesses for all 56,564
challenged headings at 928 `FULL` targets. The next analytical gate is a
branch-complete angular/contact treatment for those cases, not conversion of a
finite direction set into a sphere certificate.

The refined exporter also exposes rather than hides its next gate: 1,858 of
734,164 serialized limited-reach triangle centers are direct exclusions. Mesh
volume, cavity and topology claims remain `BLOCKED`. Resume with arms 09 and 04,
arm 06 as the clean control, signed-yaw-preserving extraction, yaw-crease cell
splits, local neighbor refinement, shifted 52/76 comparisons and independent
interior samples. Work 02.5 physical motion remains `NOT_RUN`.

**December 17 Work 02D checkpoint.** The [02D development comparison](pointing_program/02D_URU.md)
leaves both reconstruction methods experimental. Start the next geometry
pass with blind recovery of the open arm 10 cut cell. Resolve the yaw-stop
crease there, then repeat the primary cuts at 52 and 76 divisions over the
declared phases. Run a frozen common-probe comparison against rebuilt
A-refined after discovery passes, with matched cost and explicit
abstentions. Quantitative volume and topology each require independent
acceptance evidence. The [offline review and gate records](../results/pointing_program/02d_uru/2026-12-17_work02d_review/index.html)
give the exact remaining cases.

**December 17 Work 02D.1 checkpoint.** The
[02D.1 comparison](pointing_program/02D1_URU.md) records the scoped pitch proof
and the verified missing-heading replay. All three 2,048-strip phases recover
the arm 10 pocket at the reviewed height. The blind nonzero-height B1 and
independently seeded Cartesian runs leave it open. Resume at the smallest
retained slab with an independently verified positive neighborhood, then
repeat the shifted cuts before matched confirmation. The 02C reconstruction
remains the default.

## R0 — Canonicalize the project contract

**Question:** Can a new reader find one thesis, one status ledger, one ladder, and one roadmap?

**Required inputs:** Cleanup sprint documents and existing theory/ADR corpus.

**Deliverable:** Canonical docs hierarchy; archived lineage; root hygiene.

**Pass/fail gate:** One thesis, one status ledger, one active ladder, one roadmap; internal Markdown links resolve; no scientific-behavior change.

**Blockers:** None for documentation work.

---

## R1 — Freeze the mechanism-behavior certificate

**Question:** Can planar and spatial explorers emit semantically compatible behavior records without claiming the same theorem?

**Required inputs:** [theory/MECHANISM_BEHAVIOR_AND_STITCHING.md](theory/MECHANISM_BEHAVIOR_AND_STITCHING.md); existing planar and spatial explorer outputs.

**Deliverable:** Family-independent behavior result contract (circuit, designated coordinate, completeness, uncertainty, provenance).

**Pass/fail gate:** Compatible behavior records with declared domain; no false workspace promotion.

**Blockers:** R0 canonical language.

---

## R2 — Complete an independent L4 reference

**Question:** Does at least one spatial 4R fixed-position family have a trusted behavior certificate and independent task-image comparison?

**Required inputs:** Spatial 4R source fiber; orientation-curve machinery; component handling.

**Deliverable:** Component-aware L4 behavior certificate and independent orientation-curve validation.

**Pass/fail gate:** Trusted L4 behavior certificate + independent task-image comparison for one family.

**Blockers:** Incomplete global component certification (`local_only` today).

---

## R3 — L5 family construction and stitching

**Question:** Can source-derived one-DOF mechanism families reconstruct independent \(S^2\) pointing evidence with declared completeness and uncertainty?

### R3A — Five-point positive-control reconstruction

Use an unrestricted idealized `U_shoulder-R_elbow-U_wrist` 5R source with an analytical pointing oracle. Freeze five Cartesian probes: deep pointing-complete, inner-complete, inner-incomplete, outer-complete, and outer-incomplete.

Compare four columns:

```text
analytical direction oracle
independent source-chain target-direction IK
stitched source h=c control fibers
stitched exact virtual-coordinate UURU natural leaves
```

The natural child fixes one coordinate of an exact virtual-spherical chart, then follows its own frozen-geometry one-DOF branch. It is not required to remain on the earlier `h=c` pointing level set.

**Required inputs:** R1 certificate vocabulary; shared pseudo-arclength continuation; source-chain FK/Jacobians; [methods/NATURAL_LEAF_FAMILY_CONTRACT.md](methods/NATURAL_LEAF_FAMILY_CONTRACT.md).

**Deliverable:** Five-point analytical/numerical truth, source-control reconstruction, exact `UURU` leaf family, re-seeding/transversality/chart audits, accepted-child union, and three-way comparison dashboard.

**Pass/fail gate:** All five direct classifications agree with the analytical oracle; accepted natural leaves reconstruct the direct pointing image within one declared confirmation-cell diameter, with zero strict false positives and stable refinement.

**Blockers:** No accepted L5 child today. The current fixed-axis `UUUR` remains rejected only as the selected `h=c` source-fiber equivalence. R2 may proceed in parallel and is not a hard blocker for this controlled L5 positive control.

Detailed execution: [methods/R3A_L5_FIVE_POINT_EXECUTION.md](methods/R3A_L5_FIVE_POINT_EXECUTION.md).

#### R3A-H — Evidence hardening gate

The merged R3A software establishes the positive-control arm, oracle, direct IK kernel, source `h=c` control, spherical charts, and frozen-`lambda` `UURU` branch kernel. Before the five-point campaign may issue an accepted reconstruction, harden:

```text
stage dependency and artifact authority
deterministic geometry/artifact identity
direct numerical confirmation as an independent reference
real branch re-seeding consistency
actual child-tangent family transversality
source-space duplicate and chart-overlap semantics
c/lambda interval completeness
negative-probe feasible-set recall
real evidence visualizations and reduced end-to-end CI
```

**Pass/fail gate:** The current ceremonial family audits are replaced by evaluative gates; empty or missing reconstructions cannot pass; all five points receive an honest direct/source/natural set comparison.

Hardening execution: [methods/R3A_HARDENING_EXECUTION.md](methods/R3A_HARDENING_EXECUTION.md).

#### R3A-H7–H10 — Full-mode acceptance and family-scope follow-up

H0–H6 landed an honest unaccepted full-mode hub. Before any controlled cover may be accepted, distinguish not-applicable from unevaluable metrics, compute two-resolution refinement, scope re-seeding and family admission per leaf, freeze chart responsibility and parameter-domain completeness, and compact campaign artifacts.

```text
H7  metric applicability + actual refinement
H8  component-scoped re-seeding + leaf-scoped admission
H9  chart responsibility + parameter-domain completeness
H10 artifact authority + compact full-campaign closeout
```

**Pass/fail gate:** A complete-sphere reference can pass the false-positive sub-gate; missing refinement remains unevaluable; `ci`/`smoke` cannot accept; an honest first-failing-column closeout is valid. R3B and L6 remain held.

Follow-up execution: [methods/R3A_H7_H10_FOLLOWUP_EXECUTION.md](methods/R3A_H7_H10_FOLLOWUP_EXECUTION.md).

#### R3A-H11 — Acceptance-authority hardening before the frozen full rerun

H11 preserves the H7–H10 experiment while hardening the authority boundary around its final run:

```text
package mode/probe/config/provenance fidelity
overlap-band responsibility-transition audits
leaf-pair chart correspondence
returned-set claim narrowing
budget-exhaustion and topology-event honesty
CI test-fixture isolation
strict full-closeout packaging
```

**Pass/fail gate:** A diagnostic package cannot resemble a full package; only actual overlap-band handoffs create required chart audits; required truncated bins remain unresolved; CI is green; and `--full-closeout` accepts exactly one clean, five-probe, full-mode campaign with one explicit first-failing-column outcome.

**H11E disposition withdrawn:** The H11E package itself is authoritative, but its `DIRECT_REFERENCE_BLOCKED` interpretation is not. The H12 rerun replaced the compact hub.

Hardening execution: [methods/R3A_H11_ACCEPTANCE_AUTHORITY_HARDENING.md](methods/R3A_H11_ACCEPTANCE_AUTHORITY_HARDENING.md).

#### R3A-H12 — Direct-comparison metric repair and closeout revalidation

```text
same-grid strict Hausdorff representatives
ambiguous-boundary exclusion from strict set distances
real non-nested-grid refinement regressions
RETURNED_SET_PASS distinct from component identity
package-side probe and global blocker recomputation
clean frozen five-probe rerun
```

**Pass/fail gate:** A complete-sphere direct result has zero Hausdorff and zero refinement on both declared grids; found boundary cells cannot fail the strict gate; the full-closeout packager independently reproduces every per-probe classification, disposition, and blocker plus the global blocker.

**Recorded H12 closeout:** Frozen `--mode full` at producer `9505a87` packaged as `full_closeout` with `semantic_revalidation=true` records `STITCHING_CONTROL_BLOCKED`. Direct-vs-oracle Hausdorff and refinement are zero on all five probes. Source `h=c` reconstruction fails with unresolved `c` intervals. Do not interpret the natural column. L5 remains `parent_incomplete`. R3B remains held.

Execution: [methods/R3A_H12_DIRECT_COMPARISON_METRIC_REPAIR.md](methods/R3A_H12_DIRECT_COMPARISON_METRIC_REPAIR.md).

#### R3A-H13 — Source-control component and coverage closure (queued)

H13A–H13F source-control work exists on separate diagnostic configs. H13G evidence-safe corrective software exists as a diagnostic opt-in (`h13g_evidence_safe_v1`); its P1/P4/P5 tree remains `STITCHING_CONTROL_BLOCKED`. The H12 compact hub and frozen config remain authoritative. The §23 freeze rule is not claimed. L5 stays `parent_incomplete`. Direct-column metrics and natural-leaf parameters are not retuned while source control is blocked. `RETURNED_SET_FOUND` is declared-budget evidence; `COMPONENT_COMPLETE` stays reserved.

Execution: [methods/R3A_H13_SOURCE_CONTROL_COMPONENT_AND_COVERAGE_CLOSURE.md](methods/R3A_H13_SOURCE_CONTROL_COMPONENT_AND_COVERAGE_CLOSURE.md), [methods/R3A_H13G_NARROW_CORRECTIVE_FOLLOW_UP.md](methods/R3A_H13G_NARROW_CORRECTIVE_FOLLOW_UP.md).

#### R3A-H13H — Source-control failure localization and convergence (documented stop)

Closed as a documented stop. Source-only diagnostics, continuation/raster
diagnosis, and a P1/P4/P5 convergence study are recorded. Continuation effort
through 192 steps left required intervals unresolved
(`REQUIRED_INTERVALS_UNRESOLVED`). No three-probe candidate existed, so no
numerical policy was frozen and P2/P3 were not evaluated. Source policy is not
validated. The H12 hub was not replaced.

**Recorded closeout:** [methods/R3A_H13H_DOCUMENTED_STOP.md](methods/R3A_H13H_DOCUMENTED_STOP.md)
(ADR-063). Execution plan:
[methods/R3A_H13H_SOURCE_CONTROL_CONVERGENCE.md](methods/R3A_H13H_SOURCE_CONTROL_CONVERGENCE.md).

#### R3A-H13I — Frozen-source natural-family rerun (conditional follow-on)

After H13H validates a source policy, run all five probes through the direct,
source, and natural columns using the frozen source settings and unchanged natural
settings. Recheck direct and source validity before interpreting natural UURU.

**Pass/fail gate:** The existing first-failing-column law and strict semantic
full-closeout validation determine the result. Source success alone does not imply
an accepted natural reconstruction, complete parent, or global foliation.

**Blocker:** H13H source-policy validation remains unmet after the documented stop.
Handoff details:
[H13I handoff](methods/R3A_H13H_SOURCE_CONTROL_CONVERGENCE.md#11-h13i-handoff-and-subsequent-roadmap);
stop package: [methods/R3A_H13H_DOCUMENTED_STOP.md](methods/R3A_H13H_DOCUMENTED_STOP.md).

### R3B — Transfer and falsification

Apply the same direct/source/natural comparison to the existing `exact_two_u_5r`, `generic_5r`, and a near-architecture control. Determine which virtual-coordinate families remain exact, how chart choice changes individual leaf behavior, and whether the accepted family still reconstructs the parent pointing image.

**Pass/fail gate:** At least one non-positive-control architecture reproduces independent parent evidence, or the failure is localized to a documented construction/component/coverage gate.

### R3C — L5 behavior-atlas round trip and falsification

After a controlled natural-leaf reconstruction exists, build the first numerical mechanism atlas as a round trip:

```text
5R parent
  -> source-derived child corpus
  -> exact family identity + frozen geometry
  -> family support / canonical descriptors
  -> exact child behavior reference
  -> directed numerical atlas + OOD fallback
  -> held-out 5R reconstruction
```

The order is deliberate: **manipulator → mechanism first** discovers which families and which parameter-space regions matter; **mechanism → atlas second** fills and refines those regions; **atlas → manipulator last** tests whether the compressed predicate preserves the parent pointing result.

Family identity is structural and role-aware. A child is never assigned to the “closest” family. Out-of-distribution atlas queries remain unresolved and route to the exact child solver.

**Pass/fail gate:** On a held-out 5R parent, atlas-backed child evaluation preserves an exact-child reconstruction that already agrees with decomposition-free \(S^2\) truth, or the failure is localized to the atlas while the exact-child decomposition remains valid.

**Eject gate:** If exact child behavior is trustworthy but exact-child stitching fails to reconstruct held-out parent truth, the decomposition/stitching hypothesis is incomplete; do not blame or scale the atlas.

Detailed program: [methods/L5_BEHAVIOR_ATLAS_ROUND_TRIP.md](methods/L5_BEHAVIOR_ATLAS_ROUND_TRIP.md). A0 contract: [methods/R3C_A0_BEHAVIOR_ATLAS_CONTRACT.md](methods/R3C_A0_BEHAVIOR_ATLAS_CONTRACT.md). A1 exporter: [methods/R3C_A1_MANIPULATOR_TO_MECHANISM_EXPORTER.md](methods/R3C_A1_MANIPULATOR_TO_MECHANISM_EXPORTER.md).

**A1 authority:** Exporting the frozen H12 natural leaves proves mechanism-definition portability only. H12 source-parent component IDs remain unresolved, so current E0 specimens are not workspace evidence and the H12 `STITCHING_CONTROL_BLOCKED` closeout is unchanged.

**A2 diagnostic campaign:** [methods/R3C_A2_5R_PARENT_CAMPAIGN.md](methods/R3C_A2_5R_PARENT_CAMPAIGN.md) may inventory exact source structure and reconstructible child-family support without promoting R3A. Exact parent patterns are separated from actual E0 children; near/generic controls are never nearest-matched; S-physical candidate families remain outside the first detector scope.

**R3 completion gate:** R3A must pass, transfer evidence must exist, and R3C must reach a parent-level falsification result before the aligned-roll L6 program becomes the primary workstream. A0 infrastructure may land earlier because it makes no scientific promotion.

---

## R4 — L6 decomposition-free orientation reference

**Question:** Can we build an independent fixed-position \(SO(3)\) reference for a controlled 6R architecture?

**Required inputs:** L6 contracts; component-aware orientation truth machinery.

**Deliverable:** Reproducible decomposition-free orientation reference.

**Pass/fail gate:** Component-aware orientation truth for a controlled 6R architecture.

**Blockers:** R3C parent-level falsification gate; L6 remains `scaffold_only`. Thin L6 contract/scaffold maintenance may continue, but the aligned-roll numerical program stays downstream of the L5 round trip.

---

## R5 — L6 nested reconstruction

**Question:** Can child-family stitching reconstruct full \(SO(3)\) coverage, including roll handling and component correspondence?

**Required inputs:** R4 reference; nested child-family contract; roll quotient tests where claimed.

**Deliverable:** Reconstructed orientation image vs independent L6 reference.

**Pass/fail gate:** Agreement over a declared architecture domain.

**Blockers:** R3 transfer evidence and R4; roll factorization only after invariance tests.

---

## R6 — L7 redundancy and gauge

**Question:** Can orientation coverage be separated from self-motion/gauge freedom without conflating redundancy with dexterity?

**Required inputs:** Completed L6 reconstruction contract; gauge formulation.

**Deliverable:** Extended reconstruction contract with explicit redundancy handling.

**Pass/fail gate:** Orientation claims remain distinct from self-motion certificates.

**Blockers:** L6 completion.

---

## R7 — Broad rule discovery and atlas generalization

**Question:** After the L5 round-trip atlas and higher-rung reconstruction are demonstrated, which broader family atlases and Grashof-like rules are evidence-supported beyond the source-derived L5 support?

**Required inputs:** R3C family atlases and exact fallback policy; successful higher-rung reconstruction examples.

**Deliverable:** Expanded family domains, cross-architecture atlas support, compact rules where supported, and workspace certificates with uncertainty.

**Pass/fail gate:** No rule is promoted beyond the mechanism and architecture domain on which parent reconstruction has been validated.

**Blockers:** R3C round-trip evidence and subsequent reconstruction gates. Broad mathematical coverage of arbitrary spatial four-bars remains downstream of source-derived support.

---

## SF4 — Standalone spatial four-bar family solutions (parallel)

**Status:** IMPLEMENTED IN PART; scientific acceptance pending. Execution evidence
and blockers are recorded in the
[family status report](../results/spatial_fourbar/sf4/family_status.json) and
[SF4 run log](methods/SF4_RUN_LOG.md); the recorded program disposition is
`PARTIAL_WITH_BLOCKERS`.

**Question:** For explicit standalone geometry in `UUUR`, `UURU`, `URUU`, `USRR`,
`URSR`, and `URRS`, which assemblies and motion components exist, what are the
designated U-axis ranges/windings/driveability, and what scope can be independently
verified or certified?

**Authority and scope:** [ADR-064](reference/DECISIONS.md#adr-064--standalone-spatial-four-bar-family-solutions)
records the current user-requested parallel mechanism program. Standalone
geometry, descriptor and behavior-map investigation may proceed independently
of the blocked reconstruction program. The R7 and research-code descriptor
deferrals continue to govern workspace use and promotion; SF4 does not satisfy
those prerequisites.

**Required inputs:** Existing all-six geometry/closure kernel, adaptive branch
engine, family/role registry, explicit geometry/domain contracts and an
independent constraint/global-search path. H13H completion is not a prerequisite.

**Deliverable:** Six runnable family paths, twelve designated-axis readouts,
frozen numerical benchmarks, globally checked specimen controls, conservative
mechanism behavior maps, and six equation/analytical-result notes with exact open
questions. Implement through the ordered
[SF4 execution plan](methods/SPATIAL_FOURBAR_FAMILY_SOLVER_EXECUTION.md),
[Codex runbook](methods/CODEX_SPATIAL_FOURBAR_FAMILY_SOLVERS.md), and
[machine-readable queue](methods/SF4_WORK_QUEUE.json).

**Pass/fail gate:** Every reported claim has independently inspectable evidence
and a stated geometry/joint domain. Numerical validation, specimen completeness,
parameter-region certification and analytical proof remain distinct. Missing
components, chart seams, unresolved regions and failed cases remain visible.
One blocked family does not prevent work on another; all-six acceptance requires
every corresponding family gate. Planning documents are not implementation or
scientific evidence.

**Workspace boundary:** Standalone records retain `mechanism_explorer_only` and
`accepted_for_reconstruction=false`. R3A/H13H, R3C, R7 and L6 scientific gates and
historical evidence remain as recorded above.

---

## PA — Parameter-space control, communication, and restricted spatial exploration

**Status:** AUTHORIZED STAGED WORK (2026-12-08); corrective patches and paper notes
provided. The planar atlas, static paper figures, and offline interactive
demonstration and animation are implemented. The spatial descriptor and eight-slot
development pilot are recorded in the [PA review and pilot receipt](methods/parameter_atlas/PA_REVIEW_AND_PILOT_RECEIPT.md).
The [fresh confirmations](methods/parameter_atlas/PA_03B_CONFIRMED_CONTROLS.md)
qualified signed winding on two nominated numerical UURU traces. Broader
corpus coverage and source completeness remain open. In the [PA-04 reciprocal
comparison](methods/parameter_atlas/PA_04_RECIPROCAL_RECEIPT.md), one candidate
encountered its target anchor and one required direct fallback. Neither
assisted job was faster. The [Pass 1 closeout](methods/parameter_atlas/PA_04_CLOSEOUT.md)
records the completed saved-path diagnostics and review repairs. The
[bounded direct transect](methods/parameter_atlas/PA_04_DIRECT_TRANSECT_PROPOSAL.md)
subsequently used its authorized 18 jobs. The current visualization
[receipt](paper/interactive/pointing_lab/MESH_ROBOT_RECEIPT.md) records the
ten-arm analytical mesh comparator and the five-revolute facsimile. The next
eligible scientific design remains the independent source-child map and
coverage union under the [pointing-slice contract](methods/SPATIAL_POINTING_SLICE_CONTRACT.md).

**Question:** Can exact planar behavior regions make the workspace construction
intelligible, and can geometry from the generated spatial subset support useful
reuse of mechanism solutions and qualified behavior prediction?

**Authority:** [ADR-065](reference/DECISIONS.md#adr-065--parameter-space-controls-and-source-generated-spatial-atlases)
records the user's requested repairs, paper updates and separately executable
Cursor/Codex tasks. This restricted experimental branch of the standalone
mechanism program may proceed while parent reconstruction remains incomplete.

| Step | Deliverable | Gate before advancing |
|---|---|---|
| PA-01A/B | Joint-domain admission and directed-loop validation repairs | Reproductions fail safely; valid unrestricted controls pass |
| PA-02A | Exact normalized planar parameter atlas | Independent planar oracle, role preservation, origin/equality cases |
| PA-02B | Coupled arm/workspace/atlas paper figures, [interactive view](methods/parameter_atlas/02B_STAGE2_RETAINED_VIEWS.md), and animation | Exact classification and solved poses; browser checks and visual inspection of exports |
| PA-03A | Restricted source-generated UURU descriptor/output contract | Geometry round trip, invariances, observable/component scope |
| PA-03B | Reproducible unrestricted UURU dataset and bounded pilot | Independent witness checks, grouped splits, honest unresolved records, resume |
| PA-04 | Neighbor-assisted continuation benchmark | Target correction and independent validation; fair direct-solve comparison |
| PA-05 | Empirical predictive evaluation | Frozen calibration, abstention, grouped holdout and evidence-qualified claims |

**Execution:** [Packet index](methods/parameter_atlas/README.md) and
[dependency queue](methods/parameter_atlas/PA_WORK_QUEUE.json). Ordinary coding
models handle explicit contracts and figures; stronger reasoning is reserved for
spatial equivalence, components, continuation failures and evaluation design.
Numerical campaigns are bounded, checkpointed and resumable in either tool.

**Research assumptions:** Unrestricted ideal joints; 5R pointing first. The joint
limit repair protects supplied inputs without adding constrained-workspace
research. Keep physical link numbers and separate dimensional scale from angular
geometry. Start from mechanisms generated by the manipulator, then expand their
supported parameter region.

**Paper framing:** Preserve the fixed-arm line through normalized four-bar space
and the inverse-image formulation. Barker's parameter-space classification is
prior art. The spatial research goal is a sufficient descriptor and a validated
connection from behavior regions to parent task coverage, not the set-theoretic
identity alone. References and figure plans are in the
[paper outline](paper/PARAMETER_SPACE_PAPER_OUTLINE.md).

**Evidence boundary:** PA-03/04/05 are exploratory mechanism results. They neither
satisfy nor weaken SF4 family qualification or R3A/R3C workspace reconstruction
gates. Keep `mechanism_explorer_only`, `accepted_for_reconstruction=false`, and
unresolved source component IDs. H12/H13 evidence, H13H's stop, H13I's gate, L5
`parent_incomplete`, and L6 `scaffold_only` remain unchanged. A conditional
aligned-roll derivation may be documented now; activating the L6 numerical
program still requires the existing R3 completion gate.
