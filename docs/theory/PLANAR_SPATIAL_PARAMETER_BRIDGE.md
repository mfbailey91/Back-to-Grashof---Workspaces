# Planar and structured spatial parameter-space bridge

Review date: December 11, 2026. Scope: the supplied PA-04 evidence and the structured, unrestricted U-shoulder/R-elbow/U-wrist 5R positive control. This is an independent derivation and analytical figure; no iterative inverse-kinematics, correction, continuation, or new research jobs were run.

This is the mathematical companion to [the project progression](../research/PROGRESSION_TO_PARAMETER_SPACE.md) and [the checkpoint review and implementation plan](../methods/PARAMETER_SPACE_CHECKPOINT_REVIEW_AND_PLAN.md). It preserves the special-family assumptions, explains why the clean picture is justified, and identifies what still needs experimental evidence. The existing [positive-control implementation](../../src/grashof_workspace/spatial_experiments/l5_reconstruction/positive_control.py) supplies the architecture and shell oracle being examined.

## Assessment

The clean parameter region is justified **for this specified family**. Its simplicity follows from two geometric facts: the proximal wrist workspace is a complete rotationally symmetric shell, and the distal two-axis wrist produces every pointing direction. The planar 3R argument has precisely the same scalar inequalities, with a wrist circle in an annulus replacing a wrist sphere in a shell.

That gives a sound bridge to the planar work. It does not turn the result into a general spatial Grashof criterion or establish that a particular returned numerical component covers the analytic feasible set.

The most consequential refinement is that the **full-sphere boundary differs from the full fixed-lambda-circle boundary**. A thin, nonempty region has a complete pointing circle but incomplete pointing on the sphere. Both boundaries belong in the next figure.

![Planar and spatial full-output parameter regions, followed by the current spatial source-parent slice with separate sphere and section boundaries.](../assets/parameter_space_bridge/planar_spatial_bridge.png)

The [PDF](../assets/parameter_space_bridge/planar_spatial_bridge.pdf) and [SVG](../assets/parameter_space_bridge/planar_spatial_bridge.svg) retain exportable versions. Panels A and B hold \(r=0.68\) fixed and vary target radius and terminal length. Panel C instead varies the two length ratios while fixing the source joint angles; its target moves. Matching colors across A and B express the same scalar reachability test, not equal mechanisms, trajectories, or configuration-space topology.

### The quantifiers behind the picture

Let \(\mathcal C(z)\) be the admissible configuration set for descriptor \(z\), and let \(h_z\) map configurations to the declared output space \(Y\), such as \(S^1\) or \(S^2\). A full-output behavior region is

\[
\mathcal B_Y=\{z:h_z(\mathcal C(z))=Y\}.
\]

If a manipulator/query map \(\Phi_M(p)\) preserves the relevant configurations and output, then its task region can be written

\[
\mathcal D_M=\Phi_M^{-1}(\mathcal B_Y).
\]

This makes “workspace dexterity is the inverse image of a mechanism-behavior region” precise. The set identity is straightforward once the correspondence is established. The substantive work is to construct the correspondence, choose a descriptor that retains the required geometry and roles, and characterize its behavior region independently enough to answer new queries.

For the present analytical control, the shell construction proves pointwise feasibility across admissible assemblies. If a continuation run returns only \(\mathcal C_0\subseteq\mathcal C(z)\), the relevant observed output is \(h_z(\mathcal C_0)\). Full coverage by the union does not imply full coverage by that returned set. Replacing \(\mathcal C\) with a nominated reachable component introduces an additional claim that the current analytical figure does not settle.

## 1. Why the structured 5R shell oracle is valid

Let the proximal lengths be \(a,b>0\), with terminal offset \(c\geq0\). The implemented home axes are z and y at the shoulder, y at \((a,0,0)\), and z and y at the wrist \((a+b,0,0)\). The home terminal direction is \(+x\). Joints are unrestricted; collisions are not modeled.

Joints 2 and 3 form a planar two-link arm in a vertical plane, while joint 1 rotates that plane about the vertical axis. Its wrist-center set is exactly

\[
\mathcal W=\{w\in\mathbb R^3:|a-b|\leq\|w\|\leq a+b\}.
\]

Necessity follows from the triangle inequality. Sufficiency is constructive. For \(w=(w_x,w_y,w_z)\), choose

\[
q_1=\operatorname{atan2}(w_y,w_x),\qquad H=\sqrt{w_x^2+w_y^2},
\]

\[
\cos q_3=\frac{\|w\|^2-a^2-b^2}{2ab},\qquad
q_2=\operatorname{atan2}(-w_z,H)
-\operatorname{atan2}(b\sin q_3,a+b\cos q_3).
\]

Either elbow sign is admissible. Axis and fully folded degeneracies need an arbitrary-angle choice or a limiting construction; they do not remove those pointwise reachable positions.

In the proximal wrist frame,

\[
d_{\rm local}=R_z(q_4)R_y(q_5)e_x
=(\cos q_4\cos q_5,\sin q_4\cos q_5,-\sin q_5).
\]

This covers \(S^2\): choose \(q_5=-\arcsin d_z\), \(q_4=\operatorname{atan2}(d_y,d_x)\), with arbitrary \(q_4\) at the poles. Therefore desired tool position \(p\) and direction \(d\) are feasible if and only if

\[
\boxed{|a-b|\leq\|p-cd\|\leq a+b.}
\]

This is a sufficiency argument, not only a necessary length bound. Arbitrary spatial four-link geometry would not inherit it: the axis architecture and distal pointing map are essential.

With \(\rho=\|p\|\),

\[
\min_d\|p-cd\|=|\rho-c|,\qquad \max_d\|p-cd\|=\rho+c.
\]

The extrema occur at directions parallel or antiparallel to \(p\), with zero radius interpreted directly. Full pointing is therefore exactly

\[
\boxed{|\rho-c|\geq|a-b|,\qquad \rho+c\leq a+b.}
\]

Closed inequalities include singular boundary configurations. Strict inequalities exclude the proximal folded and extended limits for all directions. They do not prove a globally nonsingular parameterization, a continuous global inverse-kinematics section, or nominated-component coverage. The spatial wrist has coordinate singularities; the returned trace has separate correspondence obligations.

The distinction matters when reading implementation labels. The mathematical reachability region includes equality. The implemented oracle reserves COMPLETE for margins outside its numerical boundary band and sets complete=False for BOUNDARY. A boundary flag therefore does not mean that the corresponding exact direction or all-output condition is physically impossible. It means that the routine declines its strict-interior label at the declared tolerance. The plots use analytical set membership and draw the active equality curves; they do not alter receipt dispositions or numerical acceptance thresholds.

## 2. Exact planar continuity

For unrestricted planar 3R, terminal heading \(\phi\) gives

\[
w(\phi)=p-c(\cos\phi,\sin\phi).
\]

The proximal wrist workspace is an annulus with radii \(|a-b|\) and \(a+b\). Taking extrema over \(S^1\) gives exactly the same full-heading inequalities.

- Planar 3R: the entire wrist circle lies in a wrist annulus.
- Structured spatial 5R: the entire wrist sphere lies in a wrist shell.

The output dimension changes; the radial containment test remains the same because of the specified symmetries. For a fixed planar arm, the full-heading radial set is

\[
\left[0,\min(c-|a-b|,a+b-c)\right]
\ \cup\
\left[c+|a-b|,a+b-c\right],
\]

retaining only valid nonnegative intervals. This allows a disk, annulus, disk plus annulus, or degenerate boundary sets. Under strict margins one can keep a planar elbow branch around the heading circle, obtaining a continuous periodic path in joint-angle space modulo \(2\pi\).

### Grashof requires the task's physical roles

The physical link order is \(a,b,c,\rho\). Reversing traversal from the virtual ground through the terminal link, the code uses

\[
(\text{ground,input,coupler,output})=(\rho,c,b,a).
\]

The task asks for full rotation of that designated terminal/input link relative to ground. A sorted Grashof inequality loses this information. For example, \(a=4,b=1,c=3,\rho=3\) is strictly Grashof because \(1+4<3+3\), but \(|\rho-c|=0<|a-b|=3\); terminal-heading coverage is incomplete. This is a role issue, not a failure of Grashof's theorem.

### A fixed planar arm occupies an atlas line

This is exact under the implemented perimeter normalization if the affine parameter is stated. Set \(A=a+b+c\), \(\eta=\rho/(A+\rho)\). Then

\[
x=\frac{(a,b,c,\rho)}{A+\rho}
=(1-\eta)(a/A,b/A,c/A,0)+\eta(0,0,0,1).
\]

This is a straight line in the normalized simplex and in any affine contrast chart. It is not parameterized linearly by physical \(\rho\).

Assemblability closes to

\[
\sum x_i=1,\quad x_i\geq0,\quad \max_i x_i\leq\tfrac12.
\]

Its six vertices are \((e_i+e_j)/2\), \(i<j\): an octahedron, equivalently the retained square bipyramid. Zero links and zero ground are limiting/degenerate cases. The implemented contrasts

\[
u=x_1+x_2-x_3-x_4,\quad
v=x_1+x_3-x_2-x_4,\quad
w=x_1+x_4-x_2-x_3
\]

map the six vertices to the signed coordinate-axis unit vectors. Their zero planes are the pair-sum change-point planes. Designated terminal coverage remains a separate role-aware label.

## 3. The moving-target source-parent slice

Normalize by \(a=L_1\): \(r=L_2/L_1\), \(t=c/L_1\). The controls hold

\[
q_0=(0.4,-0.6,1.25,0.45,-0.35)
\]

fixed while varying geometry, so

\[
\bar p=p/L_1=u_1+r u_2+t d_0,\qquad x=\|\bar p\|.
\]

The target changes with geometry. This is a two-dimensional slice of the geometry/query description, not a fixed-position sweep of one arm.

Three different sweeps should stay distinct in future captions. A fixed-arm workspace sweep changes \(p\) while holding all physical lengths fixed. A fixed-target design sweep changes the arm while holding \(p\) fixed. The source-parent sweep here changes lengths and regenerates \(p\) from the same joint configuration. It is useful because every chosen query starts with a known assembly witness. It also explains why transferred assembly states may save little work: the target already supplies its own exact source witness.

For the recorded witness,

\[
u_1\cdot u_2=\cos(1.25),\quad
u_1\cdot d_0=0.5921218800242671,\quad
u_2\cdot d_0=0.8458554373125954.
\]

Full pointing requires \(|x-t|\geq|1-r|\) and \(x+t\leq1+r\).

### No hidden inner hole in the displayed domain

Let \(U=u_1+r u_2\). For \(t\geq0\),

\[
x-t=\|U+t d_0\|-t\geq U\cdot d_0.
\]

Throughout \(r\in[0.5,1.2]\),

\[
U\cdot d_0-|1-r|\geq0.515049598680565>0.
\]

Check only the interval endpoints and kink at \(r=1\) of this piecewise-linear expression. Therefore \(x>t\) and the inner constraint is strictly satisfied for all nonnegative \(t\) in this \(r\) range. A 351-by-301 grid over \(t\in[0.05,0.35]\) gives minimum actual inner margin 0.6986629980. The projection inequality, not the finite grid, supplies the domain-wide argument.

### Full-sphere outer boundary

Set \(s=1+r\), \(v=U\cdot d_0\), \(k=\|U\|^2=1+r^2+2r\cos q_3\). At the boundary,

\[
\sqrt{k+2vt+t^2}+t=s.
\]

Squaring the nonnegative branch gives

\[
\boxed{t_{S^2}(r)=\frac{s^2-k}{2(s+v)}
=\frac{r(1-\cos q_3)}{1+r+(u_1+r u_2)\cdot d_0}.}
\]

The denominator and branch condition must be respected. For the recorded noncollinear witness, \(\|U\|<s\), so \(s+v>0\); the displayed boundary is on the correct branch.

## 4. A full section is weaker than full pointing

For these world-chart controls,

\[
R=R_z(\lambda)R_y(\beta)R_z(\alpha),\qquad
d(\beta)=(\cos\lambda\sin\beta,\sin\lambda\sin\beta,\cos\beta).
\]

Alpha does not affect pointing; fixed \(\lambda\) selects a great circle with normal \(n=(-\sin\lambda,\cos\lambda,0)\). Here \(\lambda=0.8343065114048661\).

At fixed \(p\), let \(A=p_x\cos\lambda+p_y\sin\lambda\), \(B=p_z\), \(R_c=\sqrt{A^2+B^2}\). For \(c>0\), feasible beta satisfies

\[
\frac{\rho^2+c^2-(a+b)^2}{2c}
\leq A\sin\beta+B\cos\beta
\leq\frac{\rho^2+c^2-(a-b)^2}{2c}.
\]

Handle \(c=0\) directly. A complete circle requires the lower bound to be at most \(-R_c\) and the upper bound to be at least \(R_c\).

### A second exact boundary

Because \(d_0\cdot n=0\), the wrist normal component \(h=U\cdot n\) is constant with \(t\). Projecting the outer shell into the circle plane gives radius \(s_c=\sqrt{s^2-h^2}\). In the displayed domain, whose inner constraint is inactive, a full circle requires

\[
\|U_\parallel+t d_0\|+t\leq s_c.
\]

Hence

\[
\boxed{t_{\rm circle}(r)
=\frac{s^2-k}{2(v+\sqrt{s^2-h^2})}
=\frac{r(1-\cos q_3)}
{(u_1+r u_2)\cdot d_0+\sqrt{(1+r)^2-((u_1+r u_2)\cdot n)^2}}.}
\]

Since \(s_c\leq s\), \(t_{\rm circle}\geq t_{S^2}\), with equality when \(h=0\). Here \(h\ne0\), yielding a nonempty intermediate region.

| \(r\) | Whole-sphere boundary \(t_{S^2}\) | Fixed-circle boundary \(t_{\rm circle}\) |
| --- | ---: | ---: |
| 0.68 | 0.163516386966 | 0.169560230195 |
| 0.98 | 0.197286741104 | 0.204428313250 |

Below the first boundary the whole sphere is feasible. Between the boundaries the fixed-lambda circle is full but the sphere is partial. Above the second, both are partial. At \(r=0.882,t=0.191\), for example, the sphere outer margin is approximately -0.00659041 while the section is full. Sphere area fraction is approximately 0.98084.

The consistency grid contains 2,328 intermediate-band points out of 105,651. These are analytical evaluations, not newly solved mechanisms or independent experimental observations.

## 5. Sphere area, circle arc length and winding differ

For \(\rho c>0\), define

\[
\ell=\frac{\rho^2+c^2-(a+b)^2}{2\rho c},\qquad
h=\frac{\rho^2+c^2-(a-b)^2}{2\rho c}.
\]

Clip both to \([-1,1]\), yielding \(\hat\ell,\hat h\). Uniform sphere area is uniform in polar cosine, so

\[
f_{S^2}=\tfrac12\max(0,\hat h-\hat\ell).
\]

The planar arm with identical lengths and target radius has uniform-heading fraction

\[
f_{\rm planar}=\frac{\max(0,\arccos\hat\ell-\arccos\hat h)}{\pi}.
\]

The fixed-lambda section uses the analogous arc formula with \(R_c\) replacing \(\rho\) in the scalar bounds. If \(\rho c=0\), the wrist radius is constant and membership is checked directly.

For the second recorded control:

| Quantity | Analytical value |
| --- | ---: |
| Whole-sphere area fraction | 0.811462858787 |
| This fixed-lambda circle's arc fraction | 0.734032146595 |
| Planar heading fraction at identical lengths and target radius | 0.714056122617 |
| This fixed-lambda circle's feasible arc | 4.612059998483 rad |

All four are compatible. They refer to different sets and measures. Zero net winding or a 4.61-radian trace is not a sphere-area estimate.

## 6. Review findings and next study

No defect was found in the plotted full-sphere formula: the algebra, branch, moving target and inactive inner constraint check out. The existing implementation already contains the shell oracle. This is an analytical explanation and visualization of that control, not a universal spatial theorem.

### Boundary-label edge case outside the displayed domain

The inspected positive_control.py point_completeness_oracle labels a query BOUNDARY whenever either margin is near zero, before checking the other margin. If BOUNDARY means the boundary of the full-pointing region, this is too broad.

With \(a=1,b=0.68,c=1,\rho=1.32\), the inner margin is zero but the outer margin is -0.64. The query is not on the full-pointing set boundary, because the outer constraint remains violated throughout a neighborhood. The code still sets complete=False; there is no false COMPLETE and no effect on the plotted controls.

The [recorded zero-solve probe](../research/evidence/parameter_space_checkpoint/oracle-boundary-label-probe.json) makes this domain-expansion question reproducible. It is separate from the two PA04 input/reporting defects and is not evidence against the correctness of the plotted region.

Before expanding the oracle domain, define the enum semantics. For a full-region boundary label, reject any margin below negative tolerance first; then classify an admissible near-zero margin as boundary; otherwise classify the strict interior. If the current enum deliberately means any algebraic constraint equality, document/rename that weaker meaning. This is a candidate P2 classification issue for reuse, not grounds to discard the current experiment.

### What a bounded direct study should test

Choose paired samples across both boundaries, including the intermediate band. Score separately:

- Agreement between returned trace coverage and the analytical fixed-circle interval.
- Winding stability under refinement.
- Numerical nominated-anchor correspondence.
- Any distinct claim of parent/output/component completeness.

Do not score a full section against the full-sphere boundary as though they were equivalent. The whole-sphere oracle can check direction feasibility and the special-family full-pointing label, but cannot itself validate numerical component identity, full returned-component coverage or parent reconstruction from leaves.

Angular geometry has not been normalized away: it was fixed by this architecture. An aligned, unrestricted terminal roll can lift pointing solutions to orientations only if it leaves the tool point invariant and rotates about the observed direction. Arbitrary 6R geometry is not thereby a subset of arbitrary 5R geometry.

## 7. Figure, reproducibility and provenance

Panels A and B show matching planar heading and structured spatial pointing
regions at \(r=0.68\). Panel C shows the moving-target slice with separate
full-sphere and full-section boundaries. Circles 1–2 retain the two original
controls. Diamonds T1–T6 mark the six completed direct-transect geometries
at their exact parameter coordinates.

Run the [standalone rendering script](../../scripts/render_parameter_space_bridge.py) from the repository:

    python scripts/render_parameter_space_bridge.py

The defaults are the [analytical values](../research/evidence/parameter_space_checkpoint/analytical_inputs.json),
[original h/4 pointing record](../research/evidence/parameter_space_checkpoint/pa04-h4-saved-pointing.json),
and [transect h/4 pointing record](../research/evidence/parameter_space_checkpoint/transect-h4-saved-pointing.json).
Use --evidence, --saved-controls, --saved-transect and --outdir to override
the paths. NumPy and Matplotlib generate the PNG, PDF and SVG exports and
the [figure data and provenance](../assets/parameter_space_bridge/planar_spatial_bridge.json).
The figure data bind each point to its group, source receipt hash and
recorded winding.

Regenerate the compact pointing input from the preserved confirmation receipts
with the existing audited positive-control renderer. This command opens saved
evidence and evaluates FK and the family oracle.

    PYTHONPATH=src python -B scripts/render_pa04_positive_control.py /tmp/pa04-check \
      --controls-output /tmp/pa04-h4-saved-pointing.json

![Analytical fixed-lambda arcs with saved positive h/4 pointing samples from the two controls.](../assets/parameter_space_bridge/fixed_lambda_trace_overlay.png)

The [overlay PDF](../assets/parameter_space_bridge/fixed_lambda_trace_overlay.pdf)
and [SVG](../assets/parameter_space_bridge/fixed_lambda_trace_overlay.svg)
use the same case numbers, ratios and colors as panel C. At each selected
geometry its own target stays fixed while tracing the circle. Green shows
pointwise feasible directions for the special family across admissible
assemblies. The colored dots are the 568 and 1,049 saved pointing samples.
Open rings mark the analytical equality endpoints in the second control.
Axis A is the unwrapped beta increment on the virtual U joint anchored
at the fixed tool point. The observed windings −1 and 0 describe the nominated
numerical rays. An unwrapped overshoot beyond \(2\pi\) adds no pointing directions.
The two source component identities remain unresolved and
reconstruction acceptance remains false.

### Saved transect and 3D pointing

![Two zooms of the analytical parameter slice paired with the six saved 3D pointing rays.](../assets/parameter_space_bridge/transect_slice_and_3d_pointing.png)

The [companion PDF](../assets/parameter_space_bridge/transect_slice_and_3d_pointing.pdf)
and [SVG](../assets/parameter_space_bridge/transect_slice_and_3d_pointing.svg)
magnify the same slice at the two fixed forearm ratios. Point IDs match
panel C and the 3D views. The solid line is the full-sphere equality and
the dashed line is the full fixed-λ circle equality. T2 (0.68, 0.1665)
and T5 (0.98, 0.2010) are in the amber band. Their saved span proxies
reach one full circle with winding −1, while the parent oracle classifies
the sphere as partial. T3 and T6 lie above the section boundary. Their
h/4 spans are about 5.692 and 5.728 rad, respectively, with zero winding.

Each 3D panel uses every saved pointing direction from the positive h/4
ray, with a shared unit scale and camera. The pale wireframe and dashed
great circle are guides. Winding is the recorded three-resolution result,
and the displayed span proxy is capped at 2π. The original 3D mechanism
and pointing views remain available in the [PA-04 closeout](../methods/parameter_atlas/PA_04_CLOSEOUT.md#figures-and-evidence-scope).
All six plotted traces retain unresolved source-component identity.

Regenerate the compact input from the checksummed saved run. The extractor
reads the existing receipts and summary.

    python -B scripts/export_parameter_space_transect.py \
      outputs/parameter_atlas/pa-direct-transect-20261211 \
      docs/research/evidence/parameter_space_checkpoint/transect-h4-saved-pointing.json

The [retained planar views](../methods/parameter_atlas/02B_STAGE2_RETAINED_VIEWS.md)
show the four normalized radii, the 2D slice and the square bipyramid. Their
dashed virtual ground is the physical target radius \(\rho\) from base to tool.
The analytical bridge uses \(x=\rho/L_1\), distinct from the perimeter-normalized
ground coordinate in those views.

The compact input retains only the source joint angles, recorded reference vectors, lambda, control ratios, target positions, saved analytical arc lengths and source identities needed for this figure. It records the hash of the preceding audit and the reviewed PA04 archive scope; it does not claim a remote Git branch was verified.

The script recomputes \(u_1,u_2,d_0\) using elementary rotations from \(q_0\), checks their agreement with the recorded vectors, and independently reconstructs the control target positions. It calculates each fixed-circle fraction from the shell inequality and compares its arc length with the saved analytical result. It does not simply copy the recorded arc fraction into the figure provenance.

Both analytic boundaries agree with direct inequality evaluations at every point in the 351-by-301 spatial grid. The export also checks the two sides and equality at \(r=0.68\) and \(r=0.98\), the active inner and outer equalities in panels A and B, and the intermediate point \((r,t)=(0.882,0.191)\). Its outer margins are approximately −0.00659041 for the sphere and +0.00623435 for the section. Those 105,651 arithmetic evaluations are neither additional continuation traces nor independent mechanisms. The rendering was visually inspected. It supplements the retained four-radii and square-bipyramid figures rather than reopening the earlier visualization search.

For evidence discipline, the dots identify already recorded controls; the fills are analytical predictions; the loop winding remains an experimental trace quantity; and component/reconstruction status remains unresolved. Keeping those four layers explicit is what makes this figure useful as a control for a later, less analytically tractable family.

## Sources inspected

These derivations were checked against the supplied source snapshot, not inferred from image appearance:

- [positive_control.py](../../src/grashof_workspace/spatial_experiments/l5_reconstruction/positive_control.py): axes, wrist shell and oracles.
- [spherical_chart.py](../../src/grashof_workspace/spatial_experiments/l5_reconstruction/spherical_chart.py): chart convention.
- The reviewed export's spatial_fourbar_solver/source_uuru.py: source/standalone coordinate relationship.
- [planar3r.py](../../src/grashof_workspace/planar3r.py): wrist annulus and exact radial intervals.
- [fourbar.py](../../src/grashof_workspace/fourbar.py): role ordering and designated input rotatability.
- The reviewed export's parameter_atlas/planar.py: normalization, contrast chart and affine arm path.
- The source audit known-family-pointing.json, identified by hash in the compact input: frozen control geometry and previously audited intervals.

External novelty or literature-priority claims are not made here; those belong in the project's separately verified literature synthesis.
