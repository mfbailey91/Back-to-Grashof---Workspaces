# Arm 02 Narrow topology with shoulder 160°, swivel and bend 150°

The ordered links are $a=8/5, b=6/5, c=1/5$. The physical
profile is `G-02-160-150-150`, ID
`105fe0cd835c44951745f5d4c2e4c21d1fbf7fb5d21b836cc3e3480f4acf9cd0`.
Yaw is ±13°, elbow magnitudes lie in [120°,175°], and tool roll is free
in the pointing task. All physical joint limits are closed.

The result is exactly **two connected components** of the full-pointing
workspace. Both signed sheets have an equatorial path through their
full-pointing sets. The result covers the original first unresolved cell
with radius [31/25,1241/1000], including its entire wrist-obstruction domain.
The proof gives a topological contraction without evaluating the negative
sheet's exact boundary heights.

## Necessary radial and yaw bounds

At a fixed tip $p$ all possible wrist centres lie on the sphere of radius
$c$ about $p$. Their norms fill $[r-c,r+c]$ when $r=\|p\|>c$.
The elbow magnitude limits impose the folded wrist norm $m$ and extended
wrist norm $M=\sqrt{a^2+b^2-ab}$. Full pointing requires
$m+c\le r\le M-c$. The case $r\le c$ is ruled out by the yaw test.

The horizontal projection of that sphere is the whole disk of radius $c$.
It must lie in the union of the two admissible signed yaw wedges, which
intersect only at their apex. A disk of positive radius with its apex
removed is connected, so the disk must lie in one closed wedge. Equivalently
$$
 |x|\sin 13^\circ-|y|\cos 13^\circ\ge c.
$$
This implies horizontal radius at least $h_0=c/\sin 13^\circ>c$. All
directions at any tip satisfying this inequality therefore have a
nonzero wrist horizontal projection in the same closed wedge. The
physical yaw branch is unique, including yaw equality.
The verified ordering $m+c<h_0<M-c$ makes $[h_0,M-c]$ the radial
interval to be considered. The outward wrist radius floor also lies
strictly below $h_0$ after adding $c$.

## Branch equations and closed stop contacts

In the negative yaw sheet, take the meridional plane basis from the
negative projection of the physical yaw axis and world up. Let $s$
be wrist radius and $\lambda$ wrist elevation in that basis. Write
$$
 K=a^2-b^2,\qquad
 t=\frac{K-s^2}{2bs},\qquad u=\sqrt{1-t^2},\qquad
 \cos\gamma=\frac{s^2+K}{2as}.
$$
The two shoulders have plane angles $\lambda\pm\gamma$. A plane
angle lies in the forbidden shoulder arc exactly when it is within
$\eta=20^\circ$ of the negative meridian. The two arc endpoints both
map to legal shoulder stops. With $43^\circ<\gamma<49^\circ$, the two
shoulder arcs cannot fail together. The positive yaw sheet admits both
shoulders, since the horizontal wrist projection of an illegal rear
shoulder would be at most $b-a\cos\eta<0$ along the yaw axis.

In the wrist frame let $P$ be the backward forearm component and $T$
the component along the normal in the arm plane. Both wrist representatives
on one branch fail exactly when
$$
 |T|<\sin 30^\circ,\qquad P>\cos30^\circ\sqrt{1-T^2}.
$$
A pole has a legal principal bend and arbitrary swivel. The swivel and
bend equalities are legal on their respective representatives. Both elbow
wrist pairs cannot fail on the same direction: averaging their backward
projections gives $t A$, with $|A|\le1$, while each failure requires
$P>3/4$. The independent bound is $|t|<3/4$.
Therefore all possible failures on the negative sheet are one shoulder
combined with the opposite wrist. Reflection in height interchanges the
two mixed cases: reflection in world height fixes the yaw angle
and negates the pitch, elbow bend, swivel and wrist bend. The two
elbow intervals and all other physical limits are symmetric.

For the upper mixed case put $\delta=\lambda-\gamma$ and consider
$\delta\in(-\eta,\eta)$. The other elbow has forearm direction
computed independently from
$b f=s e_\lambda-a e_{\lambda+\gamma}$.
Thus its backward forearm direction has meridional coordinates $(t,u)$;
a perpendicular normal has $(u,-t)$. For any obstructed wrist direction,
its components along the wrist ray, within the plane, and perpendicular
to the plane are
$$
 A=Pt+Tu,\qquad B=Pu-Tt,\qquad
 \ell=\pm\sqrt{1-P^2-T^2}.
$$
The monotone obstruction is a geometric assertion for every such
direction, including $\ell=0$. It uses the whole wrist parameter
domain, including its boundary for conservative inequalities. A wrist
or shoulder failure still requires its own strict stop-gap inequalities.

Fix $s,P,T,\ell$. Varying $\delta$ keeps the tip radius $r$ fixed,
since the projected meridional radius and lateral component have fixed
norms. Its height is
$$
 z(\delta)=(s+cA)\sin(\gamma+\delta)+cB\cos(\gamma+\delta).
$$
The derivative with respect to $\delta$ in radians is bounded below by
$s\cos(\gamma+\eta)-c>0$, using $A^2+B^2\le1$. The reader checks
the latter condition by a positive linear factor and an increasing
squared quadratic in $w=s^2$. It also proves $B>0$ using the
uniform bounds for $t,P,T$. The lower endpoint of the arc has positive
height because $\gamma-\eta>0$. At the upper endpoint the positive
shift $\operatorname{atan2}(cB,s+cA)$ increases
$\gamma+\eta>63^\circ$, and the derivative ensures the shifted angle
is below 90°. With $|c\ell|\le c$ and $r\ge h_0$, this gives
$$
 \frac{z(\eta)}r>\cos13^\circ\sin63^\circ>\sin45^\circ.
$$
The entire allowed yaw cap has
$|z|/r\le\sqrt{1-(h_0/r)^2}<\sin45^\circ$ from the upper radial
bound. Thus the upper shoulder contact can never cut the admissible
portion of one of these bands short. The lower shoulder contact may
coincide with the yaw cap. A point at a contact of one obstruction
strip can be excluded by a different direction.

## Exact incidence and path connectivity

For any physically failing negative-sheet tip, fix the parameters of
its failing direction. The strictly increasing height law covers every
larger height up to the yaw cap, while retaining the same radius and
strict wrist gap. For any prescribed tip in that clipped interval,
rotate the meridional plane about world up to match its horizontal
azimuth. The recovered wrist projection lies in the entire $c$-disk
around that tip, already verified to be within the prescribed closed yaw
wedge, so the physical yaw is legal after rotation. The wrist radius,
elbow branch and wrist-frame coordinates are unchanged. This constructs
a failing direction at each of these tips. At fixed bearing the allowed
yaw-height interval can only be smaller than the global cap used in the
proof.

Thus, at fixed radius and bearing, positions with full pointing on the
negative sheet form a vertical predecessor set containing the equator.
Reflection covers the negative heights. Every full-pointing tip can
reduce its absolute height at fixed radius and bearing within that set.
At the equator it can rotate towards the signed meridian, increasing
the yaw wedge margin. It can then move radially on that meridian through
$[h_0,M-c]$. This also shows inclusion at the inner and outer radial
contacts, and at yaw equality wherever the two mixed obstructions
are absent. Every direction remains covered when no same-direction
obstruction applies. A single blocked direction can therefore exclude
a tip even when other directions remain available.

The positive sheet has the same contraction and no mixed shoulder
obstruction. Both sheets have an equatorial witness, and their yaw wedge
separation is positive since $h_0>c>0$. Each is path connected, and no
continuous path can cross from one sheet to the other. This proves the
two-component count over the whole physical profile.

The exact condition at every tip is closed, because the configuration
domain is compact, the tip and direction map is continuous and full
pointing is an intersection of closed fixed-direction position sets.
No assumption about attaining or varying the strip infimum is required
for the contraction.

## Independent controls and scope

The reader checks rational interval bounds through a different
chord/endpoint formulation from the producer. It verifies two separately
computed signed equatorial direction disks at $x=\pm6/5$, plus the
positive-sheet counterpart of the adverse high tip. At the two reflected
tips $(-1,0,\pm367/500)$, the producer proposes a direction from the
strict mixed strip, then the existing all-branch direction reader
rechecks exclusion with the exact physical profile. These controls
challenge the sign and the physical activation of the mixed bands.
The contraction proof comes from the continuous inequalities.

Only the physical profile above is promoted. The remaining 20 prior
coupled topology holds retain their existing disposition. An exact
point classifier for the negative boundary height would still need to
compute and independently verify the clipped lower envelope.
