# SF4 — Spatial four-bar family solutions

**Status:** AUTHORIZED EXECUTION PLAN; implementation and scientific acceptance pending.
**Date:** 2026-12-08.
**Branch:** `research/spatial-fourbar-family-solvers`.
**Inspected base:** `b164dca9ab7687949eb4853943f681361a956f59` (`main`).
**Authority:** User-requested independent six-family program; [ADR-064](../reference/DECISIONS.md#adr-064--standalone-spatial-four-bar-family-solutions).
**Start/resume:** [Codex runbook](CODEX_SPATIAL_FOURBAR_FAMILY_SOLVERS.md).
**Machine-readable order:** [SF4_WORK_QUEUE.json](SF4_WORK_QUEUE.json).

## 1. Objective and finish lines

Build a reusable solver that accepts explicit geometry for `UUUR`, `UURU`, `URUU`,
`USRR`, `URSR`, and `URRS` and reports assembly, motion components, singularities,
angular ranges, winding, and designated-axis driveability. Then build conservative
family behavior maps and investigate compact analytical criteria.

The immediate scientific product is a mechanism solution for a stated geometry
and joint domain. A successful solution explains which motions exist, what they
do, and how completeness was established. The engineering product is one command
that produces that solution and an inspectable grounded animation for any
supported input, with an explicit unresolved result when the solver cannot finish.

Use these distinct maturity fields. They are **not** additions to
`DecompositionCertificate` and must not replace its existing vocabulary.

| Maturity | Required evidence | Permitted claim |
|---|---|---|
| `solver_ready` | Geometry import, assembly witnesses, continuation, behavior reports, and independent residual checks work for all six families | Working mechanism-analysis software |
| `benchmark_validated` | Frozen calibration and held-out numerical gates in Section 7 pass | Tested capability on the declared corpus and geometry distribution |
| `specimen_domain_certified` | Every configuration in one specimen's stated joint domain is excluded or covered with validated component/connectivity evidence | Global result for that specimen and domain |
| `parameter_region_certified` | A proof or validated interval argument covers every geometry and configuration in an explicitly bounded parameter region | A result for that parameter region |
| `analytical_rule_proved` | A stated criterion has a derivation/proof, hypotheses, and equality/singularity treatment | A theorem for its stated family or subfamily |

The primary implementation acceptance target is `benchmark_validated` for all six,
plus the prescribed globally checked specimen corpus and the remaining required
deliverables in Section 10. `COMPLETE_SCOPED` means this declared release scope
passes. Continue the analytical investigation package and report stronger
certificates and rules separately; an unresolved universal theorem does not erase
a completed numerical release. If a required release obligation remains unmet,
use `PARTIAL_WITH_BLOCKERS`. A finite sweep does not establish a universal family
theorem. Do not create a generic `family_solved=true`.

### Standalone research scope

This program is authorized to study mechanism geometry, descriptors, behavior
maps, and analytical relations independently of manipulator stitching. This is
the newly requested standalone scope recorded in ADR-064. Existing descriptor
deferrals in the reconstruction program continue to govern **workspace use**.
SF4 does not satisfy R3A, R3C, R7, H13I, or L6 promotion gates.

All standalone records retain `provenance=mechanism_explorer_only` and
`accepted_for_reconstruction=false`. A source-derived UURU specimen may be used
as a cross-formulation control, preserving its original provenance and unresolved
source-component status. That does not promote its workspace eligibility.

This work does not depend on repairing or rerunning H13H. Preserve historical
campaigns and acceptance thresholds. An H13 source `h=c` fiber and a natural
frozen-lambda UURU child are different objects.

## 2. Families, axes, and actual starting point

| Family | Role-aware registry sequence | Solver class | Priority |
|---|---|---|---|
| UURU | `U_v, U_phys, R_phys, U_phys` | Three U joints and one R | First complete path; existing source-derived independent specimen |
| UUUR | `U_v, U_phys, U_phys, R_phys` | Three U joints and one R | Extend and verify order/ground maps |
| URUU | `U_v, R_phys, U_phys, U_phys` | Three U joints and one R | Extend and verify order/ground maps |
| USRR | `U_v, S_phys, R_phys, R_phys` | One U, one S, two R | First spherical-joint reduced formulation |
| URSR | `U_v, R_phys, S_phys, R_phys` | One U, one S, two R | Verify distinct role/order case |
| URRS | `U_v, R_phys, R_phys, S_phys` | One U, one S, two R | Verify distinct role/order case |

For standalone input, the first U is the designated observation joint; do not
invent virtual/source provenance for it. Store an explicit standalone role and
an optional registry correspondence. Each U has A/B angular readouts of the same
motion, yielding twelve report panels from six family programs.

Joint multisets can share algorithms. Root, ground, link identity, U-axis order
and sign, handedness, limits, and source roles must survive every cyclic or
reversal map. Prove and test a map before sharing labels across ordered families.
The generic mobility count is a dimensional expectation; assembly, constraint
rank, and actual dimension must be checked at the geometry under study.

### Verified existing implementation

All six already have reference geometry, seven-coordinate closure, and short
local continuation. Four selected existing tests passed on the inspected base.
The source-derived L5 exporter is specifically UURU. These scopes are different.

| Reuse | Existing path, relative to repository root | Limitation to resolve |
|---|---|---|
| Family/axis registry | `src/grashof_workspace/spatial4bar_explorer/families.py`, `models.py`; `decomposition_ladder/registry.py` | Retain role maps; registry presence is not a source-equivalence certificate |
| Reference geometry | `spatial4bar_explorer/geometry.py` | Describes a known assembly; q=0 closes by construction |
| Closure/poses | `spatial4bar_explorer/closure.py` | Finite-difference Jacobian; local S chart; ground is hard-coded in `mechanism_state` |
| Local/cycle traces | `spatial4bar_explorer/continuation.py`, `cycle_continuation.py` | Reference seed only; incomplete component discovery and return checks |
| Adaptive branch engine | `spatial_experiments/branch_continuation.py` | Reuse `ImplicitBranchProblem` and adaptive stepping with SF4-owned settings |
| Winding/axis drive | `spatial4bar_explorer/winding.py`, `axis_drive.py` | Current crank/rocker labels conflate different behavior questions |
| Finite canonical hashing | `spatial_experiments/l5_behavior_atlas/models.py` | Reuse strict JSON/geometry identity, preserve provenance boundaries |
| Independent UURU formulation | `l5_reconstruction/uuru_leaf.py`, `l5_behavior_atlas/uuru_geometry.py` | Narrow frozen-lambda positive-control construction |
| Visualization | `spatial4bar_explorer/*plots.py` | Drive from validated body poses and honor the actual ground link |

Never feed new evidence through `analysis.py::classify_mock_branch` or the old
mock-inclusive all-sprint readout generator. Keep archival behavior compatible.

## 3. Architecture and equations

Create `src/grashof_workspace/spatial_fourbar_solver/`. Extend through adapters
instead of copying a solver once per family. Proposed module boundaries:

| Module | Responsibility |
|---|---|
| `models.py`, `registry.py` | Immutable geometry, roles, domains, results, family adapters |
| `geometry.py`, `charts.py` | Body-local attachments, grounding, reference adapters, S charts and physical state identity |
| `constraints.py`, `derivatives.py` | Loop equations, independent body/joint checks, scaled derivatives |
| `assembly.py`, `backends/` | Witness discovery and global search/export backends |
| `continuation.py`, `components.py` | Adaptive motion, events, graph, return and connectivity evidence |
| `behavior.py`, `certification.py` | A/B range, winding, driveability, validated coverage and independent verification |
| `corpus.py`, `atlas.py` | Frozen geometry splits, transition search, conservative lookup |
| `provenance.py`, `readout.py`, `cli.py` | Reproducible artifacts, checkpoint/resume, reports and commands |

These are proposed interfaces, not files that already exist. Combine small
modules when it improves clarity; do not build an unused abstraction framework.

### 3.1 Input geometry must represent an unassembled mechanism

Use four rigid bodies with body-local attachment frames, R/U/S joint constraints,
explicit ground body, designated U axes, units, periodic coordinates and joint
limits. Validate finite data, proper right-handed rotations, topology, reference
length, and index/role consistency. Keep joint limits distinct from a numerical
search box. Initial ideal-joint analysis excludes self-collision and compliance;
state that physical scope in every report.

Add an adapter from `SpatialFourBarGeometry`, which is assembled by construction.
Provide both planted-assembly generators and independent link-parameter inputs.
The latter are required to test genuine no-assembly decisions. A rigid spatial
link is specified by attachment geometry and axis relations, not just a scalar
length. Preserve zero-length/coincident-axis cases as separately declared
degenerate inputs; do not quietly perturb them into regular cases.

Normalize solve residuals using a positive characteristic length L; retain raw
translation error and rotation error as separate reported quantities. Verify
rigid-frame and scale invariance. Establish an explicit physical-state equality
map; identical Euler coordinates are not required for identical S orientations.

### 3.2 Fast formulation and independent formulation

For the three-U/one-R class, the local joint chart has seven coordinates q and a
six-dimensional loop closure residual:

\[
F(q;g)=0,\qquad J_F\in\mathbb R^{6\times7}.
\]

At a regular rank-six point, trace the one-dimensional null direction. The fast
solver may use product-of-exponentials/SE(3) closure. The independent verifier
must evaluate body poses and joint coincidence/axis constraints through a
separate implementation. It must not call the solver residual and rename it a
reference. Independently finite-difference each formulation's own Jacobian at
several step scales. At regular solutions, compare reconstructed physical poses,
feasibility, and tangent nullspaces/physical rank through explicit coordinate
maps. Where parameterizations are directly related, verify the mapped chain
rule. Residual vectors and raw Jacobians of different dimensions or scalings need
not be equal. Off-manifold perturbations must expose the same violated physical
constraints without requiring identical residual entries.

For the U/S/two-R class, implement an additional reduced formulation: cut at the
spherical joint, retain the four U/R angles, and equate the two spherical-center
positions (three equations). Reconstruct relative S orientation from neighboring
body frames and check the original full joint/loop equations. Derive and verify
the coordinate map for each ordering. This is a planned formulation to validate,
not an assumed global theorem or an instruction to replace S with a fixed axis.

Use physical rotation matrices or normalized quaternions in the independent
global model. Handle quaternion sign and chart overlaps explicitly. Do not treat
the S XYZ expansion as a globally one-to-one torus. Distinguish chart singularity,
physical constraint rank loss, and a higher-dimensional mechanism.

### 3.3 Local continuation

Wrap the shared adaptive branch engine using SF4-specific tolerances and budgets.
Accept arbitrary validated seeds. Continue positive and negative directions with
explicit terminal reasons. Preserve both rays and their failure evidence.

Pseudo-arclength is canonical. Read A and B from the same branch; use prescribed
A/B only as local diagnostic charts where the relevant derivative is nonzero.
Require correction/residual control, adaptive steps, tangent continuity, branch
identity, and event localization. A Newton failure is not a physical endpoint.

A returned cycle requires physical state agreement, compatible tangent/section
crossing, sufficient travel, and verified final closure. Avoid jumping between
nearby branches. Deduplicate cycles using verified overlap and coordinate maps.
Check winding against step refinement so an unobserved angle jump cannot create
or erase a revolution. Joint-limit endpoints and unresolved singular neighborhoods
remain explicit in the component graph.

### 3.4 Global assembly and component completeness

Implement two tiers, with evidence types that cannot be confused:

1. **Fast discovery:** deterministic seeds, low-discrepancy search and local
   continuation. Produces witnesses and candidate component graphs.
2. **Global accounting:** a real algebraic/interval method that covers the full
   declared joint domain, including chart seams, singular sets and boundaries.

Prefer a pinned, independently exercised backend over inventing a large global
solver. SF4-04 must make an explicit choice between a CUIK-style branch-and-prune
adapter and a polynomial/critical-point backend, using the twelve-case pilot.
Add the other method as a fallback where available. Free local dependencies and
isolated environments are authorized; record versions, licenses and commands.

Polynomial formulations can use sin/cos pairs with unit-circle constraints,
body coordinates, or projective half-angle charts. Verify them against the
original geometry. Preserve denominator-zero branches and all projective charts;
do not silently lose q=pi solutions during elimination.

A few fixed-angle slices are insufficient to find every real component. Complex
witness sets also do not count real connected components. A global seeding route
must include its critical-point/real-component hypotheses and singular/boundary
handling. Homotopy candidate roots may be independently certified with interval
methods, but certifying each supplied root does not prove no roots were missed.

Global status requires an inspectable ledger that accounts for every region as
excluded, covered by a validated solution chart/tube, or unresolved. Box adjacency
alone does not prove solution connectivity. A component count requires validated
connections/separations. A nonempty unresolved set prevents a global certificate.
Certified empty coverage permits `NO_ASSEMBLY`; failed seed search does not.

No mandatory claim that every singular algebraic case will terminate. If it does
not, preserve its unresolved boxes, local branches and dimension evidence while
continuing work elsewhere. Full parameter-region certification additionally
quantifies over geometry parameters; per-specimen completeness cannot imply it.

## 4. Behavior contract

Each specimen result contains: geometry/config/code identity; physical/joint
domain; assembly evidence; actual dimension/rank scope; component graph; singular
and boundary events; per-component A/B records; completeness kind and supporting
artifacts; uncertainty; independent verification; and remaining unresolved work.

Each designated coordinate must expose these separate questions:

| Field | Meaning |
|---|---|
| `angle_image` | Which intervals on S1 are reachable on this component, including certified gaps or enclosure uncertainty |
| `covers_full_circle` | Whether the coordinate image covers S1 on the stated component/domain |
| `winding` | Integer net turns over a verified closed oriented regular cycle, or unresolved/not applicable |
| `local_driveable` | Whether the designated coordinate is a valid input chart at the stated regular point or arc |
| `monotone_driveable` | Whether a verified regular closed cycle has nonzero winding and a consistently nonzero signed input derivative throughout, respecting physical limits |
| `input_covering_degree` | Absolute input winding on that cycle; records how many input revolutions return the full assembly state |
| `turning_events` | Where the chosen angle ceases to be a regular local coordinate |
| `joint_limit_admissible` | Whether the claimed motion respects the supplied physical limits |
| `evidence_scope` | Local trace, returned cycle, validated component, or globally accounted specimen |

Nonzero winding, full angular image, and monotone nonsingular driving are
different claims. A zero-winding trajectory may traverse an angle interval
forward and backward; do not label it a rocker merely from zero net winding.
Component aggregation must preserve which modes support each claim. The union of
two incomplete component ranges does not establish a continuous full rotation
within one assembly mode.

For `monotone_driveable=true`, verify the complete cycle and the sign of
d(theta)/ds throughout it; a short drive test or a sampled nonzero derivative is
insufficient for certification. Certified mode requires a validated derivative
bound excluding zero. Numerical mode reports refinement evidence and its limits.
If one input revolution changes assembly state, retain the covering degree
instead of claiming that one revolution returns the mechanism.

Physical singularities may connect regular arcs into a graph with several cycles.
Report cycle-specific winding and permitted continuation choices rather than one
integer for the entire singular graph. Full rotation is a kinematic capability;
torque, collision and control feasibility need additional models.

Represent unknown booleans with explicit status/reason fields. Reject nonfinite
metrics. A missing count is not zero and a missing failure list is not evidence
of success. Keep process states separate from scientific evidence states.

## 5. Ordered execution packages

Complete the next ready package automatically. A family-specific obstruction
must not stop independent packages. The first six-mechanism demonstrator should
appear before a broad atlas campaign. Initial solver views may be local, provided
their evidence labels say so.

After the shared baseline, geometry and local-motion contracts, maintain
per-family subrecords for SF4-04 through SF4-11. A qualified family may proceed to
its own benchmark and behavior map while another remains blocked. Analytical
equation/criterion work may start after SF4-02; final evidence acceptance waits
for the relevant family's behavior/reference gates. Aggregate package acceptance
requires every family assigned to that package, and the final release reports
all six. A partial report can always be generated without granting acceptance.

### SF4-00 — Baseline and reproducible execution

Record the exact branch/base, environment, all-six test results and protected
artifact hashes. Inventory inherited Ruff/Mypy/test failures independently from
SF4 failures. Establish the new test directory and a fast verification command.
Create `outputs/sf4/state/program_state.json` and checkpoint plumbing.

**Pass:** clean attributable code baseline, reproducible local all-six controls,
protected manifest and resumable state. Repair narrow dependency/type issues
needed to execute SF4. Do not turn this into an H13H reimplementation or general
repository cleanup. Report inherited failures honestly; new failures must pass
before the associated package is accepted.

### SF4-01 — General geometry, grounding and roles

Implement body-local geometry, domains, role maps, serialization and old-format
adapters. Add all six family definitions through the existing registry. Support
the declared ground link in the solver and renderer. Prepare genuinely
unassembled inputs and constructed assembly witnesses.

Define the bounded campaign geometry distribution and split policy now. Serialize
and hash all final held-out geometries before solver tuning begins in SF4-02.
Keep calibration/development and symmetry-related cases in their declared splits.

**Pass:** deterministic geometry round trips, proper frame/scale invariance,
rejection of malformed inputs, preserved A/B transformations, and independent
no-assembly fixtures that are not generated from q=0 reference assemblies. The
held-out geometry/domain/split manifest is frozen and independently inspectable.

### SF4-02 — Two equation paths and numerical controls

Implement fast closure, independent body constraints, derivative checks and
the reduced S-center formulation. Use existing planar/spherical examples as
external controls where their assumptions apply. Add an adapter for at least one
frozen source-derived UURU geometry and compare both equation systems.

**Pass:** the formulations reconstruct the same physical poses and feasibility;
their own Jacobians pass independent finite-difference checks; mapped tangent
spaces/rank and applicable chain rules agree at regular solutions. Off-manifold
checks identify violated physical constraints without requiring unequal-size
residual/Jacobian arrays to match. Chart artifacts are detected; position and
rotation errors are separately controlled. Never coerce a non-equivalent source
fiber into UURU to obtain a passing cross-check.

### SF4-03 — Robust arbitrary-seed continuation

Add adaptive pseudo-arclength, precise return tests, bounded corrections, ray
termination, singular-event localization and limit handling. Preserve historical
solver settings by passing new settings through SF4-owned objects.

**Pass:** all six produce nontrivial verified motion; reversing/reseeding traces
recovers the same physical regular arc; tighter steps preserve labels; chart
seams and turning points do not create fake endpoints. Generate the first six
ground-fixed animations now.

### SF4-04 — Global assembly/component backend

Choose and integrate the independent backend using the twelve-case pilot.
Implement whole-domain accounting, root/branch candidate import, physical-state
deduplication, singular/boundary audit and a strict completeness verifier. Record
backend failures without substituting mock success.

**Pass:** at least one nontrivial regular specimen and one rigorously empty or
joint-limit-excluded domain per family have independently checkable global
accounting. Add independently established multi-component controls. If such a
control is unavailable for a family, keep that test obligation open and continue
constructive/global search; do not invent its component count. A missing backend
leaves global certification blocked but does not prevent local solver work.

### SF4-05 — Behavior certificates

Implement the fields in Section 4, extrema/turning detection, cycle winding,
angle-image enclosures, independently checked local driving, and full-cycle
monotone-driveability checks with covering degree. Add false-return,
missing-component, empty-evidence, invalid-number and stale-result regressions.

**Pass:** every positive claim names its evidence; numerical and certified modes
remain separate; zero winding does not force rocker; no-assembly needs exclusion;
all denominator and unknown-state tests pass. Local behaviors can be developed
while SF4-04 certification remains pending, without promoting completeness.

### SF4-06 — UURU complete specimen qualification

Solve UURU through the whole pipeline, including independent source-payload
round trip where available. Produce regular, distinct-component/behavior, and
singular-or-boundary examples when those examples are established.

**Pass:** UURU calibration agreement and the required independent global controls
pass; one command recreates equations, geometry, component report and visuals.
Remaining unsupported geometries are explicitly queued. A single returned
positive-control branch is insufficient to accept this package.

### SF4-07 — UUUR and URUU qualification

Use shared three-U/one-R infrastructure and verified role/order maps. Add
family-specific elimination or charts only for a reproduced need.

**Pass:** both families meet the same qualification as UURU. The old rejected
fixed-axis UUUR source reduction remains rejected in that source-equivalence
scope; it does not prohibit studying standalone UUUR mechanisms.

### SF4-08 — USRR, URSR and URRS qualification

Use full-body and reduced S-center formulations together. Check that changes in
S chart, quaternion sign and loop reading preserve physical motions and A/B
behavior. Implement any valid elimination advantage shared across these orders.

**Pass:** all three meet the same per-family qualification, with explicit tests
separating Euler-coordinate artifacts from physical singularities. This package
may proceed in parallel with SF4-06/07 after common contracts stabilize.

### SF4-09 — Frozen benchmark campaign

Execute Section 7 against the held-out geometries, splits and domain manifest
frozen in SF4-01. Freeze final implementation/configuration before inspecting
held-out outcomes. Retain every attempted geometry and denominator. Use independent methods to label
calibration and certification subsets. Minimize discrepancies into regressions.

**Pass:** all-six numerical qualification gates pass and global control
obligations have evidence. A partial campaign must say which family/domain and
acceptance condition remain open. Never discard difficult cases to improve a
reported resolution rate.

### SF4-10 — Conservative behavior maps

Build a nearest-validated-case or adaptive-cell baseline before a learned model.
Use reconstructible normalized geometry descriptors with proven symmetry maps.
Map component count, angle coverage, winding, singularity margin and unresolved
density over justified low-dimensional sections of the declared parameter space.
Do not draw a two-dimensional plot and call it the full family parameter space.

Refine transition regions and support gaps. Abstain outside support and invoke
the direct solver. Report prediction coverage, errors conditional on prediction,
fallback rate, time and global proof scope separately. A query-level certificate
cannot be inherited from a nearby sample.

**Pass:** mechanism-only lookup has frozen held-out evidence, no confident false
claim on the release corpus, explicit OOD routing, and a reproducible comparison
with direct solving. If the surrogate is inaccurate or offers no useful speedup,
retain the direct solver and publish the empirical map with `surrogate_rejected`.
Do not let an optional surrogate block usable exact/numerical mechanism results.

### SF4-11 — Analytical relations and counterexample search

For each solver class derive the exact defining equations, eliminate variables
where tractable, and locate candidate assembly/range/singularity transition sets.
Check every elimination result in the original constraints; retain excluded
denominator cases. Work first on restricted subfamilies with stated geometric
assumptions, then test transfer to broader geometry.

A fitted inequality is a conjecture. Search its failure regions using adversarial
geometries, interval tests and independent solving. Record necessary versus
sufficient conditions separately, including equality and degenerate cases.
Derive a coordinate/role transformation before transferring a result to another
family order.

**Pass for this work package:** six family notes containing verified defining
equations and a reproducible disposition for each attempted criterion: proved
within scope, disproved with a minimal counterexample, or unresolved with the
remaining mathematical obligation. New universal Grashof inequalities are an
aspiration, not a promised consequence of an autonomous coding run.

### SF4-12 — Reproduction, gallery and release

Reproduce accepted artifacts from committed code in an empty SF4 output root.
Run the independent verifier as a separate command; confirm identity, missing
evidence rejection and all acceptance aggregations. Review all six status cards
and twelve designated-axis panels. Check source adapters without invoking any
workspace promotion.

**Pass:** accepted scoped deliverables satisfy Section 10; the evidence matrix,
hard-case queue and next executable work are complete. A reviewer can reproduce
each reported result from the package. Mark `COMPLETE_SCOPED` only for the exact
scope whose gates pass; otherwise use `PARTIAL_WITH_BLOCKERS`.

## 6. Initial numerical policy

Implement and freeze `configs/sf4/solver_v1.json` in SF4-00/02. These are new
standalone defaults, not changes to historical experiment thresholds.

| Setting | Initial target |
|---|---|
| Independent translation residual | <= 1e-8 L on accepted numerical samples |
| Independent rotation/joint-axis angular residual | <= 1e-8 rad |
| Derivative comparison on regular normalized fixtures | relative error <= 1e-5, with an absolute floor and multiple FD steps recorded |
| Range endpoint agreement under refinement | <= 1e-4 rad on the regular numerical benchmark |
| Physical cycle return | <= 1e-6 in separately normalized pose/U-phase distances, plus tangent/section agreement and sufficient travel |
| Winding acceptance | integer stable across step refinement; unwrapping ambiguity absent; interval enclosure required for certified claim |
| Refinement schedule | step caps h, h/2, h/4 with geometry/limits unchanged; precision escalation where conditioning requires it |
| Numerical rank | scaled Jacobian with recorded absolute and relative thresholds; threshold decisions alone do not certify singularity |

During calibration, revise a proposed default only with a written accuracy and
conditioning justification and a new config version. Do not loosen a threshold
to turn a failing result green. All certificates use validated interval bounds
or explicit proofs, not these floating-point targets alone.

## 7. Corpus and release acceptance

Initial counts are engineering allocations, not statistical confidence claims.
Calibrate resource usage on two specimens per family before expanding.

| Split | Per family | Total | Use |
|---|---:|---:|---|
| Pilot | 2 | 12 | Backend feasibility and timing; may be calibration members |
| Calibration | 24 | 144 | Known/independently established regular, negative, component, seam and singular controls |
| Development | 128 | 768 | Debugging and transition discovery |
| Final held-out | 64 | 384 | Frozen numerical qualification, never used for fitting or selection |
| Stress | 32 | 192 | Near singularities, scale, limits, chart seams, degenerate geometry and adversarial cases |

Use program seed `20261208` and a stable SHA-256-derived family/split/case seed
scheme. Serialize the actual geometries and hash them. Do not use Python's
process-randomized `hash()` or rely on a PRNG version as the only specimen record.
All rigidly transformed, uniformly scaled and role-permuted copies of one
specimen remain in the same split. Freeze held-out hashes before solver tuning.
If held-out failures inform a fix, disclose the consultation and freeze a new
untouched version for the next held-out claim.

Define a named bounded geometry distribution before running the campaign. Begin
with normalized regular link/attachment geometries, length ratios in [0.25, 4],
finite body-local attachment data, ideal orthogonal U axes and periodic ideal
joints. The independent constraint representation specifies the exact domain;
length ratios alone do not. Separate deliberately ill-conditioned/degenerate
geometry and joint-limited variants from the regular denominator. Record
oversampling/rejection rates and parameter coverage. Do not characterize this
distribution as all mathematical spatial four-bars.

The calibration set must contain both constructed feasible and independently
specified infeasible cases, physical and chart singularities, periodic seams,
turning points, verified return and false-return cases, and independently
established multi-component examples. Do not assign desired labels to fill a
quota. A missing required control remains an open release obligation.

### Numerical solver release gate, per family

1. Every known calibration result agrees with the independent reference.
2. All reported samples satisfy independent joint/closure checks.
3. At least 12 frozen, intrinsically distinct geometries have independently
   checkable **global** configuration-domain accounting. At least eight must be
   feasible, nontrivial mechanisms over their full unrestricted periodic joint
   domains; at least two must supply independently established empty or
   joint-limit-excluded domains. At most four empty-domain controls count toward
   the quota. Frame/scale/role copies and multiple restricted subdomains of one
   geometry do not increase the distinct-geometry count. Include every
   independently established multi-component release control. Calibration/stress
   members may count here; identify them explicitly.
4. Attempt all 64 predeclared held-out geometries per family, drawn from the
   frozen regular-interior geometry distribution. At least 52 of 64 must receive
   independently corroborated numerical behavior results at the declared
   evidence scope (the integer implementation of the 80% usability floor).
   A short local arc does not count as a resolved behavior result. Unresolved
   independent reference outcomes count as unresolved, not agreements.
   A later singularity, difficult assembly, timeout or inconvenient result cannot
   remove a case from this denominator or move it to the stress split.
5. Every definitive label checked by an independent reference agrees. No known
   false `NO_ASSEMBLY`, false completeness, false full-circle or false monotone
   driveability claim is permitted on the release corpus. Report the sample
   count and uncertainty; zero observed errors is not a universal guarantee.
6. Global claims exist only for individually certified domains. Uncertified
   held-out cases retain numerical status even when two solvers agree.
7. Regular numerical ranges/windings survive the frozen refinement schedule.
8. All attempted cases, failures, timeouts, unresolved regions and timings are
   included in the report. Stress cases may remain unresolved, with reasons.

The 80% usability floor prevents a solver that always abstains from passing. It
is not a mathematical completeness threshold. If a family cannot meet it, keep
that family pending while improving its methods; preserve the successful ones.

## 8. Autonomous execution and recovery

Codex may implement, refactor within scope, add tests and local dependencies,
launch bounded local numerical jobs, create commits, and proceed to ready
packages without asking after each milestone. Work on this branch in an isolated
worktree. Keep existing user work intact. One integrator owns common contracts;
parallel workers own family adapters, independent verification or readouts.

In the work queue, `depends_on` controls when implementation may begin.
`qualification_requires` and `certified_mode_requires` are additional acceptance
dependencies: a task cannot become `ACCEPTED` while any applicable required gate
remains unmet. Local development may continue with an explicit pending status.
`preferred_after` is scheduling advice, not an acceptance dependency.
For family-scoped tasks, resolve dependencies against the corresponding family
subrecord; dependencies assigned exclusively to other families do not block it.
Shared prerequisites remain shared. Verify acceptance dependencies transitively.
Aggregate tasks become accepted only when all their assigned family subrecords
pass; never infer all-six completion from one accepted subrecord.

Use up to four workers, reduced to fit available CPU/memory. Default total solver
memory is min(8 GiB, 60% of available memory), with at most one expensive global
job per worker. Set per-case wall limits of 120 seconds (normal), 1,800 seconds
(extended), and 7,200 seconds (explicit hard case). Recalibrate on the twelve-case
pilot and record a versioned resource policy before a broad run. These bounds
prevent one geometry from monopolizing the campaign; they do not prove failure.

Dispatch resumable batches of at most 32 cases. Checkpoint each completed case,
and long-running backend state at most every five minutes when supported. A
12-hour batch-session cap triggers a durable checkpoint and normal resumption,
not scientific acceptance. Do not assume a job survives termination of the agent
environment; record the exact resume command.

For an unresolved case, execute this ladder:

1. Reproduce frozen geometry/config/code and classify the failure.
2. Reduce step size, improve scaling, or switch a coordinate chart for the
   demonstrated failure; rerun the corresponding regression.
3. Escalate precision and local correction if conditioning supports that remedy.
4. Invoke the independent global formulation/backend; account for singular or
   uncovered regions rather than repeatedly increasing the same trace budget.
5. Minimize a persistent discrepancy, add it to the regression/hard-case corpus,
   and continue other families. Revisit after relevant shared improvements.

Use at most three materially different recovery attempts per campaign version
before queuing the case. Renewed attempts require a changed method, chart,
precision justification or implementation fix. Preserve earlier outcomes.

Research-only tasks also have bounds: use one work session of up to four hours
per family/criterion to reproduce an existing result or attempt a derivation,
then record progress and the next mathematical step. Continue other tasks.
This is not permission to label an unproved claim true.

Stop the overall invocation only when the scoped acceptance target is complete,
no ready work remains after the fallback ladder, an actual external capability
or resource constraint prevents execution, or the user redirects it. Explain
the precise remaining obstacle and leave a runnable checkpoint. Do not stop
after scaffolding, one family demo, an ordinary test failure or a progress report.
Do not turn a stalled theorem into an endless computation.

### Artifact identity and restart

Each result binds schema, exact geometry, limits/domain, solver config, backend
versions, source/evaluator code commit, clean/dirty status, random seed and input
artifact hashes. Commit numerical implementation before a scientific production
batch. Dirty exploratory results remain diagnostic. Validate cached stage
dependencies and outputs before resume; a matching filename is insufficient.

Create these during execution, not as fictitious completed evidence in the plan:

- `outputs/sf4/state/program_state.json`: active task, accepted gates, actual
  commits, running jobs, next action and hard-case queue.
- `outputs/sf4/<campaign_id>/manifest.json`: exact inputs, code/config identity,
  backend and artifact hashes, resource accounting and result locations.
- `results/spatial_fourbar/sf4/family_status.json`: compact six-family/twelve-axis
  matrix with observed denominators and evidence maturity.
- `docs/methods/SF4_RUN_LOG.md`: concise decisions, acceptance commands and
  resumable next steps, updated at meaningful checkpoints.

Compact verified results and decision logs belong in version control. Keep raw
large campaigns under ignored `outputs/`, with an explicitly retained bundle or
artifact destination when needed. A checksum alone cannot recover deleted raw
data. Record both retention location and reproducible generation commands.

## 9. Planned command interface and presentation

Implement the following interface; **these commands are targets and are not
available at the planning commit**:

```bash
python -m grashof_workspace.spatial_fourbar_solver.cli solve \
  --geometry <geometry.json> --config <solver.json> --outdir <new-output>

python -m grashof_workspace.spatial_fourbar_solver.cli verify \
  --result <result.json> --independent --outdir <verification-output>

python -m grashof_workspace.spatial_fourbar_solver.cli campaign \
  --manifest <frozen-corpus.json> --config <solver.json> --outdir <campaign-output>

python -m grashof_workspace.spatial_fourbar_solver.cli resume \
  --state <program_state.json>

python -m grashof_workspace.spatial_fourbar_solver.cli report \
  --campaign <campaign-output> --outdir <readout-output>
```

Each family page must show the fixed ground link, joint types/frames, actual
component IDs, A/B coordinates from the same motion, angular ranges, singular
events, evidence level, unresolved work and independent verification. Add
representative regular, contrasting behavior/component, and boundary examples
when established. Do not manufacture an example class merely to fill the page.

Animations must use solved poses, equal spatial scales and fixed ground. Show
closure errors instead of overwriting an endpoint to conceal them. For a
source-derived example, optionally show its source manipulator transparently with
the verified map. Standalone examples need no invented parent manipulator.

The technical package for each family includes its geometry schema, defining
equations, numerical method, component/behavior results, validation corpus,
certificates, counterexamples, timing and exact open questions.

## 10. Final acceptance and handoff

Deliver all six runnable family paths, twelve designated-axis result panels,
frozen reproducible benchmark reports, independently verified global specimen
controls, a conservative empirical map/direct-solver fallback, and six technical
notes. Re-run from a clean commit into an empty isolated output root.

Final matrix columns must include:

`family`, `geometry_domain`, `numerical_maturity`, `calibration_passed`,
`heldout_resolved/attempted`, `independently_verified/attempted`,
`globally_certified_specimens`, `global_unresolved_specimens`,
`atlas_disposition`, `proved_rules`, `counterexamples`, and `next_open_problem`.

Review correctness independently of the implementation author. Give priority to
missing components, false closure, coordinate seams, ground-role mistakes,
unsupported labels, stale inputs, and aggregation of incomplete evidence. New
solver tests and required release checks must pass. Record baseline repository
failures separately; never present a failing whole-repository CI run as green.
Minimal shared-code fixes require regression evidence that protected behavior is
preserved. Do not merge this branch to main or trigger a workspace campaign as a
side effect of preparing the solver deliverable.

`COMPLETE_SCOPED` means the stated numerical/scoped certification contract was
met. `PARTIAL_WITH_BLOCKERS` means useful work exists and a specified acceptance
obligation remains. Universal analytical classification remains a separate
claim requiring proof. The final answer should say exactly what each family can
now answer, what remains unknown, and which command reproduces it.

## 11. Primary sources and project references

The following guide algorithm selection; their applicability to the implemented
geometry and proof scope must be established in the relevant work package.

- [CUIK Suite paper record, IRI](https://www.iri.upc.edu/publications/show/1549):
  closed-chain motion analysis, including global search and continuation.
- [CUIK Suite joint documentation](https://www.iri.upc.edu/research/webprojects/cuikweb/CuikSuite3-Doc/html/joint_8h.html):
  explicit universal and spherical joint support to investigate for an adapter.
- [Hauenstein, Numerically computing real points on algebraic sets](https://academicweb.nd.edu/~jhauenst/preprints/hRealPoints.pdf):
  critical-point/homotopy approach to points on real connected components;
  hypotheses and singular handling must accompany an implementation.
- [HomotopyContinuation.jl certification documentation](https://www.juliahomotopycontinuation.org/HomotopyContinuation.jl/v2.13/certification/):
  interval/Krawczyk certification of nonsingular roots of square polynomial
  systems; not a completeness certificate for a supplied list of candidates.
- [Mechanism behavior and stitching](../theory/MECHANISM_BEHAVIOR_AND_STITCHING.md).
- [Universal-joint drive contract](U_JOINT_DRIVE_CONTRACT.md).
- [L5 atlas round-trip program](L5_BEHAVIOR_ATLAS_ROUND_TRIP.md).
- [Current scientific status](../CURRENT_STATUS.md) and [roadmap](../ROADMAP.md).

Maintain a source/assumption table in each family note. The program does not claim
that the literature has never solved any special case of these mechanisms.
Reproduce applicable established results before proposing new ones.
