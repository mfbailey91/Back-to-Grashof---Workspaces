# 05 · Where the planar Grashof criterion lives

**Research question · Bailey Extension to the Grashof Criterion**
Working name for the conjecture. The following argument establishes three specific planar embeddings, a classification of their designated output, and limits on transferring that classification. Priority and generality remain open.

## The answer in the parameter plot

The source model fixes the yoke angles. A universal joint contains two intersecting perpendicular axes. No choice of the four center distances can turn those two axes parallel. There is a better route. Hold one coordinate of each U fixed so that the **moving** axes are parallel. The other coordinates then execute an ordinary planar four-bar inside the spatial mechanism. This is a restriction in configuration space. A family of such restrictions projects onto the existing ordered length plot.

For A, an unusually strong fact makes the plot look simple. Let $g=\|P\|$, fix a plane through $O,P$ and the vertical, and call its direction circle $C$. For the actual URU axes,

$$
\text{full planar terminal heading on }C
\quad\Longleftrightarrow\quad
|g-c|\ge |a-b|,\quad g+c\le a+b
\quad\Longleftrightarrow\quad
\text{full spatial pointing at }P .
$$

Both directions parallel and antiparallel to $P$ belong to that plane. They attain the extreme wrist distances over the entire sphere. Every intermediate distance is reachable and the distal U covers every heading. This proves the second equivalence. It also explains why the **entire designated planar region** recurs in A's four-length space. Searching for a narrow planar band in that particular plot would miss the result. An arbitrary fixed longitude need not contain $P$.

## Constructing the four revolutes

Use the ordered axes and group slots in `src/grashof_workspace/pointing_families/source.py` at c48dfd9. Coordinates below are physical source angles. Let $e_r=(\cos\lambda,\sin\lambda,0)$, $e_t=(-\sin\lambda,\cos\lambda,0)$ and $k=e_z$. The fourth active R is the virtual hinge at $P$. Select the fixed target in the indicated plane.

| Source | Frozen child | Hold fixed | Moving physical angles | Plane and common axis |
|---|---|---|---|---|
| A · URU | UURU | $q_1=\lambda,\ q_4=0$ | $q_2,q_3,q_5$ | $e_r,k$ about $e_t$ |
| B · RUU | URUU with rotated task frame | $q_3=q_5=0$ | $q_1,q_2,q_4$ | $x,y$ about $k$, so $P_z=0$ |
| C · UUR | UUUR | $q_1=\lambda,\ q_3=0$ | $q_2,q_4,q_5$ | $e_r,k$ about $e_t$ |

In each row the successive link headings are the cumulative sums of the three moving angles, along local $+x$. Write their total as $\theta$. In A and C, $d=e_r\cos\theta-k\sin\theta$ and $V=R(q)R_y(\pi/2)=R_z(\lambda)R_y(\theta+\pi/2)$. Thus $\beta=\theta+\pi/2$ and virtual spin $\alpha=0$. A reverse traversal of the virtual joint negates the corresponding increments. B has $d=(\cos\theta,\sin\theta,0)$. Its horizontal circle meets an ordinary world meridian in only two antipodes. Choose the right-handed frame $H=[e_y\ e_z\ e_x]$. Then $V=R_z(\theta)R_y(\pi/2)=H R_y(\theta)R_z(-\pi/2)$. In this frame $\beta=\theta$, $\alpha=-\pi/2$. Hash the frame and create a new child. Reusing a saved B meridian with a relabeled angle would invalidate the experiment.

For any requested in-plane direction, the wrist $w=P-cd$ must lie between radii $|a-b|$ and $a+b$ by the triangle inequality, regardless of assembly. If it does, intersect the two planar circles about $O$ and $w$ with radii $a,b$. Either intersection supplies the elbow, and the last active hinge realizes $d$. When $w=0$ the circles coincide if $a=b$, otherwise no intersection exists. This proves **equality of the in-plane direction sets**, including partial arcs, between the restricted planar mechanism and the unrestricted source in all three rows. It says nothing about equality of pose sets.

## Which Grashof question?

Take positive lengths with cyclic order $g,a,b,c$ and fixed ground $g$. The terminal heading differs from the direction of the link seen from $P$ by a constant half-turn. Let $s,l$ be the shortest and longest lengths and define $G$ as the sum of the two remaining lengths minus $s+l$. Keep polygon assembly $2l\le a+b+c+g$ and equality flags separate.

* Classical Grashof asks about rotatability somewhere in the chain. A strict positive index permits a crank for a suitable inversion.
* Here the moving link of interest is $c$ relative to $g$. At positive lengths its pointwise full heading is equivalent to $G\ge0$ **and a shortest member in the pair $\{g,c\}$**, including ties. If $g$ alone is shortest the ground gives the double-crank inversion. If $c$ alone is shortest it is the crank.
* Winding, smooth traversal on a specified circuit and nonsingular actuation each require more information. Keep the collinear change points visible at equality.

**Proof of the role test.** Sort the pair $(g,c)$ into $m\le M$ and $(a,b)$ into $x\le y$. The two interval tests say $M+m\le y+x$ and $M-m\ge y-x$. Together they imply $m\le x$. Under that ordering, when $M\ge y$ the first is Grashof and the second follows automatically. When $y\ge M$ the second is Grashof and the first follows automatically. This also proves the converse. A zero virtual ground or zero tool offset has a well-defined heading test via the wrist formula, but no ordinary positive four-bar inversion.

Swap roles in $(a,b,c,g)=(1,0.8,0.3,0.7)$ and $(0.3,0.8,1,0.7)$. Both have $G=0.2$. The former passes both margins. The latter has $|g-c|=0.3<0.5$ and $g+c=1.7>1.1$. It fails two ways despite the identical unordered lengths.

**A stronger statement in the strict interior.** Choose either triangle sign once and let the terminal heading make one revolution. The two-circle intersections remain distinct, $w$ stays nonzero, and the solutions depend continuously on the unit heading. Taking the relative directions of the successive links gives joint variables on circles without requiring a globally continuous principal angle. The configuration returns modulo full turns and the terminal heading has degree one up to the traversal convention. This constructs an explicit closed motion. Other configurations can join that motion at spatial rank losses.

## Where the transfer breaks

**A, arbitrary plane.** If a great circle has unit normal $n$, put $h=\sqrt{g^2-(n\cdot P)^2}$. Its squared wrist distances span $g^2+c^2\pm2ch$. At $(1,.8,.3)$ with $P=.3e_x$, the plane normal to $P$ gives one constant radius $\sqrt{.18}$, while the missing $+x$ request needs radius zero. Same lengths, different frozen plane, different answer.

**B, horizontal target.** At $g=r\ge c$, the meridional disk in part 03 gives $|r-a|+c\le b\le r+a-c$. These inequalities rearrange to the planar pair for $r\ge c$. At $r<c$, B additionally requires $r\le a$ and $b^2=a^2+c^2-r^2$. Take $(1,1,.5)$ and $P=(.25,0,0)$. Both planar margins are positive. The request $d=(1/2,0,-\sqrt3/2)$ puts $w$ on the vertical axis. Its squared distance to every shoulder center is $19/16$, while $b^2=1$. This is an exact omitted direction with the whole horizontal circle present.

**A, that same control.** The sphere is full, yet the planar branch can pass through a spatial singularity. Differentiate $(p,n\cdot d)$ with $n=e_t$ at the planar lift. The two out-of-plane columns $q_1,q_4$ give rows $(r,c\cos q_5)$ and $(d_r,\cos q_5)$ in the transverse position and direction equations. Their determinant is $(r-cd_r)\cos q_5$. It vanishes for the request above, even though the planar triangle is strictly nondegenerate. A regular continuation solver may stop on a perfectly good explicit planar motion.

**C.** At an axial target every direction is in a compatible vertical plane, so the planar test suffices for all headings. Away from the axis it is necessary. Use $a=b=1,c=.5$, $P=(1.99-56/113,7.5/113,0)$. The vertical plane containing $P$ supplies a full planar circle with both margins positive. C excludes the horizontal direction $(-112,15,0)/113$ by the strict polynomial sign bound in `docs/theory/POINTING_FAMILY_C.md`. A accepts it. The missing variable is the disposition of the axes relative to the requested plane.

These cases defeat the proposal that four lengths alone decide every marked spatial output. A broader program can classify the image of a selected joint or output on each regular circuit. For a compact smooth one-dimensional circuit the image under a continuous circle-valued output is a point, an arc or the whole circle. A nonzero degree forces the whole circle. A motion that goes all the way around and retraces can have degree zero, so the reverse implication needs additional hypotheses.

## Codex sequence

1. Start with the supplied `verify_controls.py`. Emit one ordered record per test with $G$, inversion, both margins, assembly, contact, target plane, spins and frame. Compare against the project's planar oracle after explicitly mapping its cyclic roles. Include equal shortest ties, all four inversions, the origin and zero offset.
2. Add an arbitrary oriented section frame to the direct layer first. Preserve the old world frame and both chart signs. Integrate B's equator in the closure exporter only with a new geometry identity. Test $H^TH=I,\det H=1$, both poles, seam, source FK, reverse virtual transition and the tangent rank along both planar lifts. Store planar winding separately from numerical return.
3. Show the ordered four-length domain, the fixed-arm line and a linked $c$ versus $g$ cross-section at fixed $a,b$. Distinguish unassemblable, non-Grashof, other inversion, designated full, and contacts. Overlay sphere failure and one explicit missing vector. A tilted circle uses its own feasibility test. It loses the planar-embedding label unless the axis restrictions hold.
4. Falsify length-only transfer by holding center distances fixed and varying one yoke clock or offset, then one chart normal. Reconstruct the frozen mechanism at each new geometry. Check which variations are only gauge changes. For every numerical trace record physical return, signed lifted change, rank loss, unvisited components and unresolved arcs. A new rank loss terminates regular-component claims there.
5. Exit when all three embeddings reproduce planar source poses, the two sphere counterexamples survive, and the marked vs unmarked plot agrees with an independent role classifier off and on equality. The universal criterion stays open. One off-plane exclusion is already sufficient to reject an unrestricted length-only rule.

## Literature boundary

See the [planar inversion and validity conventions](https://www.mechref.org/dyn/four_bar_linkages_applications/), [spherical classification with supplementary arcs](https://doi.org/10.1016/0094-114X(84)90061-2), [Ogawa, Funabashi and Hayakawa on spatial driving-link rotation](https://doi.org/10.1299/jsme1958.11.180) and [Lin and Duffy on special three-Hooke TTTR mechanisms](https://doi.org/10.1115/1.3259000). Compare virtual-link analysis by [Dai and Shah](https://doi.org/10.1016/S0094-114X(02)00118-0). These are antecedents, with varying axes and outputs. Obtain the full TTTR paper and tabulate axis pairs, coupler offsets, freedoms, driven variable and circuit convention before making any priority claim. See the project's December 11 literature check for the original search scope.

## Implementation status · 16 December 2026

The [Work 05 release](../../results/pointing_program/05_planar_slice/2026-12-16_work05_final/manifest.json)
passes the source exit controls: exact marked-role records, immutable oriented
frames, both two-circle signs for A/B/C, frame-bound B children, legacy hash
preservation, source/independent FK agreement and all four transfer
counterexamples. Analytical planar winding is stored separately from measured
return, which remains `NOT_RUN`. The strict C exclusion uses a rationally
certified lower bound of 0.030453.

The parameter-plot UI and yoke/offset continuation remain skipped. The
smallest resume case is one reconstructed non-gauge yoke-clock or axis-offset
variant. It needs independently verified changed geometry plus continuation
return, signed lift, rank-loss, unvisited-component and unresolved-arc
accounting. The universal length-only rule remains open.
