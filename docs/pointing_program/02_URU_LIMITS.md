# 02 · Joint limits on URU

**Decision.** Keep the ideal atlas as an outer bound. Intersect the **physical configurations** with their admissible joint domains before projecting them onto the pointing sphere. Begin with two stops for which that intersection can be calculated exactly. Then add the remaining joints through a branch-complete direction solver.

This is a proposed extension to the six-family snapshot `c48dfd9`. The derivations below use its particular geometry. The numerical spot checks are separate from existing project evidence. No robot model, collision model or manufacturer stops are assumed. Angles in the code are radians. Degrees below make the examples easier to inspect.

## What to prune

Let $Q$ denote the allowed physical angles, $p(q)$ the tool point, $d(q)$ its unit axis, and $F(p,d)$ all physical solutions of that request over every assembly and turn. Define

$$
D_Q(p)=\{d\in S^2:F(p,d)\cap Q\ne\varnothing\},
\qquad
W_Q^{\rm full}=\{p:D_Q(p)=S^2\}.
$$

If $Q_1\subseteq Q_2$, then $D_{Q_1}(p)\subseteq D_{Q_2}(p)$. This is the mathematical justification for starting from the ideal set. It also gives a regression test for every pair of nested limit profiles. A failed ideal direction can be discarded immediately. A successful ideal direction needs at least one allowed witness. A single forbidden posture says very little about the other assemblies.

The existing A presenter, `docs/paper/interactive/pointing_lab/pointing_math.js::pose`, selects a particular yaw, a positive elbow and a principal wrist pitch. That is sufficient for an unrestricted display. For example, take $(a,b,c)=(1,1,0.25)$, $p=(1.25,0,0)$ and $d=+e_x$. Both rows produce this request under `src/grashof_workspace/pointing_families/source.py::fk`.

| Shoulder yaw | Shoulder pitch | Elbow | Wrist yaw | Wrist pitch | With wrist stops $[170°,190°]$ and $[-130°,-110°]$ |
|---:|---:|---:|---:|---:|---|
| 0° | −60° | 120° | 0° | −60° | Rejected |
| 0° | −60° | 120° | 180° | −120° | Accepted |

The two tool frames can differ in spin. Retain the frame of every admitted branch for the roll study. The first regression should deliberately reject the currently displayed posture while leaving the direction green.

## An exact first result with stops on joints 1 and 3

**Assumptions.** Family A has local axes $z,y,y,z,y$, with centers at the shoulder, shoulder, elbow, wrist and wrist. Links translate along local $+x$, $a,b>0$ and $c\ge 0$. Let $q_1\in I_1$ and $q_3\in I_3$ be independent nonempty closed intervals. Joints 2, 4 and 5 can each realize the full circle. This is a pointwise result across assemblies.

The required wrist center is $w=p-cd$. Its distance from the shoulder depends only on the elbow. Form

$$
J_3=\{\sqrt{a^2+b^2+2ab\cos q}: q\in I_3\}=[L,U],
\qquad
A_1=(I_1\cup(I_1+\pi))\bmod 2\pi.
$$

Compute $L,U$ from both endpoints and any interior multiples of $\pi$. Use the full cosine range for spans of at least one turn. For disjoint input intervals keep a **union** of closed radial intervals and merge only actual overlaps or touching endpoints.

Then the exact direction predicate is

$$
\|w\|\in J_3
\quad\land\quad
\big(w_x=w_y=0\ \lor\ \arg(w_x+i w_y)\in A_1\big).
$$

**Why the antipodal sector appears.** In the plane selected by $q_1$, the vector to the wrist is a rotation by $q_2$ of $a e_x+b R_y(q_3)e_x$. For each allowed radius, free $q_2$ takes that vector around the entire plane circle. The signed horizontal coordinate can therefore be positive or negative. A vertical wrist works in any allowed plane. At radius zero the two proximal links fold exactly and $q_2$ is free. Finally the unrestricted wrist can produce any residual direction. These constructions prove sufficiency as well as necessity, including equality.

**Whole-sphere test.** Let $\rho=\|p\|$, $r=\sqrt{p_x^2+p_y^2}$, and let $B(p,c)$ contain every bearing of a **nonzero** point in the closed horizontal disk of radius $c$ centered at $(p_x,p_y)$. Then

$$
\boxed{p\in W_Q^{\rm full}
\quad\Longleftrightarrow\quad
[|\rho-c|,\rho+c]\subseteq J_3
\quad\land\quad B(p,c)\subseteq A_1.}
$$

The wrist sphere spans the displayed interval of distances and projects onto that entire disk. Universal quantification distributes over the conjunction, so the two containments can be checked separately. For an **existence** query the same wrist point must pass both tests. Separate nonempty intersections could refer to different directions.

| Disk geometry | Bearings to check |
|---|---|
| $r=c=0$ | Empty set. The wrist is on the vertical axis. |
| $r<c$ | All bearings. |
| $r=c>0$ | Open semicircle centered on $\arg(p_x+i p_y)$. Its closure gives the same containment decision because $A_1$ is closed. |
| $r>c$ | Closed arc centered on that bearing, half-width $\arcsin(c/r)$. This is a singleton for $c=0$. |

**Worked atlas slice.** Take $(a,b,c)=(1,1,0.25)$, $I_1=[-15°,15°]$, $I_3=[80°,140°]$. The elbow image is approximately $[0.68404029,1.53208889]$. At $p=(1,0,0)$ the required radii are $[0.75,1.25]$, and the bearing half-width is $14.47751219°$. All directions survive. At $p=(0,1,0)$ the disk lies wholly outside both allowed bearing sectors. No direction survives. The ideal radius and original bipyramid coordinates are identical. At $p=(-1,0,0)$ the antipodal sector restores full pointing. Narrowing the yaw half-width to $14°$ makes the first point partial. An outward heading still works and a ray tangent to the projected disk fails.

This suggests a useful first figure. Show a horizontal cut with the ideal shell, the elbow-restricted radial intervals and the two surviving yaw sectors. For a centered yaw interval $[-\eta,\eta]$ with $0<\eta<\pi/2$ and $r>c$, the full-pointing sector half-width is $\eta-\arcsin(c/r)$ where nonnegative. The boundary has a finite angular setback because **every** wrist displacement must fit. This is a direct analytical prediction for the Lab.

## General independent stops on all five physical joints

For a regular request, exploit the ideal solution structure before trying any nonlinear search. The following enumeration is exhaustive modulo turns where $H>0$, the proximal triangle is nondegenerate and each local wrist direction is off its poles.

1. Compute $w$, $H=\operatorname{hypot}(w_x,w_y)$, $R=\|w\|$. Reject only a proved violation of $|a-b|\le R\le a+b$. Near either contact retain a boundary record.
2. Use $(q_1,h)=(\arg(w_x+i w_y),H)$ and $(\arg(w_x+i w_y)+\pi,-H)$. For each, use both elbow signs with $C=(R^2-a^2-b^2)/(2ab)$ and $q_3=\operatorname{atan2}(\pm\sqrt{1-C^2},C)$. Near contact evaluate the sine numerator by the factored triangle product in the current presenter. Clamp only a documented roundoff excursion.
3. Compute $q_2=\operatorname{atan2}(-w_z,h)-\operatorname{atan2}(b\sin q_3,a+b\cos q_3)$. Rotate $d$ into the forearm frame as $v=R_y(-q_2-q_3)R_z(-q_1)d$.
4. Take $u=\operatorname{atan2}(v_y,v_x)$ and $t=\operatorname{atan2}(-v_z,\operatorname{hypot}(v_x,v_y))$. Test both $(q_4,q_5)=(u,t)$ and $(u+\pi,\pi-t)$. This gives at most eight regular angle tuples before lift selection.
5. For a geometric angle $x$ and a physical interval $[l,h]$, the complete integer lift range is $\lceil(l-x)/(2\pi)\rceil\le k\le\lfloor(h-x)/(2\pi)\rfloor$. Record the range and at least one concrete $x+2\pi k$. For an already specified unwrapped physical state, test the literal value. Never change its turn during motion to escape a stop.
6. Independently check the five source angles, position, unit direction and rotation using source FK and a separate product-of-exponentials implementation. Record contacts, active stops, rejected branch reasons, residuals, unresolved cases and whether enumeration was exhaustive. Deduplicate coincident geometric states while retaining every admissible turn range.

This is analytical inverse kinematics for a single constrained request. The earlier two-stop containment test answers its whole-sphere question without per-direction inversion. Track their costs separately.

| Degeneracy | Required treatment |
|---|---|
| $H=0$, $R>0$ | Yaw is free. For each elbow, determine pitch then solve the remaining wrist limits over allowed yaw arcs. Split at chart changes, poles and limit contacts, including tangent touches. |
| $w=0$ | Require $a=b$ and an allowed odd multiple of $\pi$ for the elbow. Search the allowed shoulder pair jointly with the wrist. A failed choice of zero shoulder angles cannot exclude the request. |
| $R=a+b$ or $R=|a-b|>0$ | Merge coincident elbow signs modulo turns. Keep the boundary and verify the physical lift. |
| Local $v=\pm e_z$ | Wrist yaw is free and pitch is $\mp\pi/2$ modulo a turn. Intersect both domains, preserving the yaw continuum for later roll calculations. |
| Uncertain arithmetic or incomplete search | A validated witness establishes feasibility within its recorded precision. Otherwise return UNKNOWN until all cases have been excluded. |

## From individual queries to a limited atlas

Three complementary approaches have different jobs.

| Approach | What it earns | Principal risk |
|---|---|---|
| Analytical reductions like the two-stop test | Fast exact set predicates with interpretable boundaries | A symmetry can disappear when another stop is introduced |
| Branch enumeration and adaptive subdivision | Practical all-joint queries, visible competing assemblies, quantitative bounds | Missed singular families or a tiny excluded patch |
| Physical continuation and limit events | Which motions survive from a given start and where a path hits a stop | An observed component covers only part of the all-assembly set |

For an all-joint sphere, start with six normalized cube faces and subdivide each angular patch. Bound the preimages with outward-rounded interval arithmetic on continuous local charts. A branch whose angles stay inside the limits and whose construction is valid over a whole patch certifies that patch. To exclude a patch, exclude every possible branch over the patch, including singular cases. Otherwise subdivide or label it unresolved. Split seams explicitly. A successful center sample alone earns a point marker.

Report a lower area fraction from certified feasible patches and an upper fraction of one minus the certified excluded area fraction. Use spherical patch areas, with shared boundaries counted once. Report isolated contacts separately. FULL requires coverage of all directions including boundaries. NONE requires exclusion of every direction. PARTIAL requires both an admitted and an excluded direction. UNKNOWN remains available even when the area bounds nearly coincide. Keep floating witnesses visibly distinct from proofs. A pointwise result makes no assertion of continuous path tracking.

## Codex work order

All paths below are relative to the six-family source tree. Each row is independently reviewable.

| Step | Build | Acceptance |
|---|---|---|
| 02.1 | Add `src/grashof_workspace/pointing_families/limits.py` and `tests/test_pointing_limits.py`. Store each physical joint’s name, order, calibration sign and zero, unrestricted or closed lifted interval, unit and immutable profile hash. Model a locked joint explicitly if supported. | Reject reversed, nonfinite and ambiguous wrapped intervals. Reproduce the old ideal route with all limits disabled. Check endpoints, seam crossing via a lifted interval, several turns and the literal-state rule. |
| 02.2 | Add `limited_a.py` with the two-stop theorem, directional mask, whole-sphere containment and the worked slice. | Test both tangencies, both signed bearings, a vertical wrist, $r=c$, zero offset, full-turn equivalence, scale invariance and nested profiles. A failed full test alone cannot distinguish PARTIAL from NONE. |
| 02.3 | Add regular all-branch enumeration and a degeneracy ledger. Add `tests/test_pointing_limits_a.py`. | The alternate-wrist example must pass. Generate allowed angles, use independent FK to form requests and recover a valid lift. Publish UNKNOWN counts for singular tests. Require zero false exclusions of generated feasible states. |
| 02.4 | Add adaptive section and sphere bounds. Expose an opt-in limited layer in the offline Lab beside the immutable ideal result. | Check seam, poles, narrow forbidden slivers and equality cases. Verify analytical controls against the independent route. Report remaining unresolved area at each refinement, wall time and branch counts. No full label from finite sampling. |
| 02.5 | Add a separate physical-motion study with a named initial lift. | Recover each source angle in physical order, verify the limit event by FK, handle simultaneous and grazing contacts, and distinguish an admitted static direction from a continuous path reaching it. |

The old descriptor $(a,b,c,\rho)/s$ remains valid for the ideal view. For the limited layer retain the base-frame **vector** $p/s$, all ordered geometry and frame identifiers, scale $s$, direction or section definition, limit profile hash, tolerance model and method version. Use reduced coordinates only with a proof of the surviving symmetry. Do not revolve a limited slice indiscriminately.

**Integration detail.** The solver already distinguishes physical limits from search boxes in `spatial_fourbar_solver/physical_domain.py` and localizes events in `continuation.py`. Its helper takes seven loop coordinates. For A’s fixed-lambda directed map, `source_uuru.py::lift_fixed_lambda_coordinates` adds $(x_1,x_0,-x_6,-x_5,-x_4,-x_3,-x_2)$ to the source witness in zero-based loop indexing. A physical stop $[l_i,h_i]$ on one-based joint $i$ therefore becomes $[q_i^0-h_i,q_i^0-l_i]$ for $x_{7-i}$, conditional on this exact map and reference lift. Leave the two virtual angles unconstrained by hardware. Check the actual source after every lift. The underlying `AngularInterval` requires a strict width, so a lock needs its own representation. Preserve old unrestricted geometries, hashes, thresholds and dispositions.

**Roll handoff.** A free aligned terminal roll that fixes the task point and axis supplies all spin angles for any surviving witness. With finite roll, transform each accepted frame into a common local spin chart, add its allowed roll interval and union the resulting circular arcs. A complete direction sphere can still miss orientations.

### Reproduction and starting prompt

Run the standalone prototype from this directory with Python and NumPy.

```sh
python limited_controls.py
```

The five self-tests cover the A same-radius split and contacts, the B pitch slab and two isolated rings from item 03, and direct rotation products for the alternate A and C witnesses. Import `a_full(lengths, p, yaw, elbow)` or `b_full(lengths, p, pitch)` for other examples. Pass each interval as a closed pair of unwrapped radians. False means the full-sphere condition failed. It leaves ordinary reachability undecided. The B ideal test uses rational arithmetic on the decimal representations of inputs. Trigonometric comparisons use a small floating allowance, so this script is a numerical illustration of the analytical results. It runs independently of production code and stored traces.

For a separate exploratory check, the A worked slice at $p=+e_x$ was reconstructed with positive horizontal reach, positive elbow and principal wrist pitch. The six signed Cartesian axes plus 1,000 normalized Gaussian triples from NumPy `default_rng(12)` passed the stated limits. Maximum position and direction residuals through source FK were each below $5\times10^{-16}$ in this run. Both alternate wrist poses above were forward checked too. The containment argument supplies the coverage result. These samples only exercise the signs and frame conventions.

Run these baseline checks on the six-family tree. Add the two proposed test modules as they are created.

```sh
PYTHONPATH=src python -m pytest tests/test_pointing_families_source.py tests/test_l5_pointing_oracle.py tests/spatial_fourbar_solver/test_physical_domain_contract.py tests/spatial_fourbar_solver/test_continuation.py
node docs/paper/interactive/pointing_lab/check_math.cjs
```

> Implement 02.1–02.3 first, preserving the ideal route and all saved research evidence. Deliver executable point and two-stop full-query predicates, deterministic fixtures, an independent FK comparison and a table of unresolved strata. Proceed to 02.4 with explicit uncertainty. Keep 02.5 and its component claims separate. Show the same-radius split and the alternate wrist witness before expanding the sweep.

## Implementation status · 16 December 2026

The [Work 02 release](../../results/pointing_program/02_uru_limits/2026-12-16_work02_release/manifest.json)
passes 02.1–02.3 and preserves the pre-Work02 tree snapshot plus the rejected
single-presenter/accepted-alternate-wrist discriminator. Reference
calculations, measured returns and numerical inverse estimates are separate;
the motion category is `NOT_RUN`.

02.4 remains blocked on an outward-rounded patch proof that covers every
regular branch and singular stratum. The smallest unresolved patch touches a
joint-limit endpoint at a wrist pole; resumption needs explicit free-yaw
interval coverage and outward bounds for neighboring branches. 02.5 remains a
separate study; a grazing stop with both step endpoints inside needs a bounded
event function, stationary-event localization and an independently
FK-verified contact. No sampled sphere or trace is a global certificate.

## Work 02B restricted reconstruction · 16 December 2026

The [review-corrected Work 02B release](../../results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_review_corrections_final/manifest.json)
advances the restricted 02.4 interface without claiming the general patch
theorem. The
[earlier V2 package](../../results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_v2_lab_release/manifest.json)
remains unchanged as historical evidence. Position reach is computed
independently of tool-direction samples. On the review's 158,385 screened-in
former unknown nodes, production returns 22,349 constructive `YES`, 135,938
distance-bound `NO` and 98 guarded refinement `UNKNOWN`; these are pointwise
node comparisons, not whole-cell or volume decisions.

The locked W control with only $q_5=0$ has exact shell $[0.25,2.25]$ and exact
volume $47.647488579445195$; source FK and an independent space-frame
product-of-exponentials calculation verify accepted witnesses. Solver V2 also
checks the signed yaw sheet, literal locks, tangent endpoints, long terminal
links, nested five-stop domains and authored decimal provenance. Exact contacts,
one-ULP exterior counterexamples, periodic wrist seams, singular
shoulder/elbow families, unit rescaling and reopened limits remain regression
controls.

For the exact shipped five-stop intervals, a constructed missing direction
proves the full-pointing workspace empty for the ten frozen arms and W. Reach
remains nonempty and is reconstructed separately. The 59 corrective meshes
report analytical radial references, constructive evidence, numerical
tessellation measures and sampled diagnostics as different categories. The
thin full mesh has zero tested physical-predicate vertex or centroid violations
at resolution 128 and a 0.807186% volume error. Its radial-heading reach lower
bound is 0.187007812253 exactly and 0.186974957527 after tessellation.

Quantitative limited-mesh use remains `BLOCKED`. Arm 02 is the smallest mesh
residue: four unknown nodes, a 0.0068127862 confirmed/possible volume gap, two
centroids over the declared reach-error budget and 62 of 512 diagnostic
centroids classified direct `NO`. Resumption requires outward-rounded bounds
for those four wrist boxes and shifted/refined whole-cell reconstruction whose
all-vertex/all-centroid audits remove the violations. The corrective manifest
records the standalone and integrated Lab, request-identity, download and
offline-browser results without duplicating run totals here.

Outside the reviewed five-stop preset, the smallest recorded general unresolved
control remains $(a,b,c)=(1,1,0.25)$,
$p=(0.1,0.2,0.3)$ with degree intervals
$q_1,q_2=[-1,1]$, $q_3=[20,25]$, $q_4=[30,31]$ and $q_5=[40,41]$.
The current direct event search finds no witness but correctly returns
`UNKNOWN`. Resumption requires outward-rounded subdivision of every remaining
$(q_4,q_5)$ box, seam/tangency splits and exhaustive singular shoulder/elbow
handling; a finite miss cannot authorize `NO`. A general full-pointing result
additionally needs certified direction-patch coverage including edges and
poles. The 98 reviewed refinement nodes likewise require outward-rounded bounds
before promotion. No finite grid or reconstructed surface is a global
certificate. Work 02.5 physical continuation is still `NOT_RUN`.
