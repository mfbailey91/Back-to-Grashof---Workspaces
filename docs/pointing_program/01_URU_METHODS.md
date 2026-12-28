# 01 · How URU reached the Pointing Lab

**Research record and reproducible methods · 15 December 2026**

Read paths against `c48dfd9ef38c2e7bb345f313b107a472b17e2d2a` on `codex/pointing-six-families`. Python module paths are relative to `src/grashof_workspace/`. The lab directory is `docs/paper/interactive/pointing_lab/`.

**The shortest route through the result** is to open `v2.html`, choose A, set lengths to 1, 0.8, 0.3 and place the tool at (0.3, 0, 0). Turn the section plane from 0° to 90°. The feasible arc grows from 282.115° to 360°. The pointing sphere retains the same missing cap throughout. The arm, target and underlying capability stayed fixed. Only the question we asked of the sphere changed.

That experiment explains why we needed two independent lines of work. Geometry gives an exact answer about **which directions have at least one assembly**. Following a closed mechanism tells us **what one particular motion does**. The lab puts those answers side by side. A successful numerical return, a continuous path from a specified start, and reachability across all assemblies each require different evidence.

## 1. Where the construction came from

The planar 3R experiment supplied the useful starting question. Pin the tool point and let the terminal link turn. The base-to-tool segment is now virtual ground. The first two links reach a wrist annulus, so every terminal heading exists exactly when the wrist circle fits inside that annulus. In a four-bar traversal from ground through the terminal link, the roles are \((\rho,c,b,a)\) for ground, input, coupler and output. A test on the sorted lengths forgets which link has to turn against which ground. For example, ordered \((a,b,c,\rho)=(3,2,1,3)\) and \((1,2,3,3)\) have the same sorted Grashof class. Only the first allows every terminal heading.

Three earlier experiments changed how we approached the spatial problem.

| Experiment | Observation | Change in method |
|---|---|---|
| Early spherical reductions and selected curves | A regular 5R position constraint leaves a surface. A finite collection of smooth 1D curves cannot by itself establish coverage of that surface. | Preserve the original fixed-position problem and specify the output map before reducing anything. |
| V05 4R example | Its tool point lay on the last axis and its observed direction was parallel to that axis. Both the last translational Jacobian column and the last direction derivative vanished. A moving mechanism could have a stationary pointing image. | Retain pure roll as a negative control. Measure output motion and joint participation explicitly. |
| V06 fixed-axis UUUR proposal | Its lifted configurations retained tool position, but left the nominated scalar level and failed the directed source-to-child comparison. | Separate a selected level of a task function from the natural motion of a particular frozen mechanism. Test the mapping both ways. |

The next move was to choose an architecture with an independently calculable answer. That made it possible to tell a physical gap from a numerical one.

**History.** `docs/research/PROGRESSION_TO_PARAMETER_SPACE.md`, sections 2–9, `docs/archive/audits/V05_AUDIT_CORRECTIONS.md`, and `docs/reference/DECISIONS.md`, ADR-047 and ADR-049. The research history reflects earlier checkpoints. The current PA accounting is in `docs/methods/parameter_atlas/PA_CURRENT_CHECKPOINT.md`.

## 2. The physical arm, the fixed-position parent and the one-dimensional leaf

Family A uses five unlimited revolute joints. A universal joint here means two successive orthogonal axes through one center. The ordered home axes are \(z,y\) at the shoulder, \(y\) at \(a e_x\), and \(z,y\) at the wrist \((a+b)e_x\). The home tool points along \(+x\) at offset \(c\) from the wrist. Assume \(a,b>0,\ c\ge0\), rigid bodies and no collisions. Use the same length unit throughout and radians in computations.

With \(e_x=(1,0,0)^T\), define

\[
B=R_z(q_1)R_y(q_2+q_3),\quad
E=aR_z(q_1)R_y(q_2)e_x,\qquad W=E+bBe_x,
\]
\[
d=BR_z(q_4)R_y(q_5)e_x,\qquad P=W+cd.
\]

The physical chain is **URU**. The point \(p\) defines the source set \(F_p=\{q:P(q)=p\}\), and its pointing image is \(D(p)=\{d(q):q\in F_p\}\). A position is reachable when \(D(p)\ne\varnothing\). It has full pointing when \(D(p)=S^2\), with configurations allowed to depend on direction.

Adding a virtual spherical joint at \(p\) records the fixed position with free orientation. **SURU** has regular mobility \(3+2+1+2-6=2\), consistent with \(5-\mathrm{rank}\,J_P=2\) at translational rank three. Freeze one legitimate virtual coordinate to get **UURU** with \(2+2+1+2-6=1\) at full closure rank. The count alone cannot establish rank, connectivity or the size of the output image.

For the saved world-chart examples the tool frame assigns its **local** \(e_z\) to the physical pointing direction. Its **world home** value is \(e_x\). The orientation and pointing equations are

\[
R_v=R_z(\lambda)R_y(\beta)R_z(\alpha),\quad
d=R_v e_z=(\cos\lambda\sin\beta,\ \sin\lambda\sin\beta,\ \cos\beta).
\]

Hold \(\lambda\), ground and attachment frames fixed during continuation. In source variables \(x=(\alpha,\beta,q_1,\ldots,q_5)\) the six residuals are the position error and rotation vector of \(R_v^T R_{\rm tool}\). The physical lift reads the last five entries. In the standalone reversed loop, the order is virtual U, wrist U, elbow R, shoulder U. For witness \(x_0\) and the seven directed increments \(z_0,\ldots,z_6\) the version-2 adapter applies

\[
x=x_0+(z_1,z_0,-z_6,-z_5,-z_4,-z_3,-z_2).
\]

Thus axis A measures the increment in \(\beta\). A chart azimuth is a choice of plane. An actuator limit belongs on a physical coordinate after this mapping. The fixed plane remains meaningful as the trajectory passes a pole even though ordinary spherical azimuth there is undefined.

**Implementation.** `spatial_experiments/l5_reconstruction/{positive_control,spherical_chart,uuru_leaf}.py`, `spatial_fourbar_solver/source_uuru.py`, `lift_fixed_lambda_coordinates` and `fixed_lambda_extrinsic_zyz_v2`. For other chart bases recompute the map in the declared frame. The world formula above assumes the identity basis and reference.

## 3. Why the unrestricted result is analytical

Let \(m=|a-b|\), \(M=a+b\), \(\rho=\|p\|\). For a prescribed unit direction the wrist must be \(w=p-cd\). Shoulder yaw sweeps the planar two-link annulus around the vertical axis, filling the entire closed shell \(m\le\|w\|\le M\).

A constructive check of sufficiency uses \(H=\mathrm{hypot}(w_x,w_y)\) and

\[
q_1=\mathrm{atan2}(w_y,w_x),\qquad
\cos q_3=\frac{\|w\|^2-a^2-b^2}{2ab},
\]
\[
q_2=\mathrm{atan2}(-w_z,H)-\mathrm{atan2}(b\sin q_3,a+b\cos q_3).
\]

Either elbow sign can furnish a witness. In the resulting proximal frame write \(v=B^Td\). Then \(q_4=\mathrm{atan2}(v_y,v_x)\), \(q_5=\mathrm{atan2}(-v_z,\mathrm{hypot}(v_x,v_y))\) point the tool as requested. On the vertical axis choose a free shoulder yaw. At an equal-link fold to the origin choose \(q_3=\pi\) and a free shoulder pitch. At a wrist pole choose a free \(q_4\). These choices justify existence. They also explain why one displayed witness is insufficient for a future joint-limit rejection.

Consequently the full directional problem is exactly a shell test. As \(d\) varies over \(S^2\), the wrist radii span \([|\rho-c|,\rho+c]\). Intersection with \([m,M]\) gives **any pointing**, and containment gives **full pointing**. Inverting those tests gives two radial sets

\[
\mathcal R_{\rm any}=[\max(0,m-c,c-M),M+c],
\]
\[
\mathcal R_{\rm full}=[0,M-c]\cap
\big([0,c-m]\cup[c+m,\infty)\big).
\]

Discard reversed intervals, retain singletons, and merge overlaps before computing solid volume \(\frac{4\pi}{3}\sum_i(r_{i,+}^3-r_{i,-}^3)\). Rotating a singleton radius produces a sphere or the origin, both of volume zero. Singular contact counts as closed feasibility. Strict interior, clearance and the historical `COMPLETE` enum have separate meanings.

For \(\rho c>0\), writing \(s=\hat p\cdot d\) gives the exact permissible belt

\[
L=\frac{\rho^2+c^2-M^2}{2\rho c}\le s\le
U=\frac{\rho^2+c^2-m^2}{2\rho c}.
\]

Intersect \([L,U]\) with \([-1,1]\) before classifying emptiness or contact. The area fraction is half the surviving interval length because the sphere's area element is uniform in polar cosine. For \(\rho c=0\) all directions have the same wrist radius. Test it directly. Neither a numerical inverse-kinematics search nor directional sampling is required to classify an ideal A query. Generating the displayed pose does use constructive inverse kinematics.

**Boundary caution.** `positive_control.py::point_completeness_oracle` reserves a tolerance band for `BOUNDARY` and tests either equality before rejecting the other constraint. For \(a=1,b=0.68,c=1,\rho=1.32\), inner equality accompanies an outer violation of 0.64. This point is outside the full set. Preserve the old receipt and use both inequalities for new closed-membership decisions. See `docs/research/evidence/parameter_space_checkpoint/oracle-boundary-label-probe.json`.

## 4. Three parameter spaces that answer different questions

### The ordered length atlas

Set \(T=a+b+c+\rho\), \(x=(a,b,c,\rho)/T\). The four normalized radii depict one ordered query. Their sum is one and assemblability requires \(\max x_i\le 1/2\). Define

\[
u=(a+b-c-\rho)/T,\quad v=(a-b+c-\rho)/T,\quad w=(a-b-c+\rho)/T.
\]

The six vertices of the closed assemblable domain are the pairwise half-sums of the four coordinate unit vectors. They become the six signed coordinate axes in contrast space, so the square bipyramid is \(|u|+|v|+|w|\le1\). The full region satisfies \(u\ge0,\ vw\le0\), since \(T^2vw=(a-b)^2-(c-\rho)^2\). This explains exactly why the planar and structured spatial task colors coincide. The physical motion and area measures can differ.

For a fixed arm, let \(A=a+b+c\) and \(\eta=\rho/(A+\rho)\). Then

\[
x=(1-\eta)(a,b,c,0)/A+\eta(0,0,0,1).
\]

That straight line is the workspace query. `pointing_math.js::workspaceIntervals` takes decimal lengths into integer arithmetic, intersects the line with assembly and task planes, sorts rational breakpoints, tests both knots and open intervals, and maps back with \(\rho=A\eta/(1-\eta)\). This avoids losing a narrow gap or isolated member to a coarse position sweep. The separate radius formula in `radialIntervals` supplies a cross-check.

### The source-generated design slice

Here the experiment holds \(q_0=(0.4,-0.6,1.25,0.45,-0.35)\) fixed and varies \(r=b/a,\ t=c/a\). Every geometry gets its own target from FK. In units of \(a\), let \(U_0=u_1+r u_2\) for the two unit link directions at that witness, so \(p/a=U_0+t d_0\). This choice gives each numerical run a known starting assembly. In the actual lab's fixed-target design experiment, editing arm lengths instead preserves \(p\).

For the witness plane \(\lambda=0.8343065114048661\), take \(n=(-\sin\lambda,\cos\lambda,0)\). Let \(s_0=1+r,\ k=\|U_0\|^2,\ j=U_0\cdot d_0,\ h=U_0\cdot n\). On \(0.5\le r\le1.2,\ t\ge0\) the inner margin stays positive because \(\|U_0+t d_0\|-t\ge j>|1-r|\), verifiable at the two endpoints and the kink \(r=1\). Solving the outer tangency gives

\[
t_{\rm sphere}=\frac{s_0^2-k}{2(s_0+j)},\qquad
t_{\rm circle}=\frac{s_0^2-k}{2(\sqrt{s_0^2-h^2}+j)}.
\]

The first follows by squaring \(\|U_0+t d_0\|=s_0-t\) on the nonnegative branch. The second follows by projecting into the plane of the section, where the shell has outer radius \(\sqrt{s_0^2-h^2}\). The section is easier to fill when its plane misses the worst direction. The thin gap between these curves was a prediction we could deliberately test.

### The spatial mechanism descriptor

The two ratios do not determine an arbitrary spatial UURU mechanism. The experiment keeps the complete directed attachment geometry and source witness. The 67-entry retrieval vector separately encodes four relative transforms (12 normalized translations and 36 matrix entries), three tool-direction entries and eight angle sine/cosine pairs. The mean positive attachment separation sets scale. Angular order, role, chart, ground and output conventions determine which records can be compared. The chart selection maximizes \(|\sin\beta|\) subject to a 0.05 margin. The planned bank had 24 ratio pairs with four queries each, grouped by parent into 12 training, six calibration and six final-test groups. The initial pilot used eight development witnesses. The 96 entries describe planned queries. Only the analyzed subset has numerical evidence.

**Read with** `docs/theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md`, `docs/assets/parameter_space_bridge/planar_spatial_bridge.pdf` and `docs/methods/parameter_atlas/03A_UURU_DESCRIPTOR_CONTRACT.md`.

## 5. What the numerical work actually tested

### First, could a union of source curves recover a known image?

R3A used \(a=1,b=0.8,c=0.2\) m at nominal radii \(1.00,0.45,0.35,1.55,1.65\) m. P1, P2 and P4 are full. P3 and P5 miss directions at different shell boundaries. The program compared four objects.

1. **Analytical reference.** The shell says whether each request is feasible.
2. **Direct numerical reference.** On subdivided icosahedral direction grids, solve the five physical angles by nonlinear least squares. The residual contains normalized position error, \(d(q)\times d_*\) and \(1-d(q)\cdot d_*\). The last term rejects the antipode, which also has zero cross product. Starts include a common probe seed, a Sobol bank distributed over joint space, and solved neighbors where enabled. Recheck FK position, angular error and the positive dot product. A finite search miss remains a budgeted miss.
3. **Source control.** At each nonzero target, slice the original chain by \(h(d)=\hat p\cdot d=\gamma\). Together with the three position equations this generically leaves a 1D curve in five physical angles. Project candidate seeds onto the constrained problem, continue the curves, then map their directions into spherical cells. The scalar \(\gamma\) is called `c` in the historical `h=c` records and is unrelated to terminal length. Analytical feasibility of a latitude does not establish that it was numerically covered.
4. **Natural leaves.** Freeze a legitimate virtual coordinate, vary it across children, and test coverage in the source and output. Each child has a fixed geometry. Overlapping charts and all relevant branches must account for the required parent domain before claiming reconstruction.

H12 corrected a comparison artifact. Paint the **same raw samples** separately on the fine and coarse grids. Within each grid compare strict cell centers, excluding ambiguous boundary cells consistently. Hausdorff distance measures the largest nearest-neighbor angular miss in either direction. Refinement uses the maximum absolute change among applicable missed-coverage, false-positive and normalized Hausdorff metrics. This removes the artificial offset from comparing unrelated fine and coarse cell centers. The five direct comparisons passed on the declared grids.

H13H then showed a genuine unresolved problem. With 48, 96 and 192 steps per ray, the corrected P1/P4/P5 study still ended with 3, 1 and 3 unresolved intervals respectively at 192. P5 retained seven required raster failures. In one recorded failure the apparent closing chord joined an unfinished ray to the seed. Filling that chord would invent coverage. An independent refinement change of about **0.52294 against a 0.02 limit** also failed. `STITCHING_CONTROL_BLOCKED` and `accepted_reconstruction=false` remain the dispositions. This is a failure of the attempted numerical recovery of a known set. It leaves the shell derivation intact.

**Audit trail.** `configs/l5_positive_control_v1.json`, `spatial_experiments/l5_reconstruction/{direct_truth,source_control,sphere_grid,comparison}.py`, `docs/methods/R3A_H12_DIRECT_COMPARISON_METRIC_REPAIR.md`, `R3A_H13H_DOCUMENTED_STOP.md` and the review-corrected H13H raster and convergence receipts in the same folder.

### Next, what happens if we solve one frozen four-bar carefully?

R3C preserved source geometry and role maps. The spatial four-bar solver (SF4) then treated the exported leaf as a standalone mechanism. The parameter-atlas studies (PA) could assess selected returns without assuming the earlier reconstruction had worked.

1. **Close the loop.** Multiply directed body-local transforms once around the loop. If the product has translation \(t_L\) and rotation \(R_L\), the six residuals are \(F(z)=(t_L/L_{\rm ref},\log(R_L)^\vee)\). The rotation vector measures deviation from identity. The length scale avoids mixing raw lengths with radians. A separate representation checks three free body poses, joint-center coincidence, axis constraints and quaternion norms.
2. **Follow the tangent.** At rank six the \(6\times7\) Jacobian has a one-dimensional nullspace. Choose its unit vector \(\tau\) by singular value decomposition and align its sign with the previous step. Trace both signed rays. A physical angle can reverse at a fold, so use distance along the branch as the local parameter.
3. **Predict and correct.** Predict \(z_p=z_k+\Delta s\,\tau_k\). Newton solve \(F(z)=0,\ \tau_k^T\Delta(z,z_p)=0\) with wrapped local differences for periodic coordinates. The extra equation picks the plane through the prediction perpendicular to the tangent. It prevents the corrector drifting arbitrarily along the solution curve. Keep an unwrapped lift for measuring turns. Reduce rejected steps and grow after easy steps. Record singularity, budget and audit failures explicitly.
4. **Localize the return.** After leaving the seed neighborhood and accumulating enough arclength, bracket a crossing of the plane normal to the seed tangent. Solve that crossing together with closure. Require compatibility of the tangent, body translations, body rotations, internal U-cross rotations, joint domains and independent body audit. Returning to one angle is insufficient.
5. **Measure the motion.** On a qualified return, divide net unwrapped A displacement by \(2\pi\) for signed winding. Compare the same observable under step refinement. Also save the extrema and entire sequence. A zero-turn cycle can sweep out and retrace most of a circle. Map each retained sample to the source and check FK at the requested point and direction.

The PA schedule reads `configs/sf4/solver_v1.json`. Initial and maximum step are 0.04 and 0.10, with up to 512 steps per ray. Refinement divides both step sizes by 2 then 4 relative to baseline and multiplies the step budget by the divisor. The minimum step is \(10^{-5}\). Baseline limits include 25 Newton iterations, 0.5 rad tangent rotation, 1.5 minimum return arclength, 0.99 minimum absolute tangent dot, \(10^{-6}\) maximum normalized physical distance, \(10^{-8}\) section and independent audit tolerances, and \(10^{-10}\) fast closure tolerance. These are numerical acceptance settings. Certification would need stronger enclosure evidence.

**Why the return test mattered.** On one early coarse trace the first apparent return had fast residual \(7.79\times10^{-9}\). It passed the section test but failed closure, so the run went around again and reported two turns. In the other control both fine rays missed acceptable returns and exhausted their budgets. Localizing until both criteria held repaired four saved brackets. Fresh runs supplied the later winding evidence. Historical failures remain recorded.

**Implementation.** `spatial_fourbar_solver/{constraints,continuation,behavior}.py`, `spatial_experiments/branch_continuation.py` and `parameter_atlas/{uuru,uuru_reference,uuru_confirmation}.py`. See `docs/methods/parameter_atlas/PA_03B_REFERENCE_REPLAY_RECEIPT.md` and `PA_03B_CONFIRMED_CONTROLS.md`.

## 6. What the measurements said

Six fresh jobs covered two witnesses at three resolutions. Both rays returned in every job and 5,694 stored samples passed source-output checks. The lab replays the two positive fine rays only.

| Source ratios \((r,t)\) | A winding at all three resolutions | Positive fine samples | Unwrapped span | Analytical section |
|---|---:|---:|---:|---:|
| 0.68, 0.14 | −1 | 568 | 6.283661 rad | \(2\pi\) |
| 0.98, 0.24 | 0 | 1,049 | 4.611927 rad | 4.612060 rad |

The first span includes an overshoot. Count directions modulo \(2\pi\) only once. The second analytical circle fraction is 73.40%, its sphere area fraction is 81.15%, and the same lengths and target radius in the plane give 71.41% heading coverage. One percentage cannot substitute for another.

**Did a nearby solved mechanism save work?** PA-04 transferred a donor offset, corrected it on the target, traced a candidate cycle, then checked whether it encountered the nominated seed. The first target required direct fallback and took 8.14 s assisted against 4.43 s direct. The second encountered the anchor between samples 74 and 75 and took 7.55 s against 7.43 s. The target already had an FK witness. Transport saved no measured time in these two pairs. This comparison concerns numerical continuation, a different workload from evaluating the closed-form predicate.

**Did the predicted gap between sphere and section appear?** The six-parent experiment used 18 direct jobs without retries. For each positive ray the unwrapped extrema define a span proxy, wrapped around the seam and capped at one turn. The comparison measures symmetric-difference arc length, i.e. missing plus excess length. It checks where the span lies as well as its width.

| ID | \(r\) | \(t\) | Sphere | Analytical section, rad | Fine span proxy, rad | A winding |
|---|---:|---:|---|---:|---:|---:|
| T1 | 0.68 | 0.1600 | Full | \(2\pi\) | \(2\pi\) | −1 |
| T2 | 0.68 | 0.1665 | Partial | \(2\pi\) | \(2\pi\) | −1 |
| T3 | 0.68 | 0.1730 | Partial | 5.691752 | 5.691627 | 0 |
| T4 | 0.98 | 0.1940 | Full | \(2\pi\) | \(2\pi\) | −1 |
| T5 | 0.98 | 0.2010 | Partial | \(2\pi\) | \(2\pi\) | −1 |
| T6 | 0.98 | 0.2080 | Partial | 5.728531 | 5.728064 | 0 |

T2 and T5 are the decisive controls. They lie between thresholds 0.163516 and 0.169560 at \(r=0.68\), and 0.197287 and 0.204428 at \(r=0.98\). The designated axis turned fully even though the sphere missed directions. The largest fine discrepancy was 0.0004674 rad rounded up and the largest refinement change was below 0.001545 rad. Both met the 0.02 rad reporting tolerance. This angle tolerance is distinct from the dimensionless H13H refinement threshold. Span agreement on these rays leaves source-component identity unresolved.

**Records.** `docs/methods/parameter_atlas/PA_04_RECIPROCAL_RECEIPT.md` and `PA_CURRENT_CHECKPOINT.md`, `docs/research/evidence/parameter_space_checkpoint/transect-h4-saved-pointing.json` and `docs/assets/parameter_space_bridge/transect_slice_and_3d_pointing.pdf`. The earlier direct-transect proposal describes the design before execution. The later checkpoint totals **40 PA charges** across 12 historical, six confirmation, four reciprocal and 18 direct jobs. Other families have separate ledgers.

## 7. From equations to the lab

The analytical display and the replay take different routes to the screen.

- **Live section.** For \(K=p_x\cos\lambda+p_y\sin\lambda,\ R=\mathrm{hypot}(K,p_z)\) and \(H=-p_x\sin\lambda+p_y\cos\lambda\), the extreme wrist radii are \(r_\pm=\mathrm{hypot}(R\pm c,H)\). For a shell boundary \(b_*\), solve
  \[
  \sin^2((\beta-\beta_0)/2)=
  \frac{(b_*-r_-)(b_*+r_-)}{4cR},\qquad \beta_0=\mathrm{atan2}(K,p_z).
  \]
  Here \(\beta_0\) denotes the closest phase, independent of the saved witness phase. `pointing_math.js::circleCoverage` normalizes lengths, intersects both shell boundaries, wraps and sorts the roots, tests the intervals between them, and retains isolated contacts. Constant radius, including \(cR=0\), receives a direct test. Scale-aware comparisons use 64 binary64 epsilons. A directed turn covers 0 to \(2\pi\), so passing a pole does not flip the selected plane.
- **Pose and annotation.** The analytical solver constructs a witness, verifies it by FK and passes the moving frames to `articulated_robot.js`. The V2 fallback in `v2_pose.js` can show a feasible reference heading or a nearby reachable point. Keep the request and reference visibly distinct. Successive independently constructed poses need not form a continuous motion.
- **Measured replay.** `export_replay.py` rechecks the archived confirmation receipts, mapping and FK, then writes `replay_data.js`. The viewer selects recorded samples by trace progress. Time on the slider carries no physical velocity claim.
- **Workspace solids.** The ten-arm gallery in `workspace_atlas/index.html` compares analytical boundary radii with a Cartesian sampling route. The offline exports use level-4 icospheres with inward-facing cavity boundaries for the analytical sets, and Lewiner marching cubes on occupancy grids for the sampled solids. Keep point and surface members independently of solid occupancy. Across ten \(81^3\) grids all 5,314,410 sampled membership labels matched the shell. Yet case 08 volume errors at \(41^3,81^3,161^3\) were −45.0%, +15.36%, −3.58%. Exact sample labels still yield approximate surfaces. Case 09 is the origin and a radius-1.5 sphere, with zero full-pointing volume. See `MESH_ROBOT_RECEIPT.md` and `workspace_atlas/MESH_EXPORTS.md` in the lab.

### Check the opening example by hand

For \(a=1,b=0.8,c=0.3\), the wrist shell is \([0.2,1.8]\), the reachable radius is \([0,2.1]\), and full pointing occurs on \([0,0.1]\cup[0.5,1.5]\). At \(p=(0.3,0,0)\), \((u,v,w)=(1/2,1/12,1/12)\). The atlas marks this point reachable with partial pointing. Since \(\|p-cd\|^2=0.18(1-d_x)\), the allowed directions satisfy \(d_x\le7/9\). The available area fraction is \(8/9\).

| Observation | Prediction from the same physical query |
|---|---|
| Request \(+x\) | \(w=0\) falls inside the inner hole. |
| Select \(\lambda=0\) | \(d_x=\sin\beta\) excludes an interval of width \(2\arccos(7/9)\). The available arc is 4.923838 rad. |
| Select \(\lambda=\pi/2\) | \(d_x=0\) throughout the circle. The wrist radius stays at \(\sqrt{0.18}\). Every phase works. |
| Request \(+y\) | \(w=(0.3,-0.3,0)\). One physical witness in radians is \((-0.785398,-0.880979,2.720151,1.311596,0.750213)\), rounded for display. |

This particular gap comes from the **inner** shell. T2 and T5 exercise the **outer** shell. Keep both types of counterexample when porting the workflow.

## 8. Reproduce the record and carry it forward

Run from the pinned six-family tree with its Python project dependencies and Node on PATH. The following checks write temporary outputs only. No browser, worker or archive is required for this first block.

```sh
set -eu
lab=docs/paper/interactive/pointing_lab
out=$(mktemp -d)
node "$lab/check_workspace.cjs"
node "$lab/check_v2_pose.cjs"
node "$lab/check_math.cjs" "$out/math-poses.json"
PYTHONPATH=src python -B "$lab/check_source_fk.py" "$out/math-poses.json"
PYTHONPATH=src python -B -m pytest -o addopts='' -q -p no:cacheprovider \
  tests/test_parameter_atlas_planar.py tests/test_planar3r.py \
  tests/test_l5_pointing_oracle.py tests/test_l5_positive_control_geometry.py
```

The second block assumes `pa` points to the repository root holding the original ignored `outputs/parameter_atlas/pa-overnight-20261209/confirmation/` and `outputs/parameter_atlas/pa-direct-transect-20261211/` directories and matching solver config. An ordinary Git checkout lacks those receipts. Keep the code pinned to the six-family tree while reading those older data.

```sh
here="$PWD"
pa=$(git worktree list --porcelain | awk '
  /^worktree / {root=substr($0,10)}
  $0=="branch refs/heads/codex/pa-overnight-20261209" {print root}')
test -d "$pa/outputs/parameter_atlas/pa-overnight-20261209/confirmation"
(cd "$pa" && PYTHONPATH="$here/src" python -B "$here/$lab/export_replay.py" \
  "$out/replay_data.js")
cmp "$out/replay_data.js" "$lab/replay_data.js"
PYTHONPATH=src python -B scripts/export_parameter_space_transect.py \
  "$pa/outputs/parameter_atlas/pa-direct-transect-20261211" "$out/saved.json"
cmp "$out/saved.json" docs/research/evidence/parameter_space_checkpoint/transect-h4-saved-pointing.json
```

**Checks performed for this record.** Ten frozen workspaces, V2 pose references, 14 section controls, 80 property cases and 55 Python tests passed. All 3,984 analytical poses passed production FK with maximum position discrepancy \(1.09\times10^{-15}\) in common length units. Re-exporting 1,617 saved samples and the six-parent transect from the archived PA worktree reproduced both tracked artifacts byte for byte. No new research solves, browser captures or mesh campaigns were used for this check. The mesh statistics above come from the historical integration receipt.

**Numerical hardening.** Work 01A repairs the nearby-target and binary64-contact decisions, makes derived-angle uncertainty explicit, aligns the physical and analytical Lab views, adds a strict v2 evidence schema and restores both archive-present and archive-absent reproduction. Read the fresh [Work 01A receipt](../../results/pointing_program/01a_uru_hardening/2026-12-16_work01a/RECEIPT.md), [case table](../../results/pointing_program/01a_uru_hardening/2026-12-16_work01a/CASE_TABLE.md) and [gate ledger](../../results/pointing_program/01a_uru_hardening/2026-12-16_work01a/gates.tsv). The original Work 01 evidence remains unchanged.

### Codex handoff for part 1

1. In a branch containing the pinned lab, link this record from the methods index and Family A guide. Add a single worked-example entry point using the existing lab controls. Keep measured evidence read-only.
2. Turn the opening example into a cross-panel regression. Hold the arm and target fixed while changing the plane. Assert the analytical intervals, \(8/9\) sphere fraction, two circle statuses, infeasible original request, separately identified fallback and a feasible FK witness. Add T2 and T5 as outer-boundary regression data using the tracked JSON.
3. Test against a missing archive by disabling regeneration while preserving analytical checks and saved playback. Never launch a fresh research campaign as recovery. Record the commit, commands and outcome in a new receipt.
4. Keep the reconstruction investigation separate. The next useful diagnostic is to identify which fine and coarse source cells drive the 0.52294 change, separate latitude gaps from missing motion along a latitude, and compare against analytically generated complete latitudes at the same offsets. Treat that comparison as a diagnostic control, never as measured source coverage. Preserve the stopped H13H evidence.

**Exit condition.** A reader can go from physical angles to the normalized query, exact direction set, numerical measurement and visible lab state, reproduce each available check, and identify which statement still lacks a source-component or coverage proof. The release of these methods does not advance the reconstruction gate.
