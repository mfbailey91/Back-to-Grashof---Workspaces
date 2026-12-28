# 03 · RUU and UUR from the physical arm to the atlas

**Decision.** Implement the RUU atlas first. A simple piecewise rule below recovers its physical boundaries and explains a real display omission. Advance UUR in parallel through its exactly solvable sections. Its generic whole-sphere calculation deserves a separate verification milestone. Both should keep the same controls, units and evidence labels as URU.

This chapter audits `codex/pointing-six-families` at `c48dfd9ef38c2e7bb345f313b107a472b17e2d2a`. Paths refer to that tree, with `lab` standing for `docs/paper/interactive/pointing_lab`. The derivations in sections 2–4 are **proposed analytical results from this review**. They have preliminary checks below and await production implementation and formal review. No production solver, frozen trace, figure or gate was changed.

## 1. What is already there

All three sources use the home tool axis \(+x\), links along local \(+x\), lengths \(a,b>0,\ c\ge0\), unrestricted physical revolutes, and no collision model. Let \(p\) be the target, \(d\) a unit heading, \(w=p-cd\) the wrist, \(k=+z\), \(r=\operatorname{hypot}(p_x,p_y)\), \(z=p_z\), and \(\rho=\|p\|\). FULL means every heading has at least one assembly at this fixed point. PARTIAL requires at least one attained and one excluded heading. NONE means unreachable. UNKNOWN records an undecided calculation.

| Family | Home axes at the three successive centers | Fixed-position parent → frozen-azimuth child | Status in the baseline |
|---|---|---|---|
| A · URU | \(zy\mid y\mid zy\) | \(S_vURU \to U_vURU\) | Exact radial intervals, affine normalized sectors, independent source and measured controls |
| B · RUU | \(z\mid zy\mid zy\) | \(S_vRUU \to U_vRUU\) | Exact finite meridional test, quartic section with guarded fallback, sampled spatial boundaries |
| C · UUR | \(zy\mid zy\mid y\) | \(S_vUUR \to U_vUUR\) | Exact direction equation with guarded numerical lifts, exact position shell, whole-sphere bounds and unresolved cells |

The order of the axes within each joint matters. B has two parallel proximal axes separated by \(a\). C has parallel distal hinges separated by \(b\). A different attachment geometry can invalidate the analysis even when the same three letters describe it.

The user-visible starting point matters. The earlier A–D prototype was followed by `37f2cca` and the six-family work. In the reviewed tree, `lab/v2.html?family=B` and `lab/v2.html?family=C` already have a robot, a decomposition, saved motion, a sphere, directed sections, normalized cuts, overlays and exports. `lab/workspace_atlas/families.html?family=B` and its C counterpart each offer ten example queries and plates. Preserve these. Three gaps remain.

1. **Geometry.** In `families_atlas.js`, `build` colors B/C length-envelope faces by triangle centroids with subdivision 5, cut planes with 14, and `pathData` colors 144 normalized arm-line intervals at midpoints. Their target markers query the direct classifier separately. These views cannot identify a contact that falls between samples. B's nominal analytical workspace display contours a 40 × 80 meridional grid, refining crossing edges 23 times. An isolated ring need never produce a crossing.
2. **Whole-sphere evidence.** The checked-in C map at \((1,1,0.5)\) has 174 FULL, 2,710 PARTIAL, 2,434 NONE and 1,818 UNKNOWN terminal cells of differing sizes. Unresolved swept volume is \(83949\pi/16000\) in cubed model units. This covers whole cells and can include unreachable points. A cell count fraction would misrepresent the volume. Other lengths use bounds. A meridian containing the target and vertical can be fully feasible even while some off-plane headings fail.
3. **Component evidence.** Both B and C full-control ray pairs returned. Both partial pairs were open at the run budget. On the saved one-degree grid with a 0.05 rad support radius, B partial missed 0 of 235 feasible bins and picked up four infeasible bins by proximity. C partial missed **124 of 339** feasible bins. No recorded B/C pose was rejected by the direction check. The C deficit could arise from the finite run, other components, or both. It measures the rays on one section. It cannot establish a hole in the ideal workspace.

**Traceable sources.** Read `docs/theory/POINTING_FAMILIES_BD.md`, `POINTING_FAMILY_C.md` and `POINTING_FAMILIES_LEAVES.md` in that same directory. Consult `results/pointing_families/{REVIEW.md,PARITY_REVIEW.md,leaves/section_comparisons.json}` and `lab/{FAMILY_PARITY_METHODS.md,workspace_atlas/FAMILY_MESHES.md}`. The executable chain is `src/grashof_workspace/pointing_families/{source.py,c.py,leaves.py}` and `lab/families_{source,bd,c,sections,atlas,workspace,lab}.js`. Use source FK as an independent check of poses.

## 2. RUU admits a direct piecewise atlas

For a point with cylindrical coordinates \((R,Z)\), write

\[
D_\pm(R,Z)=\sqrt{(R\pm a)^2+Z^2}.
\]

The first revolute moves the first U around a horizontal circle of radius \(a\). Its distance to that point traverses \([D_-,D_+]\). Each unrestricted U can direct its downstream segment anywhere in its own frame. This proves two useful equivalences.

* A requested heading is feasible iff \(D_-(R,Z)\le b\le D_+(R,Z)\) at its wrist.
* Position \(p\) is reachable iff \(D_-(r,z)\le b+c\) and \(D_+(r,z)\ge |b-c|\). Indeed the possible distances to the first U must intersect the distal two-link shell.

### Proposed full test

\[
\begin{aligned}
r\ge c:\quad &D_-(r,z)+c\le b,\qquad D_+(r,z)\ge b+c.\\
r<c:\quad &z=0,\qquad b^2=a^2+c^2-r^2,\qquad r\le a .
\end{aligned}
\]

**Proof for \(r\ge c\).** Project the wrist sphere \(\|w-p\|=c\) into the \((R,Z)\) half-plane. A projected wrist satisfies \((R-r)^2+(Z-z)^2\le c^2\le(R+r)^2+(Z-z)^2\) by varying wrist azimuth. The second inequality is automatic here. The projection is the complete disk centered at \((r,z)\) of radius \(c\). Its maximum distance to \((a,0)\) is \(D_-+c\), and its minimum distance to \((-a,0)\) is \(D_+-c\). The bounds include tangencies, \(r=c\), and the zero-tool case.

**Proof for \(r<c\).** The wrist sphere meets the axis at heights \(z\pm\sqrt{c^2-r^2}\). At both points the entire base circle is equidistant, so both squared distances must equal \(b^2\). Subtracting forces \(z=0\), giving the stated equality. Rotate the target to \((r,0,0)\). The remaining wrist test becomes

\[
\left|\|w\|^2+a^2-b^2\right|=|2r w_x|\le 2a\sqrt{w_x^2+w_y^2}.
\]

It holds everywhere if \(r\le a\). Conversely the sphere contains a nonaxial wrist on the \(x\)-axis, requiring \(r\le a\). The origin is allowed when \(b^2=a^2+c^2\).

**An omitted feature one can reproduce.** With \((a,b,c)=(5,7,5)\) the full set consists of **two circles** at \(z=0\), \(r=1\) and \(r=7\). The inside branch gives \(r=1\). The outside branch requires \(D_-\le2\) and \(D_+\ge12\). Since \(D_+\le D_-+10\), equality forces \((7,0)\). Both sets have zero volume. On the equatorial arm line the existing query at \(p=(1,0,0)\) says FULL while the trajectory supplies **zero FULL pieces and zero contact markers**. The display has lost exactly the interesting behavior. Keep the original oracle as the regression reference.

### Construct the atlas without contour searches

Keep \((a,b,c,r,z)/s\), \(s=a+b+c+\rho\), plus the signed inclination \(\iota=\operatorname{atan2}(z,r)\) when defined. The ordered four-radius glyph uses \((a,b,c,\rho)/s\). The extra inclination indexes the section. The origin needs its own status. Varying \(\rho\) on a fixed ray gives \(D_\pm^2=\rho^2\pm2a\rho\cos\iota+a^2\). Generate candidate events from

* reach boundaries \(D_-=b+c,\ D_+=|b-c|\),
* ordinary full boundaries \(D_-=b-c\) when \(b\ge c\), \(D_+=b+c\),
* the switch \(r=c\), the exceptional equality at \(z=0,\ r<c\), and \(\rho=0\).

Solve the quadratics, retain each valid nonnegative root, re-evaluate the original inequalities at every root and interior interval, and keep isolated successes as points. Handle an identically satisfied boundary explicitly. Map each event to \(\rho/s\). Revolve circle arcs, contacts and exceptional rings in physical coordinates. On a fixed-inclination length cut the squared boundaries are conics with sign and domain guards. Clip against the ordered envelope, including equality strata. Exact predicates can have tessellated displays. Store their analytical boundaries and display tolerances separately.

## 3. UUR reduces to a scalar compatibility condition

For each requested heading define \(W=\|w\|\). A triangle requires \(|a-b|\le W\le a+b\). For \(W>0\) set

\[
h=\frac{W^2+a^2-b^2}{2aW},\quad s_u=\sqrt{1-h^2},\quad
u=h\hat w+s_u(e_2\cos\phi+e_3\sin\phi).
\]

Here \(u\) is the upper-link direction and \((\hat w,e_2,e_3)\) is orthonormal. The final two parallel hinges require a common plane. The existing C derivation gives

\[
g=k\cdot V,\qquad V=(I-uu^\mathsf T)[(w-au)\times d].
\]

A solution exists iff \(g\) vanishes somewhere on the triangle circle. At vertical \(u\), free yaw permits the required plane. At \(W=0\), equal proximal lengths are necessary and \(u=d\) works. At \(s_u=0\), test the singleton directly. For a fixed heading the existing code isolates roots of a trigonometric polynomial of degree two with bounded half-angle charts and verifies the physical lift. Its guarded failure can return UNKNOWN.

For all headings a necessary radial envelope is \(|\rho-c|\ge|a-b|\) and \(\rho+c\le a+b\). The entire envelope works on the vertical axis by a coplanar construction. Position reachability alone is the ordinary three-link shell, by choosing the elbow yaw zero and putting the arm into the target meridian. At the origin, test \(c\in[|a-b|,a+b]\) directly.

### Proposed reduction A · The equator is the hardest inclination at fixed radius

Fix \(\rho>0\) and the angle between \(p,d\). For a noncollinear pair choose \(e_2\) in their plane so \(d=\alpha\hat w+\eta e_2\), \(\eta>0\), and \(e_3=\hat w\times e_2\). Put \(t=\cos\phi\). Direct expansion gives

\[
G(t)=e_3\cdot V=(W-ah)\eta +a s_u\alpha t-W\eta s_u^2(1-t^2).
\]

Under reflection of \(u\) in this plane the two in-plane components of \(V\) reverse and \(G\) stays fixed. If \(G(t)=0\) at any \(t\in[-1,1]\), the two reflected values of \(V\) are opposites. For **any** choice of \(k\), continuity then gives a zero of \(g\). At a coincident reflected point \(V=0\) already. If \(G\) has no root, choose \(k=e_3\). The target and heading are both horizontal and this heading fails. Collinear pairs satisfying the shell always allow a meridian construction.

Consequently every horizontal heading at a horizontal target is a sufficient and necessary test of full pointing there. Passing that test proves full pointing at **every** target of the same radius. It is the complete continuum of horizontal headings that matters. Testing only outward and inward headings misses the hinge obstruction.

For an implementable test scan the scalar \(\mu=\hat p\cdot d\in[-1,1]\) symbolically or with validated bounds. Use \(W^2=\rho^2+c^2-2\rho c\mu,\ \alpha=(\rho\mu-c)/W,\ \eta=\rho\sqrt{1-\mu^2}/W\). At each value the maximum of \(G\) occurs at an endpoint and the minimum at an endpoint or its interior vertex. Test \(\min G\le0\le\max G\). Isolate changes of the endpoint signs, vertex admission and vertex sign. Retain guards before squaring, check repeated roots and \(W=0\), and use the original expressions at every event. A finite heading grid can falsify fullness with a verified exclusion. It cannot certify this universal inequality.

**Inclination ordering.** For an excluded direction with a valid triangle, choose the sign of \(k\) so that \(k\cdot V>0\) everywhere. The preceding reflection implies \(G\) has strict constant sign. Choose the corresponding sign of \(e_3\) so that it also separates all \(V\). Normalized positive interpolation between the two unit normals remains strictly separating and ends at a normal perpendicular to \(p\). Its absolute dot product with \(\hat p\) attains every intermediate value. Rotating the entire pair relative to the physical vertical and allowing either sign of \(k\) realizes an exclusion at every smaller absolute inclination. A failed triangle already excludes a direction at every inclination. Hence inside the envelope the full targets on each sphere form **closed polar caps**, possibly the entire sphere or only the poles. Closedness follows from compactness of the unrestricted joint torus and intersection over fixed headings. Outside the envelope the full set is empty. These symmetries need fresh justification with limits.

### Proposed reduction B · An exact zero-tool control for C

When \(c=0\), \(w=p\) is fixed as \(d\) changes. Rotate \(p=(r,0,z)\). A single heading \(d=e_y\) is decisive. To see why, write \(g=d\cdot m(u)\), \(m(u)=[k-(k\cdot u)u]\times(p-au)\). Reflect the triangle solution across the \(xz\) plane. As a cross product, \(m\) reverses its \(x,z\) components and keeps \(m_y\). At a root for \(e_y\), the two vectors are opposite. Continuity proves feasibility for every \(d\). Necessity is immediate.

For \(\rho>0\) put \(R=r/\rho,\ Z=z/\rho\), choose the triangle basis \((Z,0,-R)\) and \(e_y\) perpendicular to \(\hat p\), and let \(t\) be the coefficient of the first basis vector after dividing by \(s_u\). The decisive quadratic is

\[
g_y(t)=R(\rho-ah)+s_u Z(\rho h-a)t-\rho s_u^2 R t^2.
\]

At a collapsed triangle use the constant value. The range must contain zero. For \(a=b\) the maximum is nonnegative because \(g_y(0)=R\rho/2\). The minimum is at an endpoint and equals

\[
R\rho\left(\frac{\rho^2}{4a^2}-\frac12\right)-s_u |Z|\left|\frac{\rho^2}{2a}-a\right|.
\]

It is nonpositive through \(\rho=\sqrt2a\). Above that radius cancel the positive common factor and square the remaining nonnegative comparison. Including the origin and the outer contact gives

\[
\boxed{\quad \rho\le\sqrt2a\quad\text{or}\quad \rho^2\le2a|z|.\quad}
\]

This is a central ball plus two radius-\(a\) balls centered at \(\pm ak\). At \(\rho=2a\) only the poles are full. At \(a=b=1\) the baseline whole-sphere classifier returns UNKNOWN at equatorial radii \(1,\sqrt2,1.6\). The proposed results are respectively FULL, FULL and PARTIAL. This is a tractable first C atlas with a visually distinctive test of the new renderer.

## 4. Candidate solver for the remaining positive-tool polar boundary

This is the exploratory part of C. The point of solving for an angle at each radius is that a single scalar boundary can replace a grid across height and radius. Keep the existing bounds as controls and fallbacks.

For fixed \(\mu\) with strict-sign \(G\), write \(\hat p=X\hat w+Ye_2\), where \(X=(W+c\alpha)/\rho,\ Y=c\eta/\rho\), and \(\ell=-Y\hat w+Xe_2\). In the frame \((\hat p,\ell,e_3)\), the components of \(V\) are \((\sin\phi\,A(t),\sin\phi\,B(t),G(t))\), with

\[
F=s_u\eta(a-hW),\quad H=-s_u(a\alpha+s_u W\eta t),\qquad
A=FX+HY,\qquad B=HX-FY .
\]

For \(z\ne0\), scale the physical vertical to components \((1,\nu,N)\). Freedom to rotate the heading about \(p\) gives \(\nu^2+N^2=(r/z)^2\). Both signs of \(\sin\phi\) must have the same strict sign of \(g\) for an exclusion. This leads to the decision

\[
\text{some heading at this }\mu\text{ fails}\iff
(r/z)^2 >
\min_{\nu\in\mathbb R}\left[
\nu^2+\max_{-1\le t\le1}
\frac{(1-t^2)(A(t)+\nu B(t))^2}{G(t)^2}
\right].
\]

Indeed the condition is \(|N G(t)|>\sqrt{1-t^2}|A(t)+\nu B(t)|\) throughout. Compactness and strict sign of \(G\) justify division and the strict maximum test. The outer variable \(\nu\) has a coercive strictly convex objective. For any fixed \(\nu\), evaluate endpoints and all stationary candidates of the rational inner function, treating constant and zero functions directly. Bracket the minimum using the value at zero, then use validated bounds. A local numerical minimum alone supplies no proof of full pointing. Equality needs special treatment because an attained zero is feasible.

The global threshold is the infimum over the strict-sign \(\mu\) intervals. An empty collection imposes no restriction. Check the shell first, then handle collinearity, collapsed triangles, poles and equator separately. Near disappearing strict-sign intervals avoid dividing by an almost-zero \(G\) without a certified lower bound. For a claimed failure reconstruct \(d\), enclose the original \(g\) over its circle with a strict sign, and supply a reachable alternative heading. For claimed fullness cover all \(\mu\) intervals with verified lower bounds or another proof. Keep the residual band UNKNOWN until then. A useful intermediate release can publish lower and upper cap angles with their certified and unresolved volumes.

## 5. Implementation sequence for Codex

Each row is a separately reviewable change. Start from the six-family source or a verified descendant. Use new evidence directories. Keep the checked-in map, traces and manifests intact.

| Change | Implementation and deliverable | Exit check |
|---|---|---|
| 03.1 · Baseline | Replay the focused tests below. Capture the A/B/C tabs at identical lengths, Cartesian point, heading and camera. Record version, CSS viewport, scale, query and each panel's evidence type. Add the two-circle and C zero-tool examples as tests of current behavior. | Reproduce the B omission and C UNKNOWNs. Preserve B/C partial trace dispositions. |
| 03.2 · B | Add a Python reference in `src/grashof_workspace/pointing_families/b_atlas.py` and a shared browser boundary module. Use signed guards for the piecewise rule and emit labeled intervals, isolated points and revolved rings. Keep `families_bd.js` as a comparator until review. | Reproduce both rings at \((5,7,5)\), the origin at \((3,5,4)\), \(r=c\), \(c=0\), and the nominal full equatorial interval \([0.7,1.3]\) at \((0.5,1,0.2)\). Check \(p=(0,0,0.8)\) is partial at those nominal lengths. Verify scaled, reflected and azimuth-rotated copies. |
| 03.3 · C exact sections | Add `c_sections.py` and matching browser fixtures. Implement zero-tool quadratic, equal-length union of balls, equatorial scalar test and axial cases. Store each direction exclusion with sign bounds. | Include \(W=0\), triangle contacts, vertical upper links, repeated roots, both half-angle chart seams and \(c\downarrow0\). Check a true positive, a true negative and exact equality for each family of formulas. |
| 03.4 · C cap campaign | First use the committed \((1,1,0.5)\) rational map. Independently compare the cap prediction with direct off-axis directions, analytic excluded headings and verified poses. Extend only after that comparison to unequal lengths and near-contact cases. | Report signed discrepancies, known and unresolved angular intervals, old and new certified volumes over the same domain, cell sizes and runtime. Any conflict with a prior certificate triggers a saved counterexample and root-cause review. Never turn grid consensus into FULL. |
| 03.5 · Pointing Lab | Amend `families_atlas.js`, `families_workspace.js`, `families_panels.js`, `families_lab.js` and gallery provenance. Add continuous inclination control at fixed radius, equator and pole presets, linked event table and physical markers. Use the same target crosshair in the arm, workspace, sphere and normalized cut. | A click on either B contact reaches its exact query. A C equality or unresolved band agrees across views. Export lower-dimensional curves separately from solids. Screen checks include mobile, print, offline reload and an edit that clears saved replay. |
| 03.6 · Measured reconstruction | Use the existing C partial section first. Pick one missed interior heading with a verified pose. Lift it independently into the frozen child, check closure and rank, then trace both ways with explicit step, memory and time bounds. Compare in physical state space to both old rays. Record a new ledger. | Report the new pose and ray evidence, exact sampled errors, new and remaining missed bins, proximity-only hits and return reasons. A newly covered bin does not establish disjoint components. Keep reconstruction separate from the all-assembly atlas. |

**Common output contract.** Each exported query carries source axis signature, family, ordered lengths, Cartesian target and requested direction, dimensional scale, normalized coordinates, inclination or origin flag, azimuth convention, status, proof method, tolerances and unresolved bounds. Each geometry feature records dimension, endpoints and inclusion, generating event, model units and display resolution. Each child replay additionally carries frozen \(\lambda\), frame convention, source and leaf identities, residuals, rank and ray disposition. Preserve source joint order and branch metadata for part 4. A single displayed pose cannot answer a joint-limit query.

**What makes these tabs comparable.** Use matched questions rather than identical pictures. At the same \(\rho\), toggle between equator and pole while the four-radius glyph remains stationary. B can lose fullness toward the pole. C can gain it. In a second comparison lock \((a,b,c)=(1,1,0.5)\), \(p=(1.99-56/113,7.5/113,0)\), \(d=(-112,15,0)/113\). A is full. C reaches the point while excluding that heading by a strict positive compatibility bound. Show the failed request, its exclusion, and the alternative pose in clearly differentiated states. A third comparison overlays C's current measured trace and the direct section, reporting the 124 missed bins. Those three demonstrations communicate the architecture, the obstruction and the scope of measurement.

## 6. Reproducibility and current checks

From the six-family checkout with Node available, run

```sh
lab=docs/paper/interactive/pointing_lab
node "$lab/check_families_atlas.cjs"
node "$lab/check_families_sections.cjs"
```

Both passed in this review with Node v24.24.0, including the existing 34,290 deterministic direction comparisons. For implementation, also run the Python family tests, the mesh and leaf checks, then recorded browser poses through independent FK.

```sh
PYTHONPATH=src python -m pytest tests/test_pointing_families_*.py
node "$lab/check_family_workspace.cjs"
node "$lab/check_families_leaves.cjs"
out=$(mktemp -d)
node "$lab/check_families_browser.cjs" "$out"
PYTHONPATH=src python scripts/verify_pointing_family_browser.py "$out/browser-poses.json"
```

The following **new review probe** uses only the existing JS modules. It checks the B formula against the finite extrema, inspects the B trajectory and checks predictions for C against the existing directional solver. The last loop requires a horizontal success to survive three heading rotations about \(p\). A horizontal failure is tested only in the horizontal plane. These are numerical comparisons with separate formulas built on the same physical model. They do not establish implementation correctness for all inputs.

```sh
cd docs/paper/interactive/pointing_lab
node - <<'NODE'
const assert=require("node:assert/strict");
require("./families_source.js");
const {PointingFamiliesB:B}=require("./families_bd.js");
require("./families_c.js");
const C=globalThis.PointingFamiliesC, atlas=require("./families_atlas.js");
let bcount=0,cCount=0,unknown=0,fail=0;
for(let a=1;a<=5;a++) for(let b=1;b<=7;b++) for(let c=0;c<=5;c++)
for(let i=0;i<=36;i++) for(let j=-12;j<=12;j++){
  const r=i/2,z=j/2,L=[a,b,c],p=[r,0,z],lo=Math.hypot(r-a,z),hi=Math.hypot(r+a,z);
  const reach=lo<=b+c && hi>=Math.abs(b-c);
  const full=r>=c ? lo+c<=b && b+c<=hi : z===0 && r<=a && b*b===a*a+c*c-r*r;
  assert.equal(B.classify(L,p).kind,full?"FULL":reach?"PARTIAL":"NONE");
  bcount++;
}
const q={family:"B",lengths:[5,7,5],p:[1,0,0]};
const m=atlas.build(q,B);
console.log("B",bcount,m.classification.kind,m.trajectory.pieces.filter(x=>x.kind==="FULL").length,m.trajectory.contacts.length);
for(let i=0;i<=20;i++) for(let j=-20;j<=20;j++){
  const p=[i/10,0,j/10],n=i*i+j*j;
  const full=n<=200 || n<=20*Math.abs(j);
  for(let l=0;l<17;l++){
    const z=(l-8)/8,R=Math.sqrt(1-z*z),s=2.4*l;
    const d=l===0 ? [0,1,0] : [R*Math.cos(s),R*Math.sin(s),z];
    if(!full && l!==0) continue;
    const f=C.direction([1,1,0],p,d).feasible;
    if(f===null) unknown++; else if(f!==full) fail++;
    cCount++;
  }
}
console.log("C",cCount,unknown,fail);
let hcount=0,hu=0,hfail=0;
for(const [a,b,c] of [[1,1,.5],[1,1,.2],[1,.8,.3],[.5,1,.2],[1,1,1.7]])
for (let i=1;i<=36;i++) for(let j=1;j<=83;j++){
 const r=i/20,u=Math.cos(j*Math.PI/84),v=Math.sin(j*Math.PI/84);
 const W=Math.hypot(r-c*u,c*v); if(W<Math.abs(a-b)||W>a+b)continue;
 const h=(W*W+a*a-b*b)/(2*a*W),s=Math.sqrt(Math.max(0,1-h*h)),x=(r*u-c)/W,y=r*v/W;
 const A=W*y*s*s,B=a*s*x,D=(W-a*h)*y-A;
 const Q=t=>A*t*t+B*t+D;
 const values=[Q(1),Q(-1)]; if(A>0 && Math.abs(B)<2*A)values.push(Q(-B/(2*A)));
 const yes=Math.min(...values)<=0 && Math.max(...values)>=0;
 for (const az of yes?[0,.3,1.1,2.1]:[0]) {
   const d=[u,v*Math.cos(az),v*Math.sin(az)];
   const f=C.direction([a,b,c],[r,0,0],d).feasible;
   if (f===null)hu++;else if(f!==yes)hfail++;
   hcount++;
 }
}
console.log("C horizontal",hcount,hu,hfail);
NODE
```

| Probe | Result observed |
|---|---|
| B integer lengths and half-unit target grid | 194,250 classifications matched. Two-circle fixture gave FULL at the marker, 0 full trajectory pieces, 0 contacts. |
| C equal lengths, zero offset | 7,853 comparisons, 5 unresolved, 0 disagreements among decided cases. The five unresolved headings were \(+y\) at \((1.2,0,\pm1.6),(1.6,0,\pm1.2),(2,0,0)\), all on the straight-arm contact. |
| C horizontal quadratic and rotations, positive offsets | 40,641 comparisons, 0 unresolved, 0 disagreements. This probe leaves the general minimax classifier in §4 for separate verification. |

**Additional exploratory check.** Run `PYTHONPATH=src python docs/pointing_program/c_polar_probe.py` from the reviewed source tree with this package installed. With seed 914 we obtained 75 eligible cases in 173 draws plus the known partial-control angle. The source predicate accepted 912 headings at 0.95 times the estimated critical radius-to-height ratios and rejected 76 predicted exclusions at 1.05 times those ratios. No unknowns or disagreements occurred. These directional checks probe the fixed-angle threshold away from equality. Neither exact boundary location nor whole-sphere sufficiency for generic positive offsets was numerically certified.

## Implementation status · 16 December 2026

The [Work 03 release](../../results/pointing_program/03_family_atlases/2026-12-16_work03_release/manifest.json)
passes the Python and DOM-free browser boundary source for B and the exact C
sections in 03.3. It preserves the old 144-cell renderer miss: the direct B
query is FULL at the two contacts while the sampled arm line emits neither
ring. The new point predicate retains Cartesian decimals as exact quadratic
surds; analytical ray roots remain explicitly numerical near multiple events.

03.4 is not certified. Its smallest unresolved C case is a generic
positive-tool off-axis target in the residual cap band; resumption needs a
validated $\mu$-interval root cover and inclination minimax with strict-sign
checks on the original expression. Lab integration and reconstruction remain
skipped, and measured returns remain `NOT_RUN`.
