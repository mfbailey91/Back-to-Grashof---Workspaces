# Fixed-position parents and frozen leaves for Families B, C, and D

This note covers the nominated unrestricted 5R geometries in the Pointing Lab. The closure uses ideal rigid links, fixed link lengths, full periodic revolute angles, and no collision model. World axes are right-handed, angles are in radians, and link lengths use the common source length unit. The [fixed-position theory](FIXED_POSITION_KINEMATIC_DECOMPOSITION.md), [decomposition ladder](DECOMPOSITION_LADDER.md), and [component and coverage contract](MECHANISM_BEHAVIOR_AND_STITCHING.md) define the status vocabulary. Family A retains its established paths and evidence.

## Parent and slice

Write the source tool transform as $F(q)=(p(q),R(q))$, with $d(q)=R(q)e_x$. A virtual spherical joint at the fixed target $P$ supplies orientation $V\in SO(3)$ and fixes translation. Put $C=R_y(\pi/2)$, which maps $e_z$ to $e_x$. Parent closure is $p(q)=P$, $V=R(q)C$. Hence every physical configuration reaching $P$ has exactly one virtual **orientation**, though it can have several angular representations. The parent closure rank is six whenever the source position Jacobian has rank three. Differentiation in the three virtual orientation variables is onto the rotation constraints. The two-dimensional parent at regular points follows from $5+3-6=2$.

Use world $V=R_z(\lambda)R_y(\beta)R_z(\alpha)$. Fix $\lambda$, with signed periodic $\beta$ spanning the entire circle. The pointing map is $d=R_z(\lambda)R_y(\beta)e_z$. The section condition is $n_\lambda\cdot d=0$, $n_\lambda=R_z(\lambda)e_y$. For a source orientation on that plane, rotate $d$ by $R_z(-\lambda)$ and take $\beta=\operatorname{atan2}(d'_x,d'_z)$. The remaining rotation $R_y(-\beta)R_z(-\lambda)V$ fixes $e_z$, so it is exactly a rotation by $\alpha$ about $e_z$. The same inverse works at both poles, where each $\lambda$ gives a chart lift. Away from a pole, the two equivalent meridians use $\lambda$ and $\lambda+\pi$ with opposite signed $\beta$. Chart multiplicity is part of the cover. A regular rank-six frozen closure has one local degree of freedom in its seven coordinates.

The four-bar loop starts at the physical tool link, follows the virtual joint back to fixed ground, then follows the physical joint groups in their original order. The joint centers are $P,O,E,W$, with $O$ the real base attachment, $E$ the second physical joint group and $W$ the third. The directed joints are $(U_v,R_{phys},U_{phys},U_{phys})$ for B, $(U_v,U_{phys},U_{phys},R_{phys})$ for C, and $(U_v,S_{phys},R_{phys},R_{phys})$ for D. The parent replaces the first $U_v$ by $S_v$. Each child retains its fixed virtual ground $OP$. The other links retain the source lengths $a,b,c$. A zero ground length or zero terminal offset is declared as a pair of coincident attachment points.

## Exact mechanism maps

Every moving body uses its pose at the planted source witness to set its local coordinate frame. For a physical revolute, a coordinate difference rotates about the source axis at that witness in the directed transition. For orthogonal intersecting neighboring axes, the ordered product of the two corresponding rotations gives the physical $U$ transition. This follows by conjugating the second rotation with the first rotation at the witness. The two axes remain supported by their correct neighboring frames. A physical $S$ in D uses the full relative shoulder rotation. The internal SF4 chart is $R_x(s_1)R_y(s_2)R_z(s_3)$ while the supplied physical angles are $R_z(q_1)R_y(q_2)R_z(q_3)$. Both represent $SO(3)$. Lifting through a native Euler pole returns a representative of the shoulder orientation using the preceding angles as a gauge. Coincident spherical axes at an Euler pole can give multiple physical-angle representations of the same body configuration. The equality of task images is pointwise and makes no assertion of a globally single-valued physical-angle lift.

The virtual joint is traversed from tool to ground, so its relative change is $V_0V^T$. Its two directed rotation axes at the witness are $d_0$ and $n_\lambda$, in that order. The chart increments are $-\Delta\alpha$ and $-\Delta\beta$. In fact the product of these rotations is

$$
R_z(\lambda)R_y(\beta_0)R_z(\alpha_0-\alpha)R_y(-\beta)R_z(-\lambda)=V_0V^T.
$$

The first coordinate tracks the virtual spin. The second is the designated pointing coordinate. The phase samples preserve both outputs from the same pseudo-arclength solve. Geometry, joint frames, $P$, and $\lambda$ remain fixed throughout each trace.

Multiplying the directed physical group transitions and the reverse virtual transition yields identity in $SE(3)$ exactly when the source reaches $P$ with orientation $R(q)=VC^T$. This proves both directions of the source-to-child correspondence as a relation on configurations and compound orientation states. The fixed-parameter child pointing image equals the direct source pointing image intersected with the corresponding great circle, across all assemblies. Taking the union over $\lambda$ yields the parent pointing image, including poles and seams. This set relation does not count disconnected child components or determine the image of an individual component. At rank loss, the regular one-dimensional description can fail. A successful numerical physical return establishes a returned trace under the stated tolerances and a measured winding of its designated angle. The complete numerical reconstruction remains unmeasured.

## Independently checked measured controls

The implementation reuses the [SF4 body-local loop equations](../../src/grashof_workspace/spatial_fourbar_solver/constraints.py), an independent rigid-body joint-constraint audit, and the [bidirectional pseudo-arclength solver](../../src/grashof_workspace/spatial_fourbar_solver/continuation.py). It checks every lifted state against the [physical source FK](../../src/grashof_workspace/pointing_families/source.py). A [separate test](../../tests/test_pointing_families_leaves.py) evaluates all saved points with world-axis product-of-exponentials FK, tests both directions of the source/child map and verifies comparison with the fixed virtual chart. Rank and the analytic source constraint tangent are recorded. Numerical decomposition certificates remain `LOCAL_ONLY` for these measured traces. The physical regrouping is `EXACT_GLOBAL`. The existing SF4 standalone authority and historical reconstruction gates retain their prior scope.

| Control | Target $P$ | Independent all-assembly class | Measured result | Signed $\beta$ winding on displayed ray |
| --- | --- | --- | --- | --- |
| B full | $(0.8,0,0)$ | FULL | both rays physically returned | $-1$ |
| B partial | $(1.4,0,0)$ | PARTIAL | both rays reached step budget | — |
| C full | $(0.05,0,0)$ | FULL | both rays physically returned | $+1$ |
| C partial | $(1.99-56/113,7.5/113,0)$ | PARTIAL | both rays reached step budget | — |
| D full | $(1.2,0,0)$ | FULL | both rays physically returned | $-1$ |
| D partial | $(1.7,0,0)$ | PARTIAL | both rays reached step budget | — |

The [job ledger](../../results/pointing_families/leaves/ledger.json) records six attempted children, their geometry and output hashes, and both runtime and memory policy. Each ray allows 192 accepted steps. Each job allows 90 seconds and a 512 MiB process RSS ceiling with polling in the worker. B/full finished before the initial supervisor reported an unavailable RSS check. Its completed worker artifact was recovered verbatim and its RSS is unknown. The other five jobs completed under the worker RSS check. The solver uses its existing normalized closure tolerance $10^{-10}$, independent translation and angular residual tolerances $10^{-8}$, and normalized physical return tolerance $10^{-6}$. The source lift requires position error divided by the physical perimeter at most $10^{-9}$, unit direction error at most $10^{-9}$, and Frobenius rotation-matrix error at most $2\times10^{-9}$.

[Measured section comparisons](../../results/pointing_families/leaves/section_comparisons.json) compare poses on both rays against the independent direction predicate on the identical section. The angular grid has 360 bins and its proximity radius is $0.05$ rad. A saved sample rejected by the independent oracle is counted separately from an infeasible grid bin within the proximity radius of a saved sample. The latter can occur at a boundary. Sample classifications, missed bins and finite-set Hausdorff distances describe this grid and these rays. C/partial left 124 of 339 oracle-feasible bins outside the measured neighborhood. Its finite-set Hausdorff distance was 1.124 rad. All 2,028 saved ray samples agreed with their exact direction check, including the incomplete traces. The analytical oracles and their all-assembly coverage remain logically separate.

## Reproduction

From the repository root, use the installed Python project and Node. Create a new output directory for fresh confirmation of these six controls.

```sh
python scripts/export_pointing_family_leaves.py --out /tmp/pointing-leaf-verification
node docs/paper/interactive/pointing_lab/check_families_leaves.cjs /tmp/pointing-leaf-verification
python -m pytest tests/test_pointing_families_leaves.py
```

The exporter writes all source and SF4 coordinates for both rays and a browser bundle of selected saved poses. The metrics script compares the checked-in lab bundle and matching saved traces. With no directory argument, the metrics script checks the committed evidence. The preservation of a closed-mechanism numerical certificate and the all-assembly mathematical relation are separate lines in [the generation source](../../scripts/export_pointing_family_leaves.py).
