# The rail, the wrist and the capability map

**Research note for item 6 · 15 December 2026**

The likely passage is R. Vijaykumar’s 1985 thesis, §4.8, p. 60. It explains why sliding joints naturally serve transport. The stronger statement that adding a rail expands the workspace follows from a short set argument below. The distinction matters because the rail can create full pointing at a point where **no single carriage position** provides it. A closed ball of such points can be constructed with the current URU geometry.

## 1. What the sources establish

### The likely passage

R. Vijaykumar, *Robot Manipulators – Workspaces and Geometrical Dexterity*, MS thesis, The Ohio State University, 1985. [OhioLINK record and PDF](https://etd.ohiolink.edu/acprod/odb_etd/etd/r/1501/10?clear=10&p10_accession_num=osu1750854337863097). The catalog identifies the same file as the saved copy, **b26397493.pdf**. I checked the text in that copy. The second page number in each entry below is the one-based PDF page.

| Printed / PDF | Passage | What to carry forward |
|---|---|---|
| 4–5 / 12–13 | §1.3 | The main study assumes a six-DOF serial chain with revolutes. |
| 30–31 / 38–39 | §4.1 | The first three axes serve transport and the outer three serve orientation in the design decomposition. Exact separation generally fails. |
| 31–32 / 39–40 | §4.2 | A spherical wrist is analyzed using a hypothetical axis through the concurrent point and a spherical Grashof construction. A displaced tool point changes the positional question. |
| 60 / 68 | §4.8, *Sliding Joints* | A slider supplies translation, permits some decoupling and can simplify computation. The author also argues that revolute designs can provide more workspace in less structural volume. Detailed slider analysis is deferred. |
| 95 / 103 | Chapter 6 | Extending the treatment to prismatic joints appears as future work. |
| 96 / 104 | References 9–11 | A. Kumar’s earlier work with K. J. Waldron is separately credited. |

**Confidence.** This is a strong match for the remembered distinction between transport and orientation. I could not verify an attributed general theorem about expansion by a prismatic joint. Comparing different arm designs at fixed size and adding a rail to an unchanged arm are different experiments.

The corresponding paper is R. Vijaykumar, K. J. Waldron and M. J. Tsai, [*Geometric Optimization of Serial Chain Manipulator Structures for Working Volume and Dexterity*](https://doi.org/10.1177/027836498600500210), IJRR 5(2), 91–103, 1986. Its publisher abstract confirms the architectural distinction, spherical reasoning and the concern about joint limits. The abstract supplies no theorem for an arbitrary redundant prefix. Cite the author as **R. Vijaykumar**. A separate lead, A. Kumar and M. S. Patel, [*Mapping the Manipulator Workspace Using Interactive Computer Graphics*](https://doi.org/10.1177/027836498600500213), IJRR, 1986, covers constrained revolute and prismatic joints in its abstract. Both journal checks were at abstract level.

### A closer mathematical precedent for a moving base

G. S. Chirikjian and I. Ebert-Uphoff, [*Numerical Convolution on the Euclidean Group with Applications to Workspace Generation*](https://doi.org/10.1109/70.660856), IEEE Transactions on Robotics and Automation 14(1), 1998. See [p. 126](https://rpk.lcsr.jhu.edu/wp-content/uploads/2014/08/Chirikjian98_d.pdf#page=4) for composition of two modules and [p. 131, equations 9–10](https://rpk.lcsr.jhu.edu/wp-content/uploads/2014/08/Chirikjian98_d.pdf#page=9) for a translating proximal module and a general distal one. The authors compute workspace densities of discretely actuated mechanisms. Their translation case gives a direct precedent for moving a distal workspace through a proximal one. For this project the property to preserve is set membership, including zero-measure contacts. Marginalizing over orientation loses the information needed to certify all directions at a point.

The project’s December 12 note, *FUTURE_NOTE_DISTAL_DEXTERITY_PROXIMAL_SWEEP_2026-12-12.md*, already states the rigid composition rule and gives a rotating-base counterexample. The rail calculation below extends the controls to pure translation. It is a derivation for this roadmap, with no priority claim.

## 2. What “expansion” can mean

Let the distal arm have reachable TCP positions $W$, direction field $C(p)$ and full-pointing positions $D$. A straight independent rail moves the arm by $s e_x$ with $-L\le s\le L$. Put $S=[-L,L]e_x$. Assume a rigid mount with fixed orientation, no collisions or coupled limits and the same distal domain at all rail positions. The choice of axes and midpoint absorbs a constant rigid transform.

$$
W_{\rm rail}=W\oplus S,\qquad
C_{\rm rail}(p)=\bigcup_{s\in[-L,L]} C(p-se_x),\qquad
D\oplus S\subseteq\{p:C_{\rm rail}(p)=S^2\}.
$$

The Minkowski sum follows by writing every TCP as a distal point plus the translation. With zero admissible, every original reachable position remains feasible. For nonempty compact $W$ and $L>0$ the maximum $x$ coordinate increases by $L$, so the position set strictly grows. This argument also works for the reachable set at any *one* fixed orientation. It does not imply a strict volume gain in every dimension or a nonempty fully dexterous set. Replacing an existing revolute with a slider changes the distal model and forfeits even the inclusion guarantee.

The inclusion for $D$ allows one rail position to serve all directions. On the right a new rail position can be selected for each direction. This quantifier change matters even though the rail supplies **zero angular velocity**.

## 3. Exact full-pointing test for one rail plus Family A

Use the unrestricted shell in *docs/theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md* at commit c48dfd9. Set $A=|a-b|$, $B=a+b$ and let $c\ge0$ be the terminal length. A unit direction $n$ requires wrist center $w=p-cn$. All directions feasible from a given wrist center are supplied by the ideal two-axis wrist. An additional independent aligned roll that covers the entire circle about the tool axis makes the following test applicable to full pose dexterity.

### One direction

Along the rail the continuous function $\|w-se_x\|$ takes every value between its extrema. The minimum is the distance to the segment and the maximum occurs at a farthest endpoint. A direction is feasible exactly when the radial interval overlaps $[A,B]$, i.e.

$$
\operatorname{dist}(w,S)\le B,\qquad
\sqrt{(|w_x|+L)^2+\|w_\perp\|^2}\ge A.
$$

For a witness, project $w$ onto the segment. If the projection distance is already at least $A$, use it. Otherwise move toward a farthest endpoint until the radius equals $A$. The scalar roots are $s=w_x\pm\sqrt{A^2-\|w_\perp\|^2}$, retaining a root inside the chosen subsegment. This construction makes the role of the entire interval explicit. Testing just the endpoints for both inequalities can miss an interior feasible position.

### Every direction

Write $X=p_x$, $R=\|p_\perp\|$. The largest possible segment distance is

$$
O=\sqrt{\max(|X|-L,0)^2+R^2}+c .
$$

The distance function is 1-Lipschitz. The bound is attained by moving $c$ from $p$ directly away from its segment projection, or in a perpendicular direction if $p$ lies on the segment.

For the hole in the shell, minimize the farthest-endpoint distance. Set $v=n_x$. At fixed $v$, align the transverse part of $n$ with $p_\perp$ to minimize the transverse norm. If $R=0$, every transverse azimuth gives the same result. Thus

$$
I^2=\min_{-1\le v\le1}
  (|X-cv|+L)^2+(R-c\sqrt{1-v^2})^2 .
$$

**Accept full pointing exactly when $O\le B$ and $I\ge A$.** Neither test needs a sampled direction grid. To evaluate $I$ for $c>0$ use at most five candidates.

1. Include $-1$, $+1$ and the cusp $X/c$ when it lies in $[-1,1]$.
2. On each sign interval $\sigma(X-cv)\ge0$ for $\sigma\in\{-1,1\}$, put $t=X+\sigma L$. The squared objective becomes $t^2+R^2+c^2-2c(tv+R\sqrt{1-v^2})$. The last parenthesis is a dot product on the upper unit semicircle. Its maximum on that interval occurs at $v=t/\sqrt{t^2+R^2}$ if admissible, or at an endpoint. If $t=R=0$ it is constant.
3. Take the smallest value of the original objective. For $c=0$ use $I=\sqrt{(|X|+L)^2+R^2}$ directly. Setting $L=0$ recovers $O=\|p\|+c$ and $I=|\|p\|-c|$.

When implementing this predicate, return both margins $B-O$ and $I-A$, plus active candidate and witness data. Mathematical contact is included. Guard roundoff near sign changes, square roots and equalities with interval bounds or higher precision. Preserve unresolved status when the sign cannot be decided. If the permitted stroke is disconnected, handle each interval separately at direction level. Combining extrema from unrelated intervals can create false positives.

### A sharp cooperative ball and three regression checks

Take $a=2.5$, $b=1.25$, $c=1$ and $L=1$. The wrist shell is $[1.25,3.75]$. A fixed carriage position gives full pointing only at TCP radii $[2.25,2.75]$ measured from that carriage.

- **Cooperation throughout a closed ball.** For $\|p\|\le1/4$ and any $n$, $3/4\le\|w\|\le5/4$. The farther endpoint gives squared radius $\|w\|^2+1+2|w_x|\ge(5/4)^2$, and radius at most $9/4$. Every direction therefore has a witness. Yet for any one carriage position $\|p-se_x\|\le5/4$, below the fixed-carriage full set. The binary sweep misses this whole ball.
- **Sharp boundary.** For $p=(1/4+\epsilon)e_z$, $n=e_z$ and $0<\epsilon<3/4$, even the farther endpoint gives $\sqrt{1+(3/4-\epsilon)^2}<5/4$. This shows the centered ball cannot grow. Include $\epsilon=0$ as the equality case.
- **Interior-only witness.** In a separate control use $a=b=0.25$, $c=1$, $p=n=e_z$ and $L=1$. Then $w=0$. Both endpoints miss the shell and the midpoint reaches it. Use $s=0.25$ as a regular radial witness away from the folded midpoint.

These are static existence statements. The endpoint selected in the first example can jump as the direction crosses a plane. No continuous joint path has been established.

## 4. Numerical cross-check of the rail derivation

The following standalone check ran in the project environment with NumPy 2.5.1. All 72 geometries met the one-sided bounds for both extrema on a 29,040-entry sphere grid per geometry, including repeated pole entries. It compares the candidate formula with direct vector distances to the projected point and both endpoints. It checks geometry and implementation arithmetic only. The proof above supplies continuous coverage.

Each sphere point is within angular path length $\pi/M$ of a grid entry by rounding the two angles. Each distance changes by at most $c\pi/M$, and the maximum of the two endpoint distances has the same Lipschitz bound. This supplies an a priori grid discrepancy tolerance, with a small arithmetic guard at these scales.

~~~python
import math as m
import numpy as np

def rail_extrema(X, R, L, c):
    outer = m.hypot(max(abs(X) - L, 0), R) + c
    if c == 0:
        return outer, m.hypot(abs(X) + L, R)
    candidates = [-1., 1.]
    if abs(X) <= c:
        candidates.append(X / c)
    for sign in (-1, 1):
        t = X + sign * L
        if m.hypot(t, R) > 0:
            v = t / m.hypot(t, R)
            if sign * (X - c * v) >= 0:
                candidates.append(v)
    inner = min(m.hypot(abs(X - c*v) + L,
                        R - c*m.sqrt(max(0, 1 - v*v))) for v in candidates)
    return outer, inner

M = 120
theta, phi = np.mgrid[0:M+1, 0:2*M] * (np.pi / M)
N = np.stack([np.cos(theta), np.sin(theta)*np.cos(phi),
              np.sin(theta)*np.sin(phi)], axis=2).reshape(-1,3)
rng = np.random.default_rng(133)
cases = [(0,0,0,0), (0,0,1,1), (0,.25,1,1), (1,0,1,1),
         (-1,.5,1,1), (0,3,0,1), (2,0,1,0), (1,0,1,2)]
cases.extend(rng.uniform([-4,0,0,0], [4,4,2,2], (64,4)))
for X,R,L,c in cases:
    W = [X, .6*R, .8*R] - c*N
    q = W.copy()
    q[:,0] -= W[:,0].clip(-L,L)
    out_grid = np.linalg.norm(q,axis=1).max()
    in_grid = np.maximum(np.linalg.norm(W - [L,0,0],axis=1),
                         np.linalg.norm(W + [L,0,0],axis=1)).min()
    outer, inner = rail_extrema(X, R, L, c)
    for gap in (outer - out_grid, in_grid - inner):
        assert -1e-12 <= gap <= c*np.pi/M + 1e-12
print(len(cases), len(N))
~~~

## 5. What to compare with Zacharias, Borst and Hirzinger

F. Zacharias, C. Borst and G. Hirzinger, *Capturing Robot Workspace Structure: Representing Robot Capabilities*, IROS 2007, 3229–3236. [DOI](https://doi.org/10.1109/IROS.2007.4399105) · [DLR record](https://elib.dlr.de/51226/) · [full text inspected](https://www.researchgate.net/publication/224296369_Capturing_Robot_Workspace_Structure_Representing_Robot_Capabilities).

- **§III A–D, Fig. 5 and Eq. 3.** Random forward kinematics assigns configurations to cubes. The authors inscribe a sphere, place TCP frames at points on it and aim each local $z$ toward the center. They vary roll, marking a point if at least one sampled roll has a successful IK solution. Their seven-axis solver combines an analytical method with redundancy optimization. The reachability index counts marked sphere points as a percentage.
- **Figs. 6–8 and Table I.** The example uses $10^6$ sampled configurations, 200 points per sphere, 25 mm radius and 30° roll spacing. Shape fitting compresses directional structure. The resulting approximation carries a separate error from the raw IK trials.
- **§§V–VI, Fig. 16 and Table II.** Moving a precomputed arm map with the upper body and choosing torso placement were already explicit. Offline construction and online use have different costs. The historical timings cannot establish a speedup on today’s hardware.

A decisive comparison needs two matched experiments.

| Experiment | TCP and direction submitted to both algorithms | Outcome |
|---|---|---|
| Paper-style regional test | At cube center $p_0$, inward unit vector $n$ and radius $r$, submit $(p_0-rn,n)$. Match the TCP frame convention and roll grid. | Compare raw marked directions first. Measure shape compression separately. |
| Pointing Lab test | Submit $(p_0,n)$ for every direction at the same $p_0$. | Compare fixed-point direction membership. Separately check all-roll coverage when roll is restricted. |

For the rail-plus-URU control the first row uses wrist center $p_0-(r+c)n$ if $n$ is the mapped tool axis. The second uses $p_0-cn$. Their apparent difference near a shell boundary can therefore be predicted before timing a single solve. A 100% regional sample does not certify continuous dexterity.

Use identical physical chains, joint domains, task sets, collision assumptions and numerical tolerances. Include a direct IK benchmark that exploits the same aligned-roll symmetry when available. Report map construction, raw feasibility, lookup, witness recovery, uncertainty, residuals and peak memory separately. Record failures to converge apart from geometric exclusions. The rail predicate eliminates pose-by-pose IK for this ideal membership query. The time saving for a specified workload remains experimental.
