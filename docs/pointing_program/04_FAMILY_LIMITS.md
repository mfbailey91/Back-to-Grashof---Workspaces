# 04 · Joint limits on RUU, UUR and the comparison arms

**Order of work.** Use the independently tested ideal predicates and atlas from item 03. Reuse the physical domain, result types, sphere cells and display conventions from item 02. Derive a separate inverse for each geometry. The first useful deliverables are an exact vertical cut in B and a terminal-hinge test in C. Both make informative controls for a general constrained solver.

This chapter develops new deductions for the explicit five-revolute architectures at `c48dfd9`. All intervals below are independent physical stops. Angles shown in degrees are converted once to radians. Directions refer to the source tool’s $+x$ axis. Each single-joint example leaves the other joints unrestricted.

## B · RUU has an exact height test

Family B places its first universal center at $A(q_1)=a R_z(q_1)e_x$. The forearm has length $b$, and the terminal link runs a distance $c$ along $d$. For $w=p-cd$, write $R=\operatorname{hypot}(w_x,w_y)$, $Z=w_z$. The ideal direction predicate is

$$
(R-a)^2+Z^2\le b^2\le (R+a)^2+Z^2.
$$

The existing derivation is in `docs/theory/POINTING_FAMILIES_BD.md`. For the third physical joint constrained to $I_3$, define

$$
[Z_{\min},Z_{\max}]=\{-b\sin q:q\in I_3\}.
$$

Take the sine extrema at the endpoints and any enclosed odd multiples of $\pi/2$. For a **direction**, add exactly $Z\in[Z_{\min},Z_{\max}]$ to the ideal predicate. For **full pointing**, the answer is

$$
\boxed{p\in W^{\rm full}_{B,\mathrm{ideal}}
\quad\land\quad
Z_{\min}+c\le p_z\le Z_{\max}-c.}
$$

**Proof.** The offset base has no vertical translation. For every ideal base solution the forearm direction $f=(w-A)/b$ has the same $f_z=Z/b$. Local shoulder pitch sets $f_z=-\sin q_3$. The unrestricted shoulder yaw $q_2$ compensates either horizontal sign of $\cos q_3$, and the distal U remains unrestricted. Thus one allowed pitch at that height is sufficient. As $d$ ranges over the sphere, $Z$ spans $[p_z-c,p_z+c]$. Containment gives the stated slab. A union of allowed pitch intervals uses containment in the merged union of their height images.

**Example.** For $(a,b,c)=(0.5,1,0.2)$ the ideal B control $p=(0.8,0,0)$ is full. With $I_3=[-10°,10°]$, both vertical headings fail since $\sin(10°)<0.2$. The horizontal heading $+e_x$ still works with zero shoulder pitch. The point is PARTIAL. In fact the slab is empty for every target in this profile. At the symmetric half-width $\arcsin(0.2)\approx11.53695903°$, the slab is exactly the equatorial plane and both polar contacts are allowed. At $12°$, the same target is FULL and the slab half-thickness is approximately $0.00791169$ in arm units. This is a useful test of whether a mesh loses a thin or zero-thickness region.

**What survives in parameter space.** A symmetric pitch stop leaves the Lab’s axial reduction valid and adds a pair of horizontal planes to the meridional plot. An asymmetric pitch stop shifts the slab. A base-yaw stop generally destroys axial symmetry. Keep the azimuth available even if an individual profile allows eliminating it.

### Extending B beyond the slab

For a connected base interval $I_1$ and no other new stops, intersect the wrist request with the **allowed base arc**. Minimize and maximize

$$
D^2(q_1)=R^2+Z^2+a^2-2aR\cos(q_1-\phi),\qquad
\phi=\arg(w_x+i w_y),
$$

on the endpoints and any available lifts of $\phi$ or $\phi+\pi$. Continuity gives exact feasibility iff $b^2$ lies between the extrema. If $R=0$, $D^2$ is constant. Check each connected interval separately. This direction test still composes exactly with the pitch restriction above when $q_2,q_4,q_5$ are free.

For arbitrary stops and $R>0$, enumerate both base roots $\phi\pm\arccos((R^2+Z^2+a^2-b^2)/(2aR))$ when admitted. Use the factored half-angle form from the B theory at tangencies. Solve both yaw/pitch sheets for $R_z(-q_1)f$, then both wrist sheets in the frame $R_z(q_1+q_2)R_y(q_3)$. Check all physical lifts. At a shoulder pole or axial wrist, solve the free azimuth together with dependent distal angles. A finite representative list can provide witnesses at these strata. Exclusion needs the entire admissible free set.

For a positive numerical cross-check at $12°$, the positive base root, principal shoulder and principal wrist were forward-evaluated on the six axes and 1,000 normalized Gaussian triples from NumPy `default_rng(12)`. The largest absolute pitch was approximately $11.53695903°$. The largest position and direction residuals through the family source FK were each below $5\times10^{-16}$. The exact slab result follows from the proof.

## C · UUR admits a hinge filter on the triangle circle

The existing unrestricted C code is in `src/grashof_workspace/pointing_families/c.py` and `docs/paper/interactive/pointing_lab/families_c.js`. The derivation in `docs/theory/POINTING_FAMILY_C.md` reduces the directional question to an elbow circle. Let $u$ be the first link direction, $k=e_z$, $f=(w-au)/b$. Retain all solutions of

$$
\|u\|=1,\qquad \|w-au\|=b,\qquad
g(u)=[k-(k\cdot u)u]\cdot[(w-au)\times d]=0.
$$

When **only** the final physical hinge $q_5$ is limited to $I_5$, add

$$
\boxed{f\cdot d\in\cos(I_5).}
$$

The last hinge rotates $f$ toward $d$ inside their common plane. Its signed angle has cosine $f\cdot d$. Whenever $f$ and $d$ are noncollinear, either orientation of the hinge normal is available through a half-turn of free joint 3 and a corresponding change of joint 4. These choices realize opposite signed angles. For collinear vectors the required angle is zero or $\pi$ modulo a turn. At a vertical first link, free shoulder yaw realizes a compatible normal. This proves the filter is necessary and sufficient under the stated single-stop assumption. In particular a physical range $[-\pi,0]$ retains the whole ideal **pointwise** direction set, even though some motions and postures are lost.

For $w\ne0$, the triangle solutions are $u(t)=u_0+e_1\cos t+e_2\sin t$, where the transverse vectors include the triangle-circle radius. The filter is therefore the first harmonic

$$
h(t)=\frac{(w-au_0)\cdot d}{b}
      -\frac{a}{b}(e_1\cdot d)\cos t
      -\frac{a}{b}(e_2\cdot d)\sin t.
$$

1. Reject a provably impossible triangle. Test a tangent triangle directly at its singleton.
2. For an ordinary circle, isolate every root of $g(t)$ in the existing two bounded half-angle charts. Preserve repeated roots, chart endpoints and multiplicities where known. Evaluate $h$ on the **same roots**. Independent extrema of $g$ and $h$ lose the coupling.
3. If $g$ is proved identically zero, $h=h_0+h_c\cos t+h_s\sin t$ spans $[h_0-\sqrt{h_c^2+h_s^2},h_0+\sqrt{h_c^2+h_s^2}]$. Test intersection with $\cos(I_5)$ and construct a witness at a surviving value. Near-zero coefficients in floating point do not establish the identity.
4. If $w=0$, require $a=b$. With other joints unrestricted, select a plane through the vertical and $d$, choose $f$ in that plane at any allowed signed angle from $d$, and set $u=-f$. Shoulder and elbow can realize this planar construction with compatible hinge normal. Do not force $u=d$ under a hinge limit.
5. Lift accepted candidates into source angles and verify by FK. If a root enclosure straddles the limit, refine, use exact arithmetic for a suitable control, or retain UNKNOWN.

**Test the positive-dimensional case.** At $(a,b,c)=(1,1,0.5)$ and $p=(0,0,-1.5)$ the ideal axis theorem gives FULL, including its outer contact. For $d=-e_z$, $w=-e_z$ and $g$ vanishes around the whole triangle circle. The angle cosine is $1/2$. Both tuples below were checked using `pointing_families/source.py::fk`.

| $q_1$ | $q_2$ | $q_3$ | $q_4$ | $q_5$ | With $I_5=[-65°,-55°]$ |
|---:|---:|---:|---:|---:|---|
| 0° | 150° | 0° | −120° | 60° | Rejected |
| 0° | 30° | 0° | 120° | −60° | Accepted |

For $d=+e_z$ the wrist is $-2e_z$, forcing both proximal links downward and $q_5=\pi$ modulo a turn. That direction is excluded, so the limited point is PARTIAL.

### General C stops

The current `direction()` returns the first valid witness. Its near-zero polynomial handling in `_root_angles()` tries four angles, and `_angles()` chooses a representative orientation. These choices are useful for finding an ideal witness. An exhaustive constrained route must retain every root and both ordinary shoulder decompositions for each $u$. For each compatible oriented normal $m=\pm(f\times d)/\|f\times d\|$ and shoulder $Q=R_z(q_1)R_y(q_2)$, enforce $m\cdot Qk=0$, solve $Q R_z(q_3)e_y=m$, and recover the two signed in-plane hinge angles. Check the actual source angles against the profile.

If $f$ and $d$ are collinear, solve for normals perpendicular to both $f$ and $Qk$. When those vectors are parallel, a normal circle remains. At a vertical $u$, retain yaw as a variable and enforce the normal condition explicitly. An identically zero polynomial under additional stops generally requires solving over continuous $t$ as well. Subdivide with conservative bounds on these free sets. Keep unresolved regions visible. The old inner ball and axial sufficiency are ideal statements. They require new evidence under each profile.

## Other families as controls

| Family | First constrained experiment | Pitfall to expose |
|---|---|---|
| D · SRR | Limit physical elbow $q_4$ only. A free spherical shoulder places the triangle in the plane of $w,d$ and can flip the plane normal. Apply the radial interval from item 02 using $I_4$. | General shoulder limits belong to the physical ZYZ angles. The local XYZ increments used to parameterize a leaf require conversion. |
| F · RSR | With only $q_3$ limited, the B height test survives because free local roll and the terminal hinge span directions at each forearm pose. Then restrict local roll and compare with B at equal lengths. | Equality of ideal direction images does not identify the physical inverse branches. Include $a=0$ separately. |
| G · RRS | Use the existing regular internal-roll control. Intersect physical ZYZ wrist lifts with the allowed box as a function of spin, retaining both signed radial sheets. | Fixing one middle angle can hide valid alternatives. An internal-roll circuit may shrink even when its single direction survives. For $a,c>0$ no restriction can create a full sphere. |

## Codex work order and evidence

| Step | Change | Acceptance |
|---|---|---|
| 04.1 | Add `limited_b.py` and `tests/test_pointing_limits_b.py` beside the common domain code and tests from 02. Implement the slab, restricted arc and regular inverse. | Recover the 10°, equality and 12° examples. Include axial wrist, tangency, disjoint arc, asymmetric pitch, endpoints and rotated-target controls. |
| 04.2 | Add `limited_c.py` and `tests/test_pointing_limits_c.py`. Reuse the unrestricted coefficient construction while retaining candidate sets and interval evidence. | Verify the two hinge signs, zero wrist, tangent triangle, repeated root, identically zero and near-zero cases. Check $[-\pi,0]$ against the ideal direction rule. |
| 04.3 | Add opt-in B/C limited queries and area bounds to the same Pointing Lab controls as A. | Compare Python and offline JS on common fixtures. Each chosen pose must satisfy physical FK and the named profile. Disable invalid rotational sweeps. Display unresolved directions and unknown cell mass beside each plot. |
| 04.4 | Run D/F/G comparison controls once A/B/C pass their own acceptance tests. | Preserve ideal route parity, validate actual source coordinates and expose any lost roll intervals. Keep family-specific provenance even for coincident analytical boundaries. |

For B and C the existing `pointing_families/leaves.py::FrozenChild.physical_coordinates` reconstructs $q=q^0+x[2:]$ from a chosen seed and directed increments. This differs from A’s reversed directed loop. Check every map with nonzero seeds and single-coordinate perturbations. Freeze physical lift identifiers across each motion, log the first contact and never reinterpret the virtual pointing angles as actuator stops.

Save a separate manifest per profile with ordered geometry, frame, intervals, units, solver version, query counts, admitted and excluded controls, unresolved cases, run time and residual maxima. A new limited control may resolve an ideal UNKNOWN through independent proof. Reusing the original C map as a limited map is invalid.

Baseline commands on the six-family tree follow. Add the proposed limited tests as they land.

```sh
PYTHONPATH=src python -m pytest tests/test_pointing_families_*.py
node docs/paper/interactive/pointing_lab/check_families_sections.cjs
node docs/paper/interactive/pointing_lab/check_families_leaves.cjs
```

> Implement 04.1 and 04.2 against the accepted ideal family contracts and the shared item 02 domain. Land the analytical controls before the general inverses. Use forward-generated allowed poses plus independent algebraic exclusions. Keep all unresolved strata, verify the source maps, and integrate 04.3 only with profile-aware caches. Treat 04.4 as a distinct comparison study.

## Implementation status · 16 December 2026

The [Work 04 release](../../results/pointing_program/04_family_limits/2026-12-16_work04_release/manifest.json)
passes 04.1–04.2 with immutable physical profiles, complete regular B branch
enumeration, C same-root $g/h$ filtering, production FK and an independent
fixed-pin verifier for every exported YES. The release retains one explicit
UNKNOWN rather than using numerical root absence as exclusion.

The smallest unresolved B case is an axial wrist whose representative free
$q_1$ fails downstream stops; a NO proof needs a complete coupled interval
solve over that free set. The smallest unresolved C case is a regular
non-special compatibility set with no admitted witness; it needs validated
enclosures for every $g$ root and outward $h$ bounds at those same roots.
Profile-aware Lab work (04.3) and D/F/G comparisons (04.4) remain separate.
