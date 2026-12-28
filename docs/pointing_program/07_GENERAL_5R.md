# 07 · Keep all five revolutes

**Question.** How far can the parameter-space method travel once a physical U joint is split into offset axes? Start with exactly the same URU arm as the Lab. Change only the representation, establish equality, then introduce one dimensioned separation. The first offset admits an analytical answer and a clean test of when the radial atlas loses information.

**Status.** The URU source, generic numerical surface machinery and historical tests exist. The offset formulas below are derivations for review. The short forward check at the end was run. The proposed atlas, validated solver and general offset campaign remain to be built. No priority claim is attached to these formulas.

## 7.1 Count the loop before choosing a method

At a regular point of a spatial single loop with six independent closure equations, mobility is the sum of joint freedoms minus six. Count ground in the link count and count each compound joint once.

| Closed chain | Joints / links | Generic mobility | Meaning |
|---|---:|---:|---|
| $S_v+U+R+U$ | 4 | $3+2+1+2-6=2$ | Family A fixed-position parent |
| $S_v+R+R+R+U$ | 5 | $3+3+2-6=2$ | Split shoulder, wrist pair kept |
| $S_v+5R$ | 6 | $3+5-6=2$ | Fully expanded 5R parent |
| $S_v+4R$ | 5 | $3+4-6=1$ | A genuine one-DOF five-bar obtained by fixing one physical angle |
| $U_v+5R$ | 6 | $2+5-6=1$ | Fix one virtual chart coordinate where admissible |
| $U_v+U+R+U$ | 4 | $2+2+1+2-6=1$ | Existing UURU leaf in its declared chart |

So a single spherical joint in a five-bar can indeed leave one degree of freedom. With four physical revolutes it is one slice of the desired problem. Vary the frozen angle and collect the slices to recover the 5R question. With a pair of physical axes regrouped into a U the five-bar already has two degrees of freedom.

Directly, $F_p=\{q\in Q:p(q)=p\}$ has dimension two at rank-three points of the position map. Its image $D_p=\{R(q)e:q\in F_p\}$ can still collapse to curves or points. At a singularity Jacobian nullity measures instantaneous freedom. An actual local dimension claim needs additional analysis. Redrawing the same URU with five R symbols leaves its physical degrees of freedom and design parameters unchanged. Offsetting or tilting a joint adds design variables.

## 7.2 A five-bar decomposition that avoids virtual Euler angles

Pick a physical joint $j$ and freeze $q_j=t$. Fuse its adjacent links at that angle and close the remaining four revolutes with $S_v$. For every admissible $t$ retain all source branches, including zero-dimensional contacts and singular sets. Then

$$
D_p=\bigcup_{t\in Q_j}\{R(q)e:p(q)=p,\ q_j=t,\ q\in Q\}.
$$

Both inclusions follow by retaining or restoring that one joint value. This works for offset axes and for bounded joints if the slice inherits the true admissible domain. It establishes the continuous union identity. Computing a few loops leaves the unsampled parameter intervals unresolved.

**First choice for URU is the elbow $q_3$.** It gives an unusually sharp reference for the new solver. Set $L=|a-b|$, $H=a+b$, $P=\|p\|$ and $c\ge0$ for the final axial length. With the wrist center $w=p-cd$,

$$
s(t)^2=a^2+b^2+2ab\cos t,\qquad
\|w\|^2=P^2+c^2-2c\,p\cdot d.
$$

For unrestricted angles, the first two rotations can point the vector of length $s(t)$ anywhere. The last two can then realize any desired unit heading. Thus each nondegenerate elbow slice has the exact image

$$
p\cdot d=(P^2+c^2-s(t)^2)/(2c),\qquad d\in S^2 .
$$

This is a small circle, a tangent point or empty. It differs from the fixed-azimuth great-circle section in the Lab. At $P=0$ or $c=0$ use the unsimplified equality, giving all or no directions at that elbow. A collapsed wrist vector or free azimuth still requires explicit accounting in source coordinates. Taking all elbows sweeps $[L,H]$, exactly recovering $L\le\|p-cd\|\le H$. Full pointing is equivalent to $|P-c|\ge L$ and $P+c\le H$. The two signed elbow branches can paint the same direction circle while having different physical angles and different limit violations.

**Example to display.** Set $a=b=1,c=0.5,p=(1,0,0)$. The complete sphere is available. The slice $\cos t=-3/8$ gives the great circle $d_x=0$, while $\cos t=-5/8$ gives $d_x=1/2$. At $\cos t=-7/8$ the circle shrinks to $d=+e_x$. A generic one-dimensional tracer alone will miss such an endpoint. Display the source angles, both signs of $t$, the wrist sphere, and the circle as a linked view.

There is a close tie to the historical source control. For $P,c>0$ the radial normal in `spatial_experiments/l5_reconstruction/source_control.py` gives $h=p\cdot d/P=(P^2+c^2-a^2-b^2-2ab\cos q_3)/(2cP)$. Here $c$ denotes the tool length. One level of $h$ can merge both elbow signs, and $\sin q_3=0$ marks a critical value. The signed split gives a specific way to diagnose missing branches on the existing controls. Reparameterization alone cannot certify a missing component.

## 7.3 First physical perturbation with a closed answer

Use the Lab's $+x$ tool convention. Insert $T_x(\delta)$ **after** the base yaw and **before** the first pitch. The two former shoulder axes are separated by $\delta\ge0$ along their common normal. Leave the two pitch axes parallel, the wrist axes intersecting, and all joints unrestricted. The transform is

$$
R_z(q_1)T_x(\delta)R_y(q_2)T_x(a)R_y(q_3)T_x(b)
R_z(q_4)R_y(q_5)T_x(c).
$$

Take $a,b>0$. This one change breaks shoulder concurrence while preserving a soluble 2R planar subproblem. In the fully expanded computation retain all five rotation matrices.

**Pointwise result.** Write $(r,z)=(\sqrt{w_x^2+w_y^2},w_z)$. The base can face the wrist projection or face away from it. In those yaw frames the planar 2R displacement from the displaced shoulder has coordinates $(\pm r-\delta,z)$. At $r=0$, yaw is free. Consequently the exact attainable wrist region in a meridian is

$$
A=\{(r,z):r\ge0,\ \exists \sigma\in\{-1,1\},\
L^2\le(\sigma r-\delta)^2+z^2\le H^2\}.
$$

Membership is necessary by planar reach and sufficient by solving the corresponding planar pair followed by the unrestricted wrist. A feasible heading always refers to the three-dimensional $w=p-cd$. Dropping the negative branch can introduce a spurious hole. For $a=2,b=1,\delta=0.6,(r,z)=(0.6,0)$ the near distance is zero while the opposite solution has distance $1.2$.

**Whole-sphere result.** Put $s=\sqrt{p_x^2+p_y^2}$. All required wrist centers lie on the sphere of radius $c$ about $p$. Their meridional projection is exactly

$$
B=\{(r,z): r\ge0,\quad (r-s)^2+(z-p_z)^2\le c^2
\le(r+s)^2+(z-p_z)^2\}.
$$

The two inequalities are the minimum and maximum squared distances over relative azimuth. Continuity attains every intermediate distance, including when the extremes coincide. The region $A$ is invariant to azimuth, so projection loses no information for this containment test.

| Test | Conclusion |
|---|---|
| $B\subseteq A$ | Every direction at $p$ is feasible |
| $A\cap B=\varnothing$ | Position unreachable |
| Otherwise | Proper nonempty pointing set, possibly a contact only |

For $c=0$, $B$ is a point and the free wrist still supplies every direction whenever that point is reachable. For $s=0$, $B$ can be a semicircle. Neither case should be converted into finite-area pixels.

**Exact algorithm for the section.** There are at most six boundary circles, four from the two annuli and two from the projected sphere. Include the axis $r=0$. Clip to $0\le r\le s+c$ and $p_z-c\le z\le p_z+c$. Compute all critical radii from circle extrema in $r$, pairwise intersections, intersections with the box boundaries and the box ends. Deduplicate coincident curves geometrically while preserving all inequality labels. At every critical abscissa and once between successive abscissae, sort the vertical boundary roots including the box ends. Evaluate the Boolean predicates on each root and each intervening open interval. Between events the vertical order and signs are fixed. This includes tangencies, zero-radius circles and collapsed boxes. Use real algebraic comparisons for rational fixtures. Unresolved numerical ordering must produce an unknown region. Return a witness in $B\setminus A$ whenever possible, then reconstruct an allowed azimuth and $d=(p-w)/c$ for $c>0$.

**Simpler formula on a useful domain.** For $\delta\le\min(a,b)$, the far distance minus the near distance is at most $2\delta\le H-L$. The near branch cannot be below $L$ while the far branch is above $H$. Thus only the upper bound on the near distance and lower bound on the far distance matter. If also $s\ge c$, $B$ is the entire closed disk about $(s,p_z)$ with radius $c$. Taking the two extrema yields full pointing exactly when

$$
\sqrt{(s-\delta)^2+p_z^2}+c\le H,\qquad
\sqrt{(s+\delta)^2+p_z^2}-c\ge L .
$$

Outside either hypothesis use containment. For instance when $a=2,b=1,\delta=1.5,r=1.8,z=0$ the two distances are $0.3$ and $3.3$, straddling the entire admissible annulus. Both simple one-sided tests alone would pass for this point.

**A discriminating pair.** With $a=b=1,c=0.3,\delta=0.2$, compare $p_1=(1.8,0,0)$ and $p_2=(0.5,0,\sqrt{2.99})$. Both have norm 1.8. At $p_1$ the worst near distance is $1.9$, giving full coverage. At $p_2$ it is $\sqrt{3.08}+0.3\approx2.055$, excluding directions. The near distance at the disk center is $\sqrt{3.08}<2$, so the second case is partial. With $\delta=0$ the two classifications agree again. This is a specific reason for the atlas to grow by target inclination when the shoulder splits.

## 7.4 Descriptor and roadmap for arbitrary axes

Carry an ordered list of five directed home axes $(\omega_i,m_i)$, where $\|\omega_i\|=1$, $m_i=r_i\times\omega_i$, and $\omega_i\cdot m_i=0$. Recover the closest point to the origin as $\omega_i\times m_i$. Include the home tool pose, chosen local pointing axis, task point, joint zeros, signs, admissible intervals, handedness, physical units and transform back to the source. The space product of exponentials reconstructs the arm. Keep the basic record overcomplete until symmetry reductions are proved. A common group rotation, base translation and positive scale may be used consistently. Sorting axes or retaining distances alone loses order, twist and chirality.

For the first offset plot $(a,b,c,\delta,s,p_z)$ divided by $a+b+c+\delta+\|p\|$, retaining scale and target azimuth separately. Vary $(s,p_z)$ at fixed geometry, then slide $\delta$. At $\delta=0$ recover the radial atlas. For general axes start with fixed geometry and two independently named perturbations. An arbitrary full-parameter grid is unlikely to be affordable.

For the generic solver, use both direct surface charts on $p(q)=p$ and the family $q_j=t$. In a regular patch let $N$ span $\ker J_p$ and let $E$ span the tangent plane at $d$. The $2\times2$ matrix $E^T J_dN$ measures local pointing rank. Its singular set gives candidate folds or lower-dimensional images. For compact unconstrained regular surfaces, interior points of full rank map to open sets, so a boundary value needs critical preimages. Critical values can also lie inside coverage. Include domain faces, singular source strata and isolated components. Test spherical cells between candidate curves using independent feasibility queries. A certified exclusion needs a bound over all admissible source branches.

Trace regular one-dimensional slices by pseudo-arclength in physical coordinates. The augmented constraint contains position and $q_j-t$ in a suitable unwrapped chart. If the fourth row loses independence, use a different physical coordinate or a two-dimensional chart. Re-seed across intervals and track branch births, folds, seams and component IDs. A union over a coarse set of $t$ values is a lower bound only for the verified witnesses. Include unresolved strips on the display. Compare this path with the direct parent first, then with any virtual-joint leaves.

## 7.5 Codex work orders

Paths below are relative to the six-family snapshot at `c48dfd9`. New paths are proposals. Keep new numerical results isolated from the historical acceptance packages.

| Order | Build | Required check |
|---|---|---|
| 7A | Add `pointing_families/expanded.py` under `src/grashof_workspace/`. Use `spatial_experiments/serial_chain.py` with home axes $z,y,y,z,y$ through $0,\delta e_x,(\delta+a)e_x,(\delta+a+b)e_x,(\delta+a+b)e_x$ and home tool $(\delta+a+b+c)e_x$. | At zero offset compare positions, complete rotations, headings and central-difference Jacobians with `pointing_families/source.py`, including coincident and folded poses. Preserve $+x$ explicitly. |
| 7B | Add `pointing_families/elbow_sections.py` and `tests/test_expanded_elbow.py` with exact circle endpoints and angular parameterization. Use separate signed elbow records. | Recover the explicit three slices above, the zero-denominator cases and every existing A analytical label. Distinguish exact image equality from completeness of the numerical source traces. |
| 7C | Add `pointing_families/offset_shoulder.py`, `tests/test_offset_shoulder.py` and a meridian view showing $A$, $B$ and a missing witness. | Check opposite branch, gap example, repeated boundaries, axial targets, $c=0$, equal-radius pair, scale covariance, $\delta=0$ and thresholds on both sides. Cross-check the simple formula on its stated domain against the arrangement. |
| 7D | Add physical-angle slicing to a new experiment beside `spatial_experiments/v06d1.py`. Reuse `parent_atlas.py` and `v06_corpus.py` as baselines. | Compare two resolutions and two freezing choices. Record unknown intervals, direction error, agreement of individual witnesses, branch counts, chart seams, residuals and independent runtime. No global result follows from a closed trace. |
| 7E | Split the wrist pair next, then tilt a pitch axis, then exercise the existing skew control. | Require exact collapse to the previous case at each zero perturbation. Use independent source solves and write down any counterexample before fitting a reduced descriptor. Retain unknowns for missing roots or unbounded errors. |

The existing `exact_two_u_5r_home_axes` in `v06_corpus.py` pairs joints 1–2 and 3–4. Family A pairs 1–2 and 4–5. Keep both as distinct fixtures. Reuse the historical V06A–E work for local chart and diagnostic comparisons. The H13H stop and L5 status remain in force for reconstruction claims.

Preflight from the reference tree with Node.js available on the path. All 19 existing tests below passed at `c48dfd9` with the headless plotting backend. Add the two proposed test modules once implemented.

```sh
MPLBACKEND=Agg PYTHONPATH=src python -m pytest -q tests/test_pointing_families_source.py \
  tests/test_spatial_v06_corpus.py tests/test_spatial_v06_parent_local.py \
  tests/test_spatial_v06d1_level_sets.py
```

## 7.6 Small reproducible calculation

Run with `PYTHONPATH=src` in the six-family tree. During preparation all 2,048 generated cases passed. This checks the necessity of the annulus and meridian conditions against forward witnesses and their zero-offset limit. It does not test completeness, inverse solutions or the proposed circle arrangement.

```python
import numpy as np
from grashof_workspace.pointing_families.source import fk

rng = np.random.default_rng(20261215)
for i in range(2048):
    a, b, c = rng.uniform(.1, 2., 3)
    delta = rng.uniform(0., 2.) if i % 2 else 0.
    q = rng.uniform(-np.pi, np.pi, 5)
    f = fk("A", (a, b, c), q)
    # Translation in the first moving frame affects every downstream point.
    p = f.position + delta * np.array([np.cos(q[0]), np.sin(q[0]), 0.])
    w = p - c * f.direction
    r = np.linalg.norm(w[:2])
    D = np.hypot(np.array([r, -r]) - delta, w[2])
    assert np.any((abs(a-b)-1e-11 <= D) & (D <= a+b+1e-11))
    s = np.linalg.norm(p[:2])
    assert np.hypot(r-s, w[2]-p[2]) <= c+1e-11
    assert np.hypot(r+s, w[2]-p[2]) >= c-1e-11
    if delta == 0:
        assert np.max(np.abs(D-np.linalg.norm(w))) < 1e-11
print("2048 generated witnesses retained")
```

**Sources.** The project definitions are in `docs/theory/FIXED_POSITION_KINEMATIC_DECOMPOSITION.md` and `docs/theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md`. For general mobility and the representation of open chains see Lynch and Park, *Modern Robotics*, [section 2.2](https://modernrobotics.northwestern.edu/nu-gm-book-resource/2-2-degrees-of-freedom-of-a-robot/) and [section 4.1.1](https://modernrobotics.northwestern.edu/nu-gm-book-resource/4-1-1-product-of-exponentials-formula-in-the-space-frame/). The elbow and split-shoulder calculations here follow directly from the displayed chain.
