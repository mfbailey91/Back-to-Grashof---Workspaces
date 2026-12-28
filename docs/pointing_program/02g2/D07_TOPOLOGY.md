# D07 continuous topology

The topology calculation concerns ordered URU links, a centered coaxial tool,
the closed yaw interval of ±13°, and elbow bands with absolute angles from
120° to 175°. Rotation of J6 about the tool axis leaves both the tip and
axis unchanged. Its admitted interval contains zero. A shoulder interval
of ±180° supplies every angular class, including the two representatives
at the seam.

## Geometry shared by the nine resolved profiles

For a fixed tip $p$, all possible wrist centers form a sphere of radius
$c$ about $p$. Its horizontal projection is the entire closed planar disk
with that center and radius. Every point of the disk must lie in the union of
the two signed yaw wedges. The disk with its origin deleted is connected,
so the two wedges cannot each serve part of the same disk. Containment in
the appropriate wedge is equivalent to

$$
 |x|\sin 13^\circ-|y|\cos 13^\circ\ge c.
$$

This also ensures $\|p\|>c$ and a nonzero horizontal wrist projection for
every heading. Each resulting wrist center has one admitted base bearing.
For radial tip norm $r$, the wrist norm spans exactly $[r-c,r+c]$. The
closed elbow bands give the necessary shell $m+c\le r\le M-c$, where
$m$ is the fold radius at 175° and $M^2=a^2+b^2-ab$. Every admitted
wrist center in this shell has both admitted geometric elbow inverse
branches, including shell contacts. The shoulder's full turn then admits
each branch's shoulder angle.

Use the local forearm vector as the wrist-frame $X$ axis and the normal
within the meridional arm plane as the wrist-frame $Z$ axis. For tool
heading $(X,Y,Z)$, the wrist representations have a principal bend in
$[-90^\circ,90^\circ]$ and an alternate bend of magnitude
$180^\circ-|\text{principal}|$ with swivel displaced by 180°.
At a wrist pole, the principal bend is legal and swivel is arbitrary.
For short symmetric wrist half-ranges $U,V\ge150^\circ$, both
representations of a non-pole heading on a given elbow fail precisely
when

$$
 |Z|<\sin(180^\circ-V),\qquad
 -X>\cos(180^\circ-U)\sqrt{1-Z^2}.
$$

Each inequality is strict. At the bend equality the alternate
representation is legal on the rear swivel arc. At swivel equality the
principal representation is legal. A forward direction is admitted by
the principal representation.

Write $s=\|p-cd\|$, $K=a^2-b^2$,
$t=(K-s^2)/(2bs)$, $u=\sqrt{1-t^2}$, and let $(A,B,\ell)$ be the
direction components along the wrist ray, along the arm plane normal to that
ray, and lateral to the plane. The two backward components are
$tA+uB,tA-uB$; the absolute normal components are
$|uA-tB|,|uA+tB|$. A failure of both wrists on the **same direction**
requires $tA>L$ and $|uA|<Z_0$, with
$L=\cos(180^\circ-U)\cos(180^\circ-V)$ and $Z_0=\sin(180^\circ-V)$.
These follow by averaging the backward components and using the triangle
inequality for the two normals.

The outward direction has $A=1,B=0$, $s=r-c$. Its wrist condition
requires $t\le\cos(180^\circ-V)$, including when $t$ is negative and
the principal swivel is forward. With $K>0$, $t(s)$ is strictly
decreasing and the outward floor has the stable inverse
$s(t)=K/(\sqrt{K+b^2t^2}+bt)$. Write $s_0=s(\cos(180^\circ-V))$.

## Six uniform separation proofs

For 02 and 10 and the three specified short wrist pairs at exact full
shoulder, the accessible interval is enclosed by
$[\max(m,h_0-c,s_0),M]$, $h_0=c/\sin 13^\circ$. Its greatest
possible $|t|$ occurs at an endpoint. The independently verified upper
enclosure is strictly below $L$. Simultaneous wrist failure is impossible.
The yaw wedge and radial shell with outward floor are thus sufficient.

## Three arm 06 proofs

Here $t>0$ throughout the elbow domain. The two necessary simultaneous
failure inequalities imply
$s<s_*=s(L/\sqrt{L^2+Z_0^2})$ and

$$
r^2<s^2+c^2+2cs Z_0/u.
$$

Put $w=s^2$, $H=a^2+b^2$ and $D=2Hw-w^2-K^2>0$.
Then $s/u=2bw/\sqrt{D}$, whose derivative apart from its positive scale
is $(Hw-K^2)/D^{3/2}$. The next derivative is strictly positive on the
entire interval because $Hw<K^2$ and $D'>0$. The upper bound is convex
in $w$ and its endpoint values are $r_0^2=(s_0+c)^2$ and
$r_*^2=s_*^2+c^2+2cs_*\sqrt{L^2+Z_0^2}$. The domain reader checks
these signed inequalities outward, including the ordering of $s_0,s_*$
and both physical elbow limits.

For the 150°/165° and 165°/150° pairs, $r_*<r_0$. The outward radius
already excludes every possible simultaneous wrist loss. For the
150°/150° pair, $r_*$ is about 1.2676341165 and is strictly greater
than the outward floor, about 1.2665186308. To attain every missing
radius in $[r_0,r_*)$, set $B=0$ and choose

$$
s_0<s<s_*,qquad
\frac{\cos(180^\circ-U)}{\sqrt{1-u^2\sin^2(180^\circ-U)}}<A<Z_0/u.
$$

This is an open connected strip with both wrist representations failing on
both elbows. Its lower-$s$ end contains choices yielding a radius below
$r_0$, and its upper end approaches $r_*$. The continuous radius image
therefore contains the entire missing interval. For every tip with a radius
in that interval and an allowed bearing and latitude, choose
$\ell=\pm\sqrt{1-A^2}$. The wrist latitude is defined by
$\sin\theta=z/(s+cA)$ because the tip horizontal norm exceeds $c$
and $(s+cA)^2=r^2-c^2\ell^2$. A horizontal rotation aligns the
reconstructed tip with the specified bearing. The entire ball of possible
horizontal displacements stays in the corresponding yaw wedge, so the
constructed wrist bearing is admitted. Both geometric elbow branches are
present, both shoulders are admitted, and all wrist representatives fail.
At $r=r_*$ the strict upper bound excludes this failure and the boundary
is included. At $r=r_0$ the first two wrist pairs likewise include equality.

In all nine cases the closed radial interval intersects the two closed
signed yaw wedges. At each radius and latitude, rotate a point toward
its signed meridian, increasing the wedge margin. At the meridian reduce
the absolute latitude, increasing its horizontal norm. At the equator
move along the connected radial interval to an interior witness.
The reader verifies both signed witnesses with independent direction
disks. Neither contraction leaves its wedge. The signed sets are nonempty
and disjoint with a positive separating gap, yielding exactly two
components for each physical profile.

## Coupled profiles

A shoulder alternative lies in the forbidden arc only when its angle
is within $180^\circ-S$ of the rear meridian modulo 360°. Two
geometric shoulder representatives differ by $2\gamma$, with
$\cos\gamma=(s+K/s)/(2a)>0$. Convexity bounds this cosine by its
endpoint maximum. The strict comparison with $\cos(180^\circ-S)$
eliminates only the double-shoulder pairing. The reader also checks the
polynomial after multiplying by positive $s$. The other pairing terms
are kept unless their own bound applies.

The D07 cell exercise uses physical wrist boundaries adapted to $U,V$.
With backward component $P$, arm-plane normal $T$, $w=s^2$, and
signed triangle determinant $D_1=\sqrt{4a^2b^2-(w-H)^2}$, the
fixed-tip radius equation is

$$
r^2=w+c^2+\frac{c}{b}\bigl(P(K-w)+T D_1\bigr).
$$

The independent reader re-encloses it in elbow-angle coordinates. It tests
both endpoints over a full local parameter rectangle, establishes a
positive root derivative on the enclosing domain, and brackets the
inverse where both endpoints pass. It then independently encloses the
two mixed shoulder-contact heights. These cell checks do not determine
how their images join after clipping. Each held profile keeps the
first unresolved incidence condition, its exact radial cell, and the
failure assembly pair.

The proposed fixed five-degree arm 02 backward construction uses
forearm length $b-c$ at the tip. Its pointwise check uses the five-degree
offset on the opposite elbow shoulder, then explicitly rotates by
$2\gamma$ to recover the blocked wrist's shoulder. At the registered
high-radius control the resulting absolute height exceeds the yaw cap.
The construction therefore fails to lift to those tip coordinates.

The separate matched-stop controls require affirmative full direction
disks. Each empty-OPEN substitution and the aggregate substitution are
rejected. A finite witness cannot replace any of the continuous domain
arguments.
