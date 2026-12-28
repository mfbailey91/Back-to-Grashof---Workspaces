# 08 · Recover the roll over each pointing direction

**Core result.** For any terminal revolute with a full independent turn, the exact pose question reduces to a 5R point-and-direction question about a marked point on axis six. If the tool point lies off that axis, the marked point moves around the requested position as orientation varies. The hard question becomes whether the 5R image contains that entire moving set. This gives a concrete use for the general 5R program in part 7.

**Status.** A mathematical development, negative control and implementation plan. The last-axis elimination has prior art. The project's six-axis numerical reference and reconstruction remain downstream work. A short algebra check below exercises only a free rigid transform.

## 8.1 What shape is the last degree of freedom?

Fix a physical tool point $p$ and a marked unit tool axis $e$. For each direction $d$, all orientations sending $e$ to $d$ form one circle. Define

$$
\mathcal O(p)=\{R(q):p(q)=p\},\qquad
\mathcal R_p(d)=\{R\in\mathcal O(p):Re=d\}.
$$

Full pointing means every $\mathcal R_p(d)$ is nonempty. Full dexterity requires **each** to equal its entire circle. A spin interval, a point or many disconnected arcs can all look identical on a binary pointing globe.

The torus intuition is exact for **one closed circle of headings with all rolls available**. For example, take $e=e_x$ and $d(\lambda)=(\cos\lambda,\sin\lambda,0)$. The orientations $R_z(\lambda)R_x(\psi)$ trace one torus as both angles make a turn. A simple closed circle of headings admits a periodic tangent frame. A self-intersecting path needs separate path labels.

Over the entire sphere the space is $SO(3)$, a three-dimensional circle bundle over $S^2$. A continuous zero for roll at every direction would furnish a continuous nonzero tangent vector field on the sphere, which is impossible. This is why a globe carrying a roll scale must have chart changes. No physical hole is implied by the jump in a display angle.

**Implementation convention.** Choose a fixed unit $f$ perpendicular to $e$. In a local chart, project a reference vector onto $d^\perp$ and normalize to obtain $b_1$. Set $b_2=d\times b_1$. Then

$$
\psi=\operatorname{atan2}(b_2\cdot Rf,b_1\cdot Rf).
$$

Use multiple reference vectors with overlap. If the new $b_1$ is rotated by $\chi$ about $d$ from the old one, transport angular data by $\psi'=\psi-\chi$ modulo $2\pi$. Compare actual rotation matrices after transport. Preserve lifted turns separately for continuity, winding and limited joints.

A repository detail matters here. At `c48dfd9`, `pointing_families/source.py` reads $d=R e_x$. The older `spatial_experiments/aligned_6r.py::frame_from_pointing` puts the marked direction in the **third** column, and `l5_reconstruction/positive_control.py` uses this constructor. If two tools use frames $R_A$ and $R_B$ with the same physical mounting, retain their constant right transform $C=R_A(0)^TR_B(0)$ and check $R_A(q)C=R_B(q)$. Record which local vectors represent the same physical axis and roll zero. Merely comparing their first columns can manufacture a roll error.

## 8.2 Eliminate the final joint exactly

Write $(p_5,R_5)$ for the tool pose produced by the first five coordinates with $q_6=0$. Express joint six in these local tool coordinates as a directed line $a+\tau k$, where $\|k\|=1$, $a\cdot k=0$. Here $a$ is a vector from the tool origin to the closest point on axis six, unrelated to the first link length in part 7. A different fixed mark on the line works if used consistently. Choose the sign of $k$ to agree with positive $q_6$.

Joint six leaves both the marked point $y=p_5+R_5a$ and the directed axis $u=R_5k$ invariant. Its forward equations are

$$
R=R_5\operatorname{Rot}(k,q_6),\qquad
p=y-Ra.
$$

Let the 5R image be $M_5=\{(p_5+R_5a,R_5k):q_{1:5}\in Q_5\}$. Assume independent admissible upstream coordinates, an unrestricted terminal angle modulo a turn and no further coupled constraints. Then

$$
\boxed{(p,R)\text{ feasible}\ \Longleftrightarrow\ (p+Ra,Rk)\in M_5.}
$$

**Proof.** Necessity follows from the invariants. Conversely a matching upstream configuration makes $R_5^TR$ fix $k$. Every proper rotation fixing $k$ is a spin about $k$, so a terminal angle realizes $R$. Equality of the marked points then gives the requested $p$. The pair requires one specific point **and** an oriented direction. A bare infinite line loses the position along the line.

This identity concerns existence. It does not guarantee that constructing $M_5$ for arbitrary skew geometry is easier than conventional IK. Solving a point-and-direction inverse problem at every query still counts as IK. A computational advantage would come from reusing exact membership predicates, certified bounds or cached geometric sections.

**The whole workspace question** asks for containment of the orbit $\{(p+Ra,Rk):R\in SO(3)\}$ inside $M_5$.

| Geometry | Exact test with free joint six |
|---|---|
| $a=0$, $e=\pm k$ | Full coverage of the tool's pointing sphere at $p$ suffices. For the negative sign reverse the direction label. |
| $a=0$, $e$ tilted relative to $k$ | Use the pointing sphere of **axis six** at $p$ to decide full $SO(3)$. A spin at joint six changes the visible direction $Re$. The visible globe alone does not supply this test. |
| $a\ne0$ | For every $u\in S^2$ require $(p+\|a\|t,u)\in M_5$ for every unit $t\perp u$. At each $u$ the marked point must sweep a transverse circle. |
| Joint six limited or coupled | Retain the upstream phase, admissible turns and any coupled conditions. An invariant pair alone is necessary. |

The third row follows because $k$ and $a/\|a\|$ form an ordered orthonormal pair. Rotations carry that pair to every ordered pair $(u,t)$ of the same kind. When $\|a\|>0$, each pair determines the entire rotation, so the three-dimensional orientation search is still present. The moving-circle form organizes it into two angles plus one.

For the **displayed** direction $d=Re$ choose a chart orientation $B_d$ with $B_de=d$. Evaluate the query along $R(\psi)=B_d\operatorname{Rot}(e,\psi)$. If $k$ is tilted, $R(\psi)k$ usually changes along this curve. A circle indexed by fixed $u=Rk$ and a circle indexed by fixed $d=Re$ answer different questions. Label them separately in the Lab.

## 8.3 Limits and branches

For a desired pose, let $v$ be any unit vector perpendicular to $k$. For each upstream witness satisfying the invariant pair, put $w=R_5^TRv$. Recover

$$
q_6^*=\operatorname{atan2}(k\cdot(v\times w),v\cdot w).
$$

Check whether **some** $q_6^*+2\pi n$ is physically admissible for that same upstream witness. Include zero offsets, sign, cable limits and coupled constraints only where defined. Validate the complete forward pose. If upstream coverage is incomplete, failure to find an allowed lift is unknown.

In the aligned case a simpler interval operation is available. For each feasible upstream witness at $(p,d)$ transport its spin $\psi_i$ into a common chart. Add its signed terminal interval and take the circular union. Continuous upstream families require range analysis, including singular wrists with a free azimuth. For example, with two isolated starting phases $0$ and $\pi$ and final travel $[-\pi/2,\pi/2]$, the two semicircles together cover every roll. Neither branch does so independently. If the interval is $[-\pi/3,\pi/3]$, two gaps of width $\pi/3$ remain. Closed endpoint conventions matter. Preserve source IDs because pointwise coverage need not give a continuous path between branches.

An empty pointing direction immediately disproves full dexterity. For remaining directions the roll query still needs proof. A regular six-axis problem at fixed $(p,d)$ typically has a one-dimensional source set because the position-plus-heading task has rank five. Trace that set independently and measure the spin along it. Nonzero winding on a verified closed loop implies full spin on that circle. Zero winding is inconclusive because the image can cover the circle and retrace. One successful loop addresses only its own $(p,d)$.

## 8.4 An exact negative control with no terminal tool roll

Use an unrestricted three-axis positioning arm with the URU proximal $z,y,y$ rotations and lengths $1,1$, giving every wrist center in the ball of radius 2. Attach an unrestricted spherical $Z,Y,Z$ wrist. Let the marked tool origin be offset from the wrist by $v=(0.3,0.4,0)$ in the final frame and let $e=e_x$. The last rotation is about local $z$. It rotates the heading **and** moves the tool point. The wrist realizes all rotations relative to each attainable proximal frame.

A specified pose exists exactly when $\|p-Rv\|\le2$. At $p=(1.6,0,0)$, write $d=Re_x$ and $t=Re_y$. Then

$$
\|p-Rv\|^2=2.81-0.96d_x-1.28t_x .
$$

For each $d$, choose a perpendicular unit $t$ with $t_x=0$ and complete the rotation by $d\times t$. The largest squared distance needed with that choice is $3.77<4$. Thus **every direction** is attainable.

For $d=(-0.6,0.8,0)$ take $t_0=(0.8,0.6,0)$ and rotate it about $d$ by $\psi$. The squared distance is $3.386-1.024\cos\psi$. Exactly the phases satisfying $\cos\psi\ge-0.614/1.024$ survive, about **70.47%** of a full turn. At $\psi=\pi$ the required wrist radius is $2.1$. This single orientation excludes the target from the dexterous workspace.

There is also an independent whole-workspace answer. For unrestricted spherical wrist and proximal wrist shell $[L,H]$, all orientations at $p$ require and suffice that $|\|p\|-\|v\||\ge L$ and $\|p\|+\|v\|\le H$. Here the full-orientation region is the ball of radius $1.5$. Use its equality boundary, the rejected witness above and the original aligned case as three separate regression controls. This exact reference depends on wrist concurrency. The last-axis identity in section 8.2 does not.

## 8.5 What to show in Pointing Lab

1. Keep the pointing globe. Shade each direction by its certified fraction of available spin, with a distinct hatch for unknown intervals. A full-area score can conceal a missing orientation, so retain pointwise endpoint tests.
2. Clicking a direction opens a clock face with reachable arcs, isolated contacts, excluded gaps and unresolved arcs. Show the branch, joint angles, marked axis and frame verification for a selected phase.
3. Selecting a closed heading circle opens a torus or periodic heading-versus-spin plot. Synchronize the clock, robot and moving marked point. A closed direction circuit can switch source branches. Show a seam as a coordinate change, and show a physical discontinuity separately.
4. Toggle visible tool axis versus axis six. In the off-axis case show the transverse circle about $p$ and the paired 5R tests. When the offset vanishes this circle collapses to one point.

## 8.6 Codex work orders and evidence boundaries

| Order | Build | Gate |
|---|---|---|
| 8A | Specify `ToolFrame`, `AxisMark` and `SpinSet` in a proposed `src/grashof_workspace/orientation/` package. Reconcile both existing home-frame conventions. Write unit tests for chart transport, complete circles, seam-crossing arcs, isolated phases and unwrapped limits. | Physical rotations agree across all chart changes, including the poles. A quaternion and its negative must score identically. |
| 8B | Retain `docs/theory/POINTING_FAMILY_G.md`, `tests/test_pointing_families_g.py` and the `families_g.js` analytical control as a 5R example of internal roll. Add the two-phase synthetic control and the independent spherical-wrist example above as specifications. | Preserve the distinction between analytical and continued roll. G's regular local return visits one of two direct section contacts. It cannot establish full orientation. |
| 8C | At the existing R4 gate build an independent 6R orientation reference, using `spatial_experiments/v07_corpus.py` and the positive and negative variants in `spatial_experiments/aligned_6r.py`. Freeze the eligible inputs, sampling or enclosure law, component evidence and unknowns before evaluating any quotient. | Validate the reference against the exact spherical-wrist case. Keep the generic skew case scoped to what was verified. A failed local IK solve is insufficient to exclude a rotation. |
| 8D | At R5 implement the last-axis query as `orientation/axis_mark.py`, the moving-circle evaluator as `orientation/orbit.py` and direct fixed-$(p,d)$ continuation as an independent comparator. Use part 7's 5R descriptor with the marked point and axis. | Check on-axis, sign reversal, tilt only, offset only, tilt plus offset, and finite terminal travel. Compare each orientation and witness against the frozen reference, reporting strict errors, unknowns, unresolved components and refinement separately. |
| 8E | Integrate the globe, clock and torus once their records have scope labels. Benchmark a direct 6R method against the 5R membership route at equal accuracy. | Report build cost, memory, per-query work, witness recovery, unresolved queries and amortization. Keep the sphere and full-orientation labels independent. |

For numerical comparison use the geodesic angle of $R_1^TR_2$ or $2\arccos(\operatorname{clip}(|q_1\cdot q_2|,0,1))$ for normalized unit quaternions. Use deterministic independent directions and periodic spin grids at two resolutions as diagnostics. Include the exact boundary and excluded phase even when neither appears on a grid. A finite grid is not a universal coverage certificate. Supply analytical inequalities, validated interval enclosures or explicit unknown cells.

The source of record at `c48dfd9` is `docs/ROADMAP.md` R4–R5 and `src/grashof_workspace/decomposition_ladder/spatial_l6.py`. L6 is `scaffold_only` pending the R3C evidence gate. Mathematical and interface work can proceed without changing that disposition. The numerical reference and reconstruction are distinct deliverables.

## 8.7 Small reproducible transform check

The following NumPy check passed for 1,024 deterministic rigid transforms, half with zero offset. It rotates the physical point directly in the world frame and independently recovers the required axis mark and spin. It does not simulate an arm, trace a component or activate the six-axis campaign.

```python
import numpy as np

rng = np.random.default_rng(20261215)
def rot(k, phi):
    x, y, z = k
    K = np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])
    return np.eye(3) + np.sin(phi)*K + (1-np.cos(phi))*(K @ K)
def unit():
    x = rng.normal(size=3)
    return x/np.linalg.norm(x)
for i in range(1024):
    k, a, p5 = unit(), rng.normal(size=3), rng.normal(size=3)
    a = (a-k*(k@a)) if i%2 else np.zeros(3)
    R5 = rot(unit(), rng.uniform(-np.pi, np.pi))
    phi = rng.uniform(-np.pi, np.pi)
    R = R5 @ rot(k, phi)
    y, u = p5 + R5 @ a, R5 @ k
    p = y + rot(u, phi) @ (p5-y)
    assert np.linalg.norm(y-(p+R@a)) < 1e-12
    assert np.linalg.norm(u-R@k) < 1e-12
    t = unit()
    t = t-k*(t@k)
    t /= np.linalg.norm(t)
    v = R5.T @ R @ t
    phi2 = np.arctan2(k@np.cross(t,v), t@v)
    assert np.linalg.norm(R5@rot(k,phi2)-R) < 1e-12
print("1024 terminal transforms round-tripped")
```

## Sources and priority

- I. A. Sultan and J. G. Wager, [*A φ-model solution for the inverse position problem of calibrated robots using virtual elementary motions*](https://doi.org/10.1080/174159701088027765), *Inverse Problems in Engineering* 9(3), 261–285 (2001), section 4, pp. 268–269. Their inverse-position reduction already assigns the location and direction of the last axis to the upstream mechanism. The research question here is whether entire orientation orbits can be certified efficiently using the structured 5R workspace.
- M. E. Mayer and A. Trautman, [*A Brief Introduction to the Geometry of Gauge Fields*](https://trautman.fuw.edu.pl/publications/Papers-in-pdf/51.pdf#page=7), *Acta Physica Austriaca*, Supplement XXIII, 433–476 (1981), pp. 439–440. Their sphere example explains the local spin coordinate and the nontrivial frame bundle.
- K. Hauser, [*Robotic Systems*, Inverse Kinematics](https://motion.cs.illinois.edu/RoboticSystems/InverseKinematics.html), section on 6R manipulators with orthogonal axes, gives the familiar spherical-wrist position and orientation separation used in the negative control.
