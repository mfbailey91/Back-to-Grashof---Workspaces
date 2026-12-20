# Work 01C · Closed joint turns in the ideal URU

The input is an ordered unrestricted URU arm and a pinned Cartesian tip. All five physical axes return modulo full turns. A continuous closed path with driven winding ±1 certifies a one-turn loop on its connected assembly. A monotone driven lift may include pauses. An angular image, the angular image on one assembly, closed winding, and regular-only rotation have separate fields in the Atlas.

## What changed from 01B

The exact design radius supplies squared horizontal and vertical distances at the five reviewed elevations. In particular both equal half the radius squared at ±45°. Cartesian floats are used when drawing and replaying these design constructions. Direct decimal XYZ input retains its own exact semantics. The returned near-fold and pole examples retain signed physical branches. The browser seeks from one authoritative path sample, including the initial configuration, and clears stale assembly alternatives. The old 01B source overlay and known failing outputs are kept in the baseline records.

## Shoulder pitch

Let $H=r\cos u$, $J=-r\sin u$, $G=H-iz$, $g=|G|$ and $\ell=\sqrt{c^2-J^2}$. The distance from the elbow to the projected target is $|G-ae^{is}|$. It must lie in $[|b-\ell|,b+\ell]$. These conditions, with the signed physical wrist lift, are equivalent to
$$|K+a(z\sin s-H\cos s)|\le b\ell,\quad K=(\rho^2+a^2-b^2-c^2)/2.$$
The largest left side at fixed yaw is $|K|+ag$.

When a loop winds the shoulder pitch and $g>0$, the unit vector giving the maximizing pitch is proportional to $\operatorname{sgn}_+(K)(-H,z)$. This vector has zero winding. At nonzero height it stays in an open half-plane. At zero height it is constant until $H=0$. The relative angle has the loop's nonzero winding, so it reaches zero and one yaw must pass the full-slice test. If $g=0$ the same inequality follows directly.

Writing $D=|K|$, the feasible test reduces to
$$(b^2-a^2)g^2-2aDg+b^2(c^2-\rho^2)-D^2\ge0.$$
It is convex for $b\ge a$ and nonincreasing otherwise on the admissible interval. The end at $g=\rho$ gives M. The end at $g=|z|$ gives T when $r\le c$. Otherwise the lower end has zero projected terminal length and positive ground and cannot pass. Exact squared comparisons include the initial nonnegative sign check.

Either successful plane supplies a continuous distal triangle branch. If its diagonal reaches zero, the free elbow and the signed terminal pose give an explicit dwell between the limits. With zero ground the pitch axis goes through the target. The positive constructions give monotone closed turns. A fuller proof and the independent equatorial separation argument are in [the pitch derivation](pitch-proof.md).

On the equator, failure of both routes also separates the yaw strips. The minimum- or maximum-distance obstruction excludes a fixed pitch in each strip. The 195 full equatorial pitch rows divide into 156 closed turns and 39 component obstructions. The three full-pitch rows at each tilted elevation that fail both routes have no nonzero closed pitch winding. Their component coverage and possible open-path sweeps are still open.

## Shoulder yaw

At worst yaw, $H=0$ and $|J|=r$. Full yaw is equivalent to overlap of the proximal diagonal interval with the projected two-circle interval there. As $|J|$ decreases, the projected upper endpoint increases and the lower endpoint decreases, so any one diagonal in the worst interval works throughout. Select $R^2$ by clamping the center $z^2+c^2-r^2$ onto the proximal squared-diagonal interval. The exact squared distance to that center tests whether the selection is feasible. Requested alternate diagonals use the same test.

With $G=H-iz$ and $C=(R^2+\rho^2-c^2)/2$, the chosen shoulder-plane wrist point is
$$W=(C+i\sqrt{R^2|G|^2-C^2})G/|G|^2.$$
This construction gives $|W|^2=R^2$ and $(G-W)\overline W=C-R^2-i\sqrt{R^2|G|^2-C^2}$. Therefore the distance to the projected target is exactly the projected terminal length. For $z\ne0$ and $R>0$, the radicand is its exact worst-yaw value plus $R^2H^2$. This also handles the exact contact at $H=0$. At zero height take $W=iR$ with $R=\sqrt{c^2-r^2}$. If $R=0$ use the equal proximal fold and a fixed shoulder pitch. An axial target permits global yaw about the base; the zero-offset off-axis case cannot pass.

Keep the elbow sign fixed. For nonzero height, the shoulder angle follows the argument of $G$ within a half-plane plus an angle in $[0,\pi]$. Its net winding is zero. Zero-height and zero-diagonal cases use a constant shoulder angle. The wrist yaw is the argument of $X+iJ$ in the forearm frame. A pole can occur only at an aligned yaw for off-axis targets. Near that yaw the real component $X$ is an even smooth function of the yaw displacement. The imaginary component $J$ has a simple zero. Hence a pole has one-sided yaw limits at ±90°. A stationary-yaw dwell at the exact pole joins them through the positive-real half-plane. The signed real components at the two aligned points, treating a pole dwell as a positive-real crossing, give the compensating wrist winding by ordered crossings of the real axis. Wrist pitch stays in one closed half-circle. All five coordinates close on the torus; shoulder yaw winds once without reversal.

This proves the yaw equivalence while allowing singularities and dwells. Numerical replay still has its own status. Chart folds and sampled rank are reported independently. A complete regular-only yaw theorem remains open.

## Five-joint findings

| Joint | Proved | Observed and unresolved |
|---|---|---|
| Shoulder yaw | Full image gives a constant-diagonal closed turn with possible pole dwells. | Both poles, a zero diagonal, zero offset and the axial case are exercised. General regular-only classification is open. |
| Shoulder pitch | M or T is necessary for nonzero winding and sufficient for a monotone one-turn loop. | At full-image elevated obstructions, component-full and open-sweep questions are open. |
| Elbow | Reverse diagonal containment and the meridian loop, including the equal-link folded dwell. | Regular-only traversal at collinear changes is open. |
| Wrist yaw | Signed diameters of the coupled wrist region and the pole-spin construction. | A pole can change the tool frame with stationary tool axis. General nonpolar topology is open. |
| Wrist pitch | Radial image of the coupled wrist region and the rim-segment loop with shared pole/free-coordinate joins. | The near-fold path and both zero effective-length strata are exercised. Regular-only and dwell-free classifications are open outside proven branches. |

The finite independent searches are challenge evidence. A failed sampled search is never used to prove a negative. Position error and an ill-conditioned coordinate recovery are distinct. Finite design points do not certify unsampled shapes, and replay tolerances do not expand admissible angle sets.

The strongest new obstruction is the nonzero-height case with links $(1,1,1.5)$ and pin $(1.2,0,1)$. Both shoulder images are full, and neither fixed-plane test can close a shoulder-pitch turn. The motion classifier gives the same answer after common rescaling, azimuth rotation and signed-height reflection. The unrestricted closed-turn results supply a sound starting point for a separate joint-limit study. That study would need to check all signed physical branches together over the permitted lifted intervals, including contact joins.
