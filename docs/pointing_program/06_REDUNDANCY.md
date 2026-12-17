# 06 · What the first joint gives a seven-axis arm

**Decision.** Store the orientation or direction set of the last six joints at each position. Call this the **distal capability field**. Its fully dexterous subset is a useful definition of the proposed “fundamental dexterity” for a chosen split. The field carries the additional information needed to compose arms. A six-joint suffix can also be rank deficient. Record the selected cut, mount transform and evidence for each factorization.

For the source search and a second exact example with one prismatic joint, see [The rail, the wrist and the capability map](SOURCES_KUMAR.md). The December 12 project note already gave an outer-reach example with a circular prefix and a ball of attainable wrist centers. Below we derive a finite test for a general concentric shell, and a second example in which the **inner hole** limits capability.

## What to add on the sphere

Let the first $k$ joint coordinates $u$ place the distal base by $(A(u),t(u))$. Let $H(v)$ be distal forward kinematics. For independent joint domains and no cross-chain constraints, the full forward map is their product. In the base of the distal arm write $D(x)$ for its set of feasible unit tool directions. Then

$$
D_{\rm arm}(p)=\bigcup_u A(u)D\left(A(u)^T[p-t(u)]\right).
$$

This follows in both directions by rigid coordinate change. Rotate each returned direction back into the common world frame before forming the union. Replace $D$ with a subset of $SO(3)$ and left-multiply orientations by $A(u)$ for full pose. One can also store feasible roll arcs per direction with a change of roll reference between frames. Sum neither areas nor binary dexterity scores. They count overlaps and lose which directions are missing.

| Test | Order of choices for fixed position $p$ | What it guarantees |
|---|---|---|
| Swept distal full set | $\exists u\,\forall d\,\exists v$ | One base pose handles all requests |
| Full combined set | $\forall d\,\exists u\,\exists v$ | A different prefix setting may serve each request |
| Motion along a prescribed path | A continuous selection of $(u(t),v(t))$ along a specified trajectory, possibly from a fixed start | A stronger problem with branch, rate and travel constraints |

Under independent full terminal spin, the first two tests can use directions for full orientation. With limited spin, union attainable **orientations** before asking for fullness. With collision or coupled constraints, filter the paired witnesses jointly. An uncoupled atlas remains an outer bound. Even a one-axis prefix can cause a strict difference between the first two tests.

## An ideal 7R solver without a prefix angle grid

Add one unlimited base revolute around world $z$, translating the URU shoulder by $t(u)=h(\cos u,\sin u,0)$ and rotating its frame by $R_z(u)$. Append an independent unlimited roll on the tool line through the TCP. This gives a 1R prefix and 6R suffix. Let $L=|a-b|$, $U=a+b$, $c$ the tool length, $h\ge0$. The distal shell is rotationally symmetric and its terminal wrist is unrestricted. Hence at a direction $d$, only $w=p-cd$ matters. In cylindrical coordinates $(R,Z)$ of $w$, distances to the moving shoulder traverse the complete interval

$$
[D_-,D_+]=[\sqrt{(R-h)^2+Z^2},\sqrt{(R+h)^2+Z^2}].
$$

The direction is feasible iff $D_-\le U$ and $D_+\ge L$. Interval overlap suffices by continuity. To recover a prefix witness choose a distance $s$ in the intersection and solve $\cos(u-\arg w_{xy})=(R^2+Z^2+h^2-s^2)/(2Rh)$ when $Rh>0$. When it vanishes all angles have the same distance. The distal triangle, wrist and roll recover the requested pose. The direct Boolean test needed no joint solution.

For all headings, use exactly the meridional set $K$ in part 03, replacing the base radius by $h$. With $r=\|p_{xy}\|$ and $z=p_z$,

$$
K=\{R\ge0:(R-r)^2+(Z-z)^2\le c^2\le(R+r)^2+(Z-z)^2\}.
$$

The exact pair of tests is $\max_K D_-\le U$ and $\min_K D_+\ge L$. This reuses the RUU derivation with **two different bounds**. At $r\ge c$ the disk gives

$$
\sqrt{(r-h)^2+z^2}+c\le U,\qquad
\sqrt{(r+h)^2+z^2}-c\ge L .
$$

At $r<c$ a simple evaluation still exists. For each of the two boundary circles centered at $(\pm r,z)$, include its intersections with the axis and its nearest and farthest points from each objective center $(\pm h,0)$ whenever $R\ge0$. Every such arc satisfies both inequalities for $K$. Use a representative for a constant objective. Include objective centers inside $K$ for interior minima. At $R=0$ only the intersections are possible. These are all extrema by differentiating squared distance in the interior and around each smooth arc. For $r=0$ the two arcs coincide. For $c=0$ there is one wrist point. The example code uses this construction with numerical tolerances.

The simple sweep test asks if the interval of distances from **the target** to the shoulder circle intersects the distal full radii in part 01. That is cheaper but weaker than applying the tests to every wrist. Comparing the two tests now requires no discretization of either the prefix or the sphere.

## Two opposite prefix poses can be enough

Take $h=0.5$, $(a,b,c)=(1,0.4,0.4)$, so $[L,U]=[0.6,1.4]$. At $p=0$ each fixed prefix misses a cap because its minimum wrist distance is $|h-c|=0.1$. The distal full radii consist of the singleton $1.0$ for these dimensions. A nondegenerate variant uses $a=1.1,b=0.5$, preserving $L$ while increasing $U$ to 1.6 and making the distal full radii $[1,1.2]$.

Permit only the two shoulder centers $\pm h e_x$ as witnesses. For any request the farther one has squared distance

$$
\max_\pm\|w\pm he_x\|^2=\|w\|^2+h^2+2h|w_x|.
$$

At the origin the distance lies in $[\sqrt{.41},.9]$, strictly inside the allowable shell. Two partial fields therefore give full orientation. For the center at $+he_x$ the feasible band is $d_x\ge-1/8$, and for the center at $-he_x$ it is $d_x\le1/8$. Each covers 56.25% of the sphere, their overlap covers 12.5% and their union covers 100%. One prefix value cannot suffice. Two are minimal for this pointwise task.

In fact the largest closed full ball centered on the axis origin has radius

$$
s_* = c-\sqrt{L^2-h^2}=0.4-\sqrt{0.11}\approx 0.06833752 .
$$

For $\|p\|\le s_*$, the farther center gives distance at least $\sqrt{(c-s_*)^2+h^2}=L$ and at most $h+c+s_*<U$. Every fixed-prefix target distance is at most $h+s_*<1$. The whole ball is gained through cooperation. Immediately beyond it choose $p=(s_*+\epsilon)e_z,d=e_z$. Every shoulder has the same distance below $L$ for sufficiently small positive $\epsilon$. This proves sharpness even with the entire circular prefix available. The same opposite pair works throughout the ball. Switching between them is a static choice. Path tracking needs an independent continuation argument.

## A connection to the offset 5R arm in part 07

Set the shoulder split $\delta$ in part 07 equal to the prefix radius $h$ here. In that arm, yaw must also align its pitching plane with the wrist. The two signed radii give the **endpoints** $D_-,D_+$ as the only distance choices. In this seven-axis arm the second yaw is independent. The **whole interval** is available.

Because $D_+-D_-\le2h$, if $h\le\min(a,b)$ the gap cannot exceed the shell thickness $U-L$. Whenever the distance interval meets the shell at least one endpoint lies inside. Thus the two geometries have **identical pointwise direction fields everywhere** on that parameter domain, including contact. This compares a 5R pointing arm with a 7R arm viewed through its free roll. Adding a free roll to the former makes a matched 6R versus 7R orientation comparison. The extra yaw can still alter self-motion and constraint handling.

For unequal links the threshold is sharp as a guarantee across targets and tool choices. When $2h>U-L$, choose an equatorial wrist radius $R$ in the intersection of $(h-L,h+L)$ and $(U-h,\infty)$ for $L>0$. Then $|R-h|<L$ and $R+h>U$. Only the independent prefix can fill that gap. For $L=0$ the near endpoint always works whenever the interval intersects, for **every** $h$. This exception matters for equal links.

For an explicit full-workspace separation use $h=1$, $(a,b,c)=(1,.25,.5)$ and $p=0$. The shell is $[.75,1.25]$. Every heading admits a prefix placement at distance $\sqrt{1.25}$ by choosing the shoulder radius perpendicular to the wrist projection. The split 5R model fails a horizontal heading because its distances are only $.5$ and $1.5$. A vertical heading works for both. This is a direct geometry test of when an added axis changes dexterity.

## Codex sequence

1. **Reference controls.** Reproduce the December 12 ball example $(h,a,b,c)=(1,.75,.75,1)$, the inner-hole pair here, the rail in the sources note, and $h=0$ recovery. Use both the analytic extrema and independent source poses. Verify a common rigid transform, length scaling and monotonicity under enlarged prefix domains. Include equality, axis, zero tool and a deliberate wrong-frame mutant on an anisotropic suffix such as B.
2. **Field interface.** In a new module alongside `pointing_families/source.py`, represent the suffix frame, transform chain, query point, direction or roll interval set, witness, evidence type and unresolved domain. Implement one prefix, then two by associativity. A partial sample has no authority to discard an untested prefix. A finite cover can prove fullness if its subsets truly cover the sphere.
3. **General prefix search.** For a fixed request use analytic or interval bounds over prefix boxes. For finite direction cells maintain a set definitely covered and a superset possibly covered, each transported with conservative rotation and translation bounds. A single uncovered direction certified outside every possible box disproves fullness. Split uncertain boxes adaptively. Avoid vertex-only interpolation of Boolean masks. Use nested domains and a fixed split order for replay. Record the chosen prefix for each proved region.
4. **Pointing Lab.** Show the selected distal pose, the sweep of the distal full set, and the combined set. Choose a world-space direction and highlight all admissible prefix angles. Show the opposite pair, overlap, missing cap and $s_*$ failure in section. Toggle the wrist shell hole. Show reachability, directional area, exact fullness, and continuous tracking separately.
5. **Validation.** Start with an analytical control, a forward witness reconstructed from the original seven axes and a brute-force sampled comparator. Promote only after the same rigid frame and task are verified, both controls survive, no alleged full point has a counterexample, and every unresolved region is visible. A sampled IK miss is inconclusive. Preserve the R4–R6 gates for claims about general orientation and self-motion.

## Fair timing experiment

Follow the [source audit](SOURCES_KUMAR.md) for the 2007 task. Run two experiments. In a matched fixed-TCP test every method gets the identical $(p,d)$ or $(p,R)$ query. In the historical regional test each direction $d$ moves the TCP to $p-sd$ for inward normals on a sphere of radius $s$. For a collinear tool this changes the effective offset to $c+s$. Match the roll convention. “One accepted roll” and “every roll” become equivalent only under the free aligned-roll hypothesis.

Use a vectorized direct predicate, a constructive analytic IK baseline, a multi-start numerical pose solver and a cached map. Include the cost of building each map and producing a usable pose when requested. Start with 1,024 seeded target points stratified by interior, contact, outside and cooperative-only, with a separate random validation set. Run the published 200-direction regional setting and nested refinements. Use the same points, accepted residuals, hardware, thread count, warm-up and repetitions. Archive inputs, seed, precisions, exact boundaries, unresolved counts, medians, p95, memory, map size, build time, amortization point and paired accuracy. Separate cold from warm queries and count timeout misses apart from proved exclusions.

For the restricted rotating-prefix model the analytical algorithm uses a bounded number of candidates for each full-point query. That is a computational result. A wall-clock advantage over the 2007 method, over modern IK and over lookup once a map exists are three different empirical hypotheses.
