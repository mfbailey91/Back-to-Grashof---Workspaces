# How we arrived at the parameter-space checkpoint

**Project:** Characterization of Manipulator Workspaces
**Checkpoint:** 2026-12-11
**Purpose:** A research memory: the questions, unsuccessful constructions, mathematical corrections, software, and evidence that led here.

This note preserves the history of thought. It does not reorganize the package or
replace earlier records. Read it alongside the [project thesis](../PROJECT_THESIS.md)
and [scientific status ledger](../CURRENT_STATUS.md). The
[mathematical companion](../theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md) contains the
planar/spatial derivation and reproducible figures; the
[review and implementation plan](../methods/PARAMETER_SPACE_CHECKPOINT_REVIEW_AND_PLAN.md)
contains the next executable tasks.

For a quick return to the project, read the
[current context](#1-the-context-to-recover-first),
[analytical inflection](#10-why-the-new-clean-region-is-believable-and-why-it-has-a-narrow-scope),
and [next direction](#14-what-changes-next-and-what-this-inflection-preserves).
Sections 2–9 preserve the path between them.

## 1. The context to recover first

The question has remained recognizable throughout: **can we understand a
manipulator's workspace by understanding the mechanisms that remain when its
tool position is fixed?** In the planar 3R case, the answer is exact and compact.
In the spatial case, constructing a useful child mechanism and recovering the
whole parent's behavior have proved to be different problems.

The current parameter-space picture brings the original intuition back into
focus. A query generates a mechanism; a mechanism occupies a point in a parameter
space; its behavior places that point in a region; the preimage of that region
classifies the original query. This is a useful organizing principle. Making it
computationally useful requires a sufficient descriptor, trustworthy behavior
labels, and an exact or explicitly qualified link back to the source task.

### What we have, and what each part establishes

| Part | Evidence at this checkpoint | Interpretation |
| --- | --- | --- |
| Planar 3R and its virtual four-bar | Exact wrist-annulus and designated-terminal tests | Trusted analytical reference |
| Normalized planar parameter atlas | Implemented in the reviewed PA branch/archive | A concrete representation of the original parameter-space idea |
| Structured U–R–U 5R positive control | Existing analytical wrist-shell oracle, now expressed in parameter space | Exact pointwise pointing reachability for this specified ideal architecture |
| Two nominated UURU traces | Fresh h, h/2, h/4 confirmations; numerical windings −1 and 0 | Qualified numerical behavior of the nominated returned traces |
| PA04 reciprocal transfer experiment | Four completed development jobs; one local anchor encounter and one fallback | State transfer can work locally; this policy demonstrated no acceleration |
| General source-to-child reconstruction | H12/H13H control remains blocked; source-component identity unresolved | The analytical picture does not close the numerical reconstruction program |
| Predictive atlas and broad spatial rules | Future work | No validated general classifier or universal spatial Grashof condition |

The PA research ledger records **22 charged jobs** through PA04. This checkpoint
adds documentation, analytical evaluations, and read-only diagnostic
reproductions; it adds **zero research continuation jobs**.

### Which version this note describes

There are two evidence locations, and confusing them would manufacture history.

* The GitHub base is commit
  [b164dca9](https://github.com/mfbailey91/Back-to-Grashof---Workspaces/commit/b164dca9ab7687949eb4853943f681361a956f59),
  the December 8 merge of [PR 23](https://github.com/mfbailey91/Back-to-Grashof---Workspaces/pull/23).
  It contains the H13H stop and review-corrected study.
* The later PA experiment was inspected from the supplied
  **PA04_REVIEW_1a5a816_20261210.zip**, SHA-256
  `a7b071fae270b307179ac93d3d0d9a16be4e5b1c82e7c829fbcda387b27838b0`.
  Its executed producer is `1a5a81637db8a2cacc840f5524111052ab847280`.
  The export also records documentation follow-up
  `602aebf7d99a0ea38c1222adeb092df4a9f91799` and watchdog follow-up
  `550e3ae1ef5cd915819126cc32c3efe803689965`.
  The export is not a Git checkout, and the PA branches were not present in the
  remote branch listing at this review.

The [checkpoint evidence record](evidence/parameter_space_checkpoint/checkpoint.json)
preserves these identities, the observed outcomes, and the review scope. PA paths
mentioned below are archive paths when they are absent from the documentation
branch. This note does not imply that those implementations have merged into
main, or that an unseen newer local implementation has been reviewed.

## 2. The first successful idea: turn a workspace query into a four-bar

For the planar arm with physical link lengths \(a,b,c>0\), select a tool position
\(p\) and let \(g=\|p\|\). For terminal heading \(\phi\), the wrist is

\[
w(\phi)=p-c(\cos\phi,\sin\phi).
\]

The first two links reach precisely the annulus

\[
|a-b|\leq \|w\|\leq a+b.
\]

As heading goes around the circle, the wrist's distance from the base spans
\([|g-c|,g+c]\). Therefore every heading is reachable exactly when

\[
\boxed{|g-c|\geq |a-b|,\qquad g+c\leq a+b.}
\]

This is the first clean result: fixing position creates a virtual four-bar, and
full terminal-heading coverage becomes a designated-link rotation question.
The source is the planar construction in [Mathematical Notes](../theory/MATH_NOTES.md)
and the implementation in [planar3r.py](../../src/grashof_workspace/planar3r.py).
Equality is retained as boundary reachability; it can include singular
configurations. Strict inequalities give stronger clearance from the wrist
boundaries.

### The correction that mattered

The familiar Grashof comparison of sorted lengths,

\[
s+\ell \lessgtr p_m+q_m,
\]

does not by itself say that the particular terminal link relevant to the
manipulator can rotate through every heading relative to its chosen ground.
Sorting erases the roles. A Grashof mechanism with an unsuitable inversion can
fail the manipulator's terminal-heading requirement.

For example, ordered \((a,b,c,g)=(3,2,1,3)\) passes both heading inequalities,
whereas \((1,2,3,3)\) fails the outer inequality. Both have sorted lengths
\((1,2,3,3)\), with \(1+3<2+3\). The same classical sorted-length label supports
different answers to the task. The code therefore uses exact interval
containment for the designated terminal; a textual crank/rocker label is not
the acceptance test.

The corresponding dexterous radial set is

\[
[0,a+b-c]\cap
\left([0,c-|a-b|]\ \cup\ [c+|a-b|,\infty)\right),
\]

with empty intervals discarded. It can have a disk, an annulus, both, or only
degenerate boundary components. This is why the implementation preserves
multiple radial components rather than assuming one annulus.

## 3. The parameter-space idea, and the visual choices we kept

The early intuition treated four link lengths as a point in four dimensions and
Grashof mechanisms as a region. Uniform scaling removes one independent
dimension. For ordered lengths \((a,b,c,g)\), define

\[
x=\frac{(a,b,c,g)}{a+b+c+g},\qquad \sum_i x_i=1.
\]

The nonnegative normalized domain is a three-dimensional simplex. Its
assemblable closure satisfies \(\max_i x_i\leq 1/2\). The contrast coordinates

\[
u=x_1+x_2-x_3-x_4,\quad
v=x_1+x_3-x_2-x_4,\quad
w=x_1+x_4-x_2-x_3
\]

turn that closure into the square bipyramid

\[
|u|+|v|+|w|\leq1.
\]

Its ideal boundary contains zero-length and flattened limits; those are not all
ordinary physical four-bars. The chart is invertible and keeps the ordering.
In it, the designated-terminal full-coverage test is especially concise:
\(u\geq0\) and \(vw\leq0\), with the same boundary qualifications.

The visualization workshop considered placing four positive lengths on signed
coordinate rays and then using height, lofts, and additional shapes. Those
explorations did not clarify the mechanism-to-region relationship enough to
retain. The agreed representations were:

* **One mechanism: four normalized radii.** A readable ordered portrait with the
  virtual ground distinguished.
* **Assemblable ratios: a square bipyramid.** A three-dimensional parameter
  domain that can carry exact behavior regions and a moving arm's location.

The four-radii portrait is a mechanism glyph; its outline is not the physical
linkage configuration or a proof of rotatability. The bipyramid is the domain
representation. Coupling these views to the arm's actual motion is what makes
the mathematics intelligible. This checkpoint keeps both choices and adds an
analytical planar/spatial comparison rather than reopening the abandoned
representation search.

### A fixed arm really does trace a line

Keep \(a,b,c\) fixed, set \(A=a+b+c\), and use
\(\sigma=g/(A+g)\). Then

\[
x(g)=(1-\sigma)\frac{(a,b,c,0)}{A}
       +\sigma(0,0,0,1).
\]

Thus **a particular planar arm occupies a line through the general four-bar
atlas**. Distance \(g\) is a nonlinear parameter along this affine line.
Intersecting the line with the task-specific behavior region recovers the exact
radial workspace intervals. The zero-ground case is handled directly by the
wrist test; division by ground would lose it.

The virtual ground has a special meaning here: it is generated by the query.
It is not another independently adjustable physical link of the original arm.
This role becomes even more important spatially, where its attachment frames
and orientation data cannot be replaced by a single length.

## 4. The first spatial shortcut did not survive scrutiny

It was tempting to lift the successful planar construction directly: recognize
groups of spatial axes, obtain spherical four-bars, then look for spatial
analogues of the planar classification. The archived
[August 4 spherical-fiber workshop](../archive/workshops/WORKSHOP_2026-08-04_SPHERICAL_FIBER_HYPOTHESIS.md)
records this line of thought, including a finite collection of candidate fibers.

The correction was structural. A fixed tool position defines the source set

\[
\mathcal F_{p^*}=\{q:p(q)=p^*\}.
\]

At a regular spatial configuration with full translational rank,
\(\dim\mathcal F_{p^*}=n-3\). A 5R arm therefore has a two-dimensional
fixed-position parent. One-dimensional curves, including eight specially chosen
curves, do not establish complete coverage of that parent or of its pointing
image.

Spatial virtual spherical closure is exact as a representation of the position
constraint. Replacing it by a universal joint removes a degree of freedom.
That can define a selected leaf after fixing a valid coordinate, but cannot
silently stand for the whole two-dimensional parent. Likewise, regrouping
intersecting physical revolute axes can be an exact local architecture
operation without proving a global factorization into the desired mechanisms.

Four physical lengths are also insufficient for a general spatial descriptor.
Relative axis directions, attachment positions, offsets, connectivity, ground,
observation joint, and task frame can change behavior without changing those
lengths. Length normalization removes uniform scale, not angular geometry.
The spherical-four-bar literature uses angular link parameters precisely
because scaling the physical device leaves the sector angles unchanged.

The [fixed-position framework](../theory/FIXED_POSITION_KINEMATIC_DECOMPOSITION.md)
and [decomposition ladder](../theory/DECOMPOSITION_LADDER.md) were the durable
replacement for this shortcut: first identify the exact source and declared
task, then justify any reduction and the reconstruction of its image.

### Why pointing at 5R comes before general orientation at 6R

At full translational rank the local fixed-position dimensions are one for
spatial 4R, two for 5R, and three for 6R. A pointing direction belongs to the
two-dimensional sphere \(S^2\); a full orientation belongs to the
three-dimensional rotation group \(SO(3)\). This makes 5R pointing a useful
intermediate problem. Matching dimensions is necessary for these regular
coverage questions, but does not guarantee coverage.

An additional unrestricted terminal roll can lift a suitable 5R pointing
solution to a 6R orientation solution when its axis is the observed pointing
axis and its motion leaves the tool point fixed. It supplies the remaining
rotation about that axis. This is a conditional architecture extension;
arbitrary 6R mechanisms do not follow from arbitrary 5R mechanisms by that
argument. It does not normalize away angular geometry or establish a global
product decomposition of the configuration space.

## 5. A useful failure: the supposedly generic 4R motion was terminal roll

The [V05 audit](../archive/audits/V05_AUDIT_CORRECTIONS.md) found that the original
regular 4R example put the tool point on the terminal axis and aligned the
observed pointing direction with it. Consequently

\[
J_{p,4}=\omega_4\times(p-r_4)=0,\qquad
J_{d,4}=\omega_4\times d=0.
\]

At rank three and nullity one, the fixed-position motion was terminal roll.
The numerical dimension count was correct; the example did not exercise the
nontrivial pointing behavior intended by the experiment.

The case was retained as an explicit terminal-roll control. The active generic
example moved the tool off the terminal axis, and diagnostics began recording
upstream joint participation, pointing speed, terminal-axis distance, and
analytic-versus-finite-difference Jacobian agreement.

This was a change in experimental design, not merely a solver fix. It taught us
to inspect the task image generated by a motion, rather than infer that image
from the existence of a configuration-space curve.

## 6. Task slices and natural mechanism leaves became separate objects

For a 5R parent, one can choose a pointing scalar \(h(d)\) and study levels
\(h(d)=c_0\). This gives a way to slice the source numerically. It does not
guarantee that a proposed fixed-axis four-bar produces the same slice.

The tested fixed-axis **UUUR** construction failed that equivalence check.
[ADR-047](../reference/DECISIONS.md#adr-047--v06h6-closeout-uuur-rejected-factorization-unresolved-v07a-held)
records failure of the selected scalar-level constraint and directed
source-to-child comparison. The parent remained incomplete and no children
qualified for reconstruction. The rejected object was this construction as
this task slice; the evidence did not disprove every possible spatial
decomposition.

[ADR-049](../reference/DECISIONS.md#adr-049--natural-mechanism-leaves-may-differ-from-a-selected-pointing-level-set)
made the next useful distinction. A source-derived mechanism may have a valid
natural branch even when its pointing curve is not a chosen latitude. For the
structured positive control, the physical architecture is shoulder U, elbow R,
wrist U. With virtual spherical closure it is **SURU**. Fixing one exact
coordinate \(\lambda\) of the spherical closure chart yields a frozen-geometry
**UURU** leaf.

The frozen geometry matters. Recomputing axes along a source trajectory would
create a changing mechanism, not one four-bar whose intrinsic behavior is
being measured. Natural leaves trade an overly restrictive task-level-set match
for explicit family-coverage, component, and chart-compatibility obligations.

## 7. The numerical methods now have an evidence contract

### Continuation describes a level set

Forward kinematics defines the mechanism. A Jacobian supplies local dimension,
tangents, conditioning, and correction equations; it is not an additional
kinematic assumption. For a one-dimensional regular level set \(F(q)=0\),
the tangent satisfies \(J_F(q)t=0\). The predictor is
\(q_{\rm pred}=q_k+\Delta s\,t_k\), followed by the augmented corrector

\[
\begin{bmatrix}
F(q)\\
t_k^\top(q-q_{\rm pred})
\end{bmatrix}=0.
\]

This avoids treating one chosen joint as a global parameter through folds.
Both directions are traced. Analytic/geometric derivatives and independent
finite-difference comparisons check the numerical machinery. See the
[Jacobian policy](../methods/JACOBIAN_AND_DERIVATIVE_POLICY.md).

For a regular UURU loop, three U joints and one R joint supply
seven joint coordinates subject to six spatial closure constraints, giving the
one-dimensional branch being traced. Rank loss remains a separate numerical
event. Mobility counting is a local expectation, not a proof of global
configuration-space topology.

### Closure, return, winding, and source coverage are different claims

A small closure residual says that a sampled state satisfies the equations.
A physical return requires compatible body and joint state, including the
internal U-joint cross-frame information used by the solver. Agreement in a
single plotted angle is insufficient.

For a qualified returned trace, unwrapped axis-A displacement gives a numerical
winding candidate

\[
\nu_A=\frac{\widetilde A(s_{\rm end})-\widetilde A(s_{\rm start})}{2\pi}.
\]

Its sign depends on traversal orientation. A zero net winding can still have a
large angular span and retrace a substantial pointing arc. A numerically
returned trace does not establish that every component has been found.

The source embedding is checked separately: mapped configurations must still
give the nominated position and the same output as the standalone mechanism.
For parent reconstruction, one additionally needs source-component
correspondence, complete parameter coverage, compatibility across charts, and
comparison with an independent source result. These are the reasons for keeping
rich records instead of one “Grashof-like” Boolean.

### Some of the complexity is accounting for what was actually established

The package now distinguishes successful numerical return, unresolved
termination, failed local correspondence, unavailable metrics, and accepted
workspace reconstruction. Frozen producer and configuration identities,
input splits, cumulative job charges, retained failed candidates, and immutable
historical receipts make those distinctions auditable. They explain much of
the repository's size without making every historical route an active plan.

## 8. H12/H13H localized a reconstruction problem and stopped honestly

The reconstruction program uses an analytically tractable five-point positive
control to compare direct pointing results, source scalar slices, and natural
mechanism leaves.

The H12 metric repair mattered: the earlier strict comparison was affected by
how differently sampled boundaries were compared. Grid-local comparison and
explicit boundary handling moved the controlling diagnosis to
**STITCHING_CONTROL_BLOCKED**. The direct reference passed the recorded
five-probe comparison; the source \(h=c_0\) reconstruction still had unresolved
intervals. The natural-mechanism column was not interpreted as a successful
reconstruction. See the
[H12 record](../methods/R3A_H12_DIRECT_COMPARISON_METRIC_REPAIR.md).

H13H then investigated source continuation, rasterization, and bounded
refinement. It closed with required intervals unresolved and no validated
frozen source policy. The later corrected study also retained the independent
source refinement discrepancy of about 0.5229 against the 0.02 criterion.
[The documented stop](../methods/R3A_H13H_DOCUMENTED_STOP.md) and
[review-corrected study](../methods/R3A_H13H_REVIEW_CORRECTED_CONVERGENCE_STUDY.md)
are preserved as separate records.

The current clean analytical picture does not erase that failure. Knowing the
answer for a positive control is what makes it useful for testing whether the
numerical family-reconstruction method recovers the answer.

### R3C made source-derived mechanisms independently reconstructible

The [A0 extraction contract](../methods/R3C_A0_BEHAVIOR_ATLAS_CONTRACT.md) and
[A1 exporter](../methods/R3C_A1_MANIPULATOR_TO_MECHANISM_EXPORTER.md) preserved
ordered joint roles, frozen geometry, output conventions, and source provenance
in mechanism payloads. Reconstructed UURU equations were checked against the
source at the stored samples. This was a critical step toward treating each
leaf as an independently evaluable mechanism record.

The [A2 parent campaign](../methods/R3C_A2_5R_PARENT_CAMPAIGN.md) then distinguished
detected parent patterns from actual instantiated child specimens. UURU was the
supported child queue; the UUUR construction remained a backlog item. A pattern
name alone did not count as a solved mechanism. These records enabled the later
generated-atlas work while retaining unresolved source-component identifiers.
Stored-sample agreement and reconstructible payloads still did not authorize
parent workspace reconstruction.

## 9. The recent PA sequence made the parameter-space idea operational

The renewed atlas proposal was deliberately restricted: generate mechanisms from
the manipulator first, cover that generated subset, then consider a broader
family atlas. A uniform box over a large spatial descriptor could spend
substantial budget on irrelevant or invalid geometries.

### Contracts before collecting more data

Two initial defects were repaired in the PA work: assembly witnesses were not
consistently checked against declared physical joint domains, and geometry
validation admitted loop directions the fast closure evaluator could not
interpret. The research examples still use unrestricted joints. Enforcing
declared limits at the interface and choosing an unlimited experimental family
are compatible decisions.

The planar atlas and linked retained views followed. The spatial descriptor
kept architecture, order, ground/observation roles, normalized attachments,
angular geometry, and output/source provenance. The generated input bank
contains 24 parent groups with four queries each, split by parent into
12 training, six calibration, and six final-test groups. The first eight
development witnesses came from two training parents. That is a designed
96-input bank, not 96 solved or independently classified mechanisms.

### Return localization had to be corrected before qualification

An early return localizer could satisfy its section tolerance without meeting
the stricter fast-closure tolerance. Saved cases with residuals around
\(10^{-9}\) were rejected by the \(10^{-10}\) closure criterion. Replaying the
brackets after requiring both conditions resolved that local processing issue
near machine precision. This did not retroactively convert old attempts into
new qualified experiments.

The first overnight attempt also stopped at preflight because a required repair
package was missing. It produced runner/recovery code, not new experimental
results. A subsequent review tightened immutable worker provenance, shared
allocation accounting, and witness admission.

### Fresh confirmation produced the two traces we are looking at

Six fresh confirmation jobs, one h/h2/h4 triple per target, gave:

| Nominated control | Signed A winding at the three resolutions | Fine trace span |
| --- | --- | --- |
| `uru-0.68-0.14-0` | −1, −1, −1 | Approximately \(2\pi\) |
| `uru-0.98-0.24-0` | 0, 0, 0 | Approximately 4.61193 rad |

Both tracing directions returned physically in all six jobs. The confirmation
audit checked 5,694 stored source-output samples. These are sampled-state
checks, not thousands of independent mechanisms. The six new charges brought
the cumulative count from 12 to 18.

The plot's mechanism, unwrapped-A curve, and pointing-sphere marker represent
the same saved accepted state. Normalized trace phase synchronizes progress,
not elapsed physical time or constant angular velocity. The first curve makes
a complete circle; the second has zero net turn while moving over and back
along a substantial arc. The source mapping identifies A with the beta
increment of the fixed-lambda chart.

### PA04 then tested whether a nearby solved mechanism saved work

The reciprocal experiment used one donor from the other training parent,
transported an interior saved state, corrected it on the target, continued the
candidate, checked a local encounter with the nominated anchor, and fell back
to direct continuation if that correspondence was not accepted. Each target
already had a source-generated assembly witness.

| Target | Direct wall time | Assisted wall time | What happened |
| --- | ---: | ---: | --- |
| `uru-0.68-0.14-0` | 4.426 s | 8.140 s | Candidate returned, but no accepted anchor encounter; direct fallback supplied the final result |
| `uru-0.98-0.24-0` | 7.429 s | 7.551 s | Candidate encountered the anchor numerically; no fallback |

These four jobs brought the cumulative charge count to 22. They are two
counterbalanced development pairs, with no demonstrated speed benefit.
The small second-pair difference is not a performance distribution.

The first provisional candidate's raw winding differed from the final
anchor-associated result. That does not prove two globally disconnected
components: finite sample separation and a failed encounter search are weaker
evidence. The second encounter was localized between saved samples 74 and 75;
a distance threshold on the saved points alone would not reproduce that test.

Offline physical-state comparisons supported the distinction between the two
observed transfer outcomes. Their metric combines normalized translation,
body rotation, and U-cross rotation; it is not a distance in metres. Comparing
against a fully solved target trace is a post hoc diagnostic, not an available
free feature for a genuinely unsolved query.

The lesson is specific. Transferring a start does not eliminate the cost of
following a full cycle, especially when a good target witness already exists.
It remains possible that other tasks benefit from retrieval, but that must be
identified and measured separately. The experiment did not test or refute the
general usefulness of parameter-space classification.

## 10. Why the new clean region is believable, and why it has a narrow scope

The positive control was designed to have an analytical answer. Its oracle is
already explicit in [R3A's execution contract](../methods/R3A_L5_FIVE_POINT_EXECUTION.md)
and [positive_control.py](../../src/grashof_workspace/spatial_experiments/l5_reconstruction/positive_control.py).
The recent figure exposes that answer as a region in parameter space. It is
not an independent discovery of a general spatial theorem.

For the specified unlimited shoulder-U/elbow-R/wrist-U arm, the first three
joints reach a spherical wrist shell

\[
|a-b|\leq \|w\|\leq a+b.
\]

The final two joints can point in every direction from the wrist. With terminal
offset \(c\), a desired direction \(d\in S^2\) at position \(p\) requires
\(w=p-cd\). The distances of this wrist sphere from the base span
\([|\|p\|-c|,\|p\|+c]\). Therefore all directions are pointwise reachable iff

\[
\boxed{|\|p\|-c|\geq |a-b|,\qquad \|p\|+c\leq a+b.}
\]

This is precisely the same scalar containment test as the planar case, now
placing a sphere in a shell instead of a circle in an annulus. The simplicity
comes from the prescribed axis geometry, unrestricted joints, rotational
symmetry, and pointing task.

It establishes existence across admissible configurations for every requested
direction. It does not establish that a particular nominated connected
component provides the entire image, that the inverse can be chosen globally
and continuously, that one leaf covers a sphere, or that the numerical stitching
method has recovered it. Joint limits, collisions, displaced wrist axes, general
spatial attachment geometry, and full orientation change the problem.

### The subtle distinction we should put in the figure

In the recorded chart,

\[
R=R_z(\lambda)R_y(\beta)R_z(\alpha),\qquad
d(\beta)=(\cos\lambda\sin\beta,\ \sin\lambda\sin\beta,\ \cos\beta).
\]

At fixed \(\lambda\), this direction belongs to one great circle. Completing that
circle is a different test from covering \(S^2\).

In the current source-generated parameter slice let \(r=b/a\), \(t=c/a\), and
keep the joint witness \(q_0\) fixed. Then

\[
\frac{p(r,t)}a=u_1+r\,u_2+t\,d_0.
\]

**The target position changes with geometry.** This is not a workspace scan of
one fixed arm at one fixed Cartesian target. The full-sphere outer boundary is

\[
t_{\rm sphere}(r)=
\frac{r(1-\cos q_{0,3})}
     {1+r+(u_1+r u_2)\cdot d_0},
\]

under the sign and inactive-inner-boundary conditions derived in the companion.
The selected-circle boundary lies slightly above it:

| \(r\) | Full-\(S^2\) threshold | Full selected-circle threshold |
| ---: | ---: | ---: |
| 0.68 | 0.16351639 | 0.16956023 |
| 0.98 | 0.19728674 | 0.20442831 |

Between these curves, the selected circle is complete but the source parent's
pointing image is partial. This small band is a useful stress test: interpreting
a leaf's full turn as parent dexterity would misclassify it.

For the second control, the analytical allowed arc on that circle measures
4.612060 rad. The saved fine trace span is approximately 4.611927 rad. Their
closeness gives an explanatory check on the observed trace, not a global
component certificate. Sphere area fraction, circle arc fraction, and planar
heading fraction also differ even when the full-coverage inequalities match.

![Planar and structured spatial parameter-space continuity](../assets/parameter_space_bridge/planar_spatial_bridge.png)

The figure is analytical. Its special-family assumptions and numerical inputs
are recorded in the [companion](../theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md);
the retained four-radii and square-bipyramid views remain complementary.

## 11. The inverse-image idea: what is a definition and what would be a result?

For ordered architecture \(T\), parameters \(\theta\), configuration set
\(\mathcal C_T(\theta)\), and declared task map \(h_\theta\), define the behavior
image

\[
\mathcal B_T(\theta)
=\{h_\theta(q):q\in\mathcal C_T(\theta)\}.
\]

For a required output set \(Y\), a behavior region is
\(\mathcal R_Y=\{\theta:Y\subseteq\mathcal B_T(\theta)\}\).
If an exact query-to-mechanism map \(\Phi_M\) preserves the relevant task, then

\[
\mathcal D_M=\Phi_M^{-1}(\mathcal R_Y).
\]

This is the precise reading of **“workspace dexterity is the inverse image of a
mechanism-behavior region.”** As a set formulation, it follows from defining the
map and region correctly. The substantive research work is proving the map
preserves the task, characterizing the region efficiently, and demonstrating
that repeated queries benefit.

For one-dimensional spatial leaves, the quantifiers change. A query generates
a family \(\{\Phi(M,p,\lambda)\}\), possibly across several charts and components.
The relevant parent test involves the compatible union of their output images:

\[
Y\subseteq\bigcup_{\lambda,k}
\mathcal B_{\lambda,k}(M,p),
\]

provided that this family actually covers the source set needed by the task.
Membership of one child in a “full-circle” region is not that statement.
This is the bridge between the appealing atlas idea and the still-open
reconstruction program.

## 12. Papers and the role they play in our thinking

The following distinguishes literature already carried by the project from
later comparisons. It does not claim that every derivation here originated in
these papers.

| Work | Connection to the project | Claim boundary |
| --- | --- | --- |
| C. R. Barker (1985), *A Complete Classification of Planar Four-bar Linkages*, Mechanism and Machine Theory 20(6), 535–554, [institutional record](https://scholarsmine.mst.edu/min_nuceng_facwork/1722/), [DOI](https://doi.org/10.1016/0094-114X(85)90071-0) | Prior classification in three-dimensional nondimensional link-ratio space; the parameter-space framing has established precedent | Do not present “classify behavior in parameter space” as a new idea |
| M. J. D. Hayes, M. Rotzoll, M. L. Husty (2019), *Design Parameter Space of Planar Four-bar Linkages*, [author manuscript](https://carleton.ca/johnhayes/wp-content/uploads/sites/237/Planar_4R_Design_Parameter_Space_Web.pdf), [DOI](https://doi.org/10.1007/978-3-030-20131-9_23) | Connects algebraic input-output factors to geometric design-space classification; supports the use of regions and boundary geometry as an explanatory language | Their ground-normalized signed design coordinates are not silently identified with our positive perimeter-normalized assemblability chart |
| Z. He, K. Hayakawa, M. Ohsaki, *Real and complexified configuration spaces for spherical 4-bar linkages*, [arXiv:2308.03765v2](https://arxiv.org/abs/2308.03765v2), revision December 4, 2024 | Analytical configuration-space expressions for genuine spherical four-bars; a source for symbolic controls and for respecting angular geometry | Does not characterize generic spatial UURU mechanisms or certify our source-to-child mapping |
| J. M. McCarthy and G. S. Soh (2011), *Geometric Design of Linkages*, 2nd ed., especially [chapter 7: Analysis of Spherical Linkages](https://link.springer.com/chapter/10.1007/978-1-4419-7892-9_7) | The spherical-rotatability reference expressly named in the August 4 workshop; common-center geometry makes the proposed reduction's prerequisites explicit | Background and analytical tools are distinct from evidence that a particular reconstructed family is complete |

The PA paper outline explicitly includes Barker, Hayes–Rotzoll–Husty, and
He–Hayakawa–Ohsaki. Earlier archived theoretical notes connect the project to
linkage kinematics more generally. The first three are the direct literature
bridge for the present parameter-space narrative.

The sources provide context, methods, or control families. None supplies the
missing evidence for the current general spatial reconstruction. Our main
contribution candidate is the source-query-to-behavior-atlas construction and
its validated use for workspace characterization, with any computational reuse
claim evaluated separately.

**Additional reading identified at this checkpoint:** M. J. D. Hayes, M. Rotzoll,
C. Ingalls, and M. Pfurner (2020), *Design Parameter Space of Spherical Four-Bar
Linkages*, [publisher record](https://link.springer.com/chapter/10.1007/978-3-030-55061-5_3).
This is directly relevant to angular design-space classification and the
planar/spherical relationship. It is a retrospective addition to the reading
list, not an asserted influence on the earlier experiments. Its abstract and
bibliographic record were checked; its full classification has not been
independently reproduced here.

## 13. What the repository's different strands are for

The package's fits and starts are a record of different questions, not evidence
that every module is a competing implementation of one settled algorithm.

| Strand | Where to orient yourself | Why it remains useful |
| --- | --- | --- |
| Exact planar reference | `planar3r.py`, `fourbar.py`, PA planar atlas | Exact task predicates, regression control, and human-readable parameter geometry |
| Spatial mechanism laboratory | `spatial4bar_explorer/`, later standalone `spatial_fourbar_solver/` in the PA export | Intrinsic closure, continuation, return, and mechanism behavior |
| Source-chain and decomposition research | `spatial_experiments/`, `decomposition_ladder/` | Exact source task, component correspondence, direct reference, family reconstruction |
| Generated parameter atlas | `parameter_atlas/` in the PA export | Role-preserving descriptors, controlled datasets, state transfer, future prediction |
| Evidence and research memory | `docs/`, `results/`, immutable experiment receipts | What was tried, what failed, what is accepted, and how to reproduce it |

These are conceptual trunks. They do not require five permanent Git branches.
Short-lived review branches can isolate contracts, planar controls, spatial
experiments, and analytical documentation while preserving the original commit
history.

The most useful immediate checkpoint is a documentation draft PR. A subsequent
code PR should use the actual PA branch history, fix the two outstanding
admission/reporting defects, and carry the observed negative acceleration
result honestly. A software merge need not wait for a favorable scientific
result; it does require reliable semantics and reproducibility.

## 14. What changes next, and what this inflection preserves

The [implementation plan](../methods/PARAMETER_SPACE_CHECKPOINT_REVIEW_AND_PLAN.md)
starts with zero-new-solve work: repair portable capsule comparison, prevent
incomplete timed attempts from receiving accepted scores, package the saved-path
diagnostics, and make current entry points tell the same story.

The analytical bridge should then become a durable control. A later direct
parameter transect can deliberately cross both the full-sphere and full-circle
boundaries, with predictions specified before any new traces. That experiment
would check how the numerical observations follow known transitions. It would
not independently prove the analytical oracle or train a general spatial
classifier.

For the paper, the narrative is now:

1. Introduce the exact planar arm-to-four-bar construction and historical
   parameter-space classification.
2. Show the ordered normalized atlas, the fixed-arm line, and task-specific
   behavior regions with the retained visualizations.
3. Present the circle-in-annulus / sphere-in-shell bridge as an explicitly
   structured spatial control.
4. Show why a full leaf circle and a full parent pointing sphere differ.
5. Describe source-generated UURU records, numerical evidence, and the reciprocal
   transfer experiment at its measured strength.
6. State the remaining component/coverage/reconstruction obligations and the
   bounded next experiment.

The important progress is that several ideas once blended together are now
individually testable: exact analytical reachability, numerical trace behavior,
state-transfer usefulness, parameter-space classification, and parent workspace
reconstruction. Their connection is still the project. Keeping their evidence
distinct makes the attractive new figure useful without asking it to carry
claims it has not established.

### Maintaining this research memory

Append future checkpoints with four short items: the question tested, the result,
the interpretation that changed, and the source artifact/commit. Update the
opening context table when the current state changes; leave dated experiments,
failed hypotheses, and their receipts intact. This is enough to keep a readable
thread through the package without flattening its history.
