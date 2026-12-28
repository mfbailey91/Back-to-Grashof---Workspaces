# Continuous mixed shoulder and opposing-wrist edges

The rule applies after the signed yaw and radial guards for the three literal Narrow mechanisms. The mixed obstruction uses a single elbow for each admissible direction. A shoulder that is legal on one elbow cannot be combined with a wrist that is legal only on the other.

## Radius and branch

Write $x=s^2$, $H=a^2+b^2$, $K=a^2-b^2$ and $S(x)=\sqrt{(2ab)^2-(x-H)^2}$. The independent reader solves the original unsquared residual

$$F(x)=x+c^2+\frac{c}{b}\big[-P(x-K)+t S(x)\big]-r^2.$$

A physical edge direction satisfies $P^2+t^2\le1$, so its radial projection has absolute value at most one. The interval $r-c\le s\le r+c$ therefore brackets the root, including equalities. It lies in the closed elbow band after the radial guard. On this band $(H-x)/S(x)$ is largest at the fold endpoint and is bounded above by $|\cot175^\circ|$. On each of the three mechanisms the lower bound

$$1-\frac{c}{b}\left(1+\sin15^\circ\,|\cot175^\circ|\right)>0$$

makes the residual strictly increasing in $x$. The root exists uniquely and varies continuously over the closed wrist patch.

The producer solves the equivalent rotation in $(\cos e,\sin e)$ with $k=b-cP$ and $h=ct$. The inverse preserves the unsquared equation. At the physical root $k\sin e-h\cos e$ is strictly positive by

$$(b-c)\sin175^\circ-c\sin15^\circ>0.$$

The two inverse branches have opposite signs of this perpendicular expression. This fixes the radical sign. The independent reader reconstructs the bracket from the original residual.

## Exhaustion by four closed curves

The wrist-failure patch projects to $-\sin15^\circ\le t\le\sin15^\circ$ and $\cos15^\circ\sqrt{1-t^2}\le P\le\sqrt{1-t^2}$. The lateral sign leaves the radius and contact heights unchanged. The shoulder tilt after the signed yaw guard stays in a meridian with strictly positive horizontal projection. In fact $b/a<\sin66^\circ$ on all three mechanisms, so $\gamma<66^\circ$. The shoulder failure adds at most $10^\circ$ and the tool tilts the line to the tip by at most $13^\circ$. Their sum is less than $90^\circ$.

At any interior point of the projected patch, fix its wrist radius and vary the meridional component $v$ in both directions while holding the radial component $u$ fixed. This is locally realizable because the map from $(-P,t)$ to $(u,v)$ is orthogonal. The unchanged $u$ preserves the radius equation, and the root's uniqueness preserves the wrist radius. The height varies strictly with $v$ with slope $c\cos(\gamma\pm10^\circ)>0$. Both extrema therefore occur on the four closed edges. The strict failure set excludes contact with an active stop. The limiting heights alone do not supply a strictly blocked direction.

## Coverage and readback

Each edge is reparametrized by $[0,1]$, keeping both its endpoints. The producer may refine by interval slope and checked range width. It supplies a partition only. Every independent readback reconstructs sorted dyadic intervals, rejects a gap or duplicated interval, and applies the original-equation interval Newton bracket. For any actual root, the original residual evaluated at the interval midpoint and the strict derivative on the entire bracket give the standard interval Newton inclusion. The reader differentiates the original equation implicitly, and a definite derivative sign permits endpoint range bounds. Otherwise the whole leaf and its mean-value estimate remain enclosed.

For $L=\min Z_-$, the lowest enclosure over all leaves provides a lower bound. The smallest independently checked upper value at a feasible edge point provides an upper bound. The maximum $U=\max Z_+$ uses the reversed facts. The reader returns per-edge bounds and possible active edge names without resolving a tie. An enclosing slab uses the same calculation over every included radius squared. It can be reused only for an exact radius admitted by that closed slab. If the radial guard, a contact or the final band comparison stays unresolved, the analytical route preserves OPEN.

The optional ray proposer moves a graph contact strictly into the open wrist-failure patch, solves its meridian orientation, rotates to the tip's exact signed horizontal sector for a proposal and rounds to a signed integer ray. The existing directed reader must independently prove that requested ray has no legal assembly. A proposed ray never establishes a grade by itself. The same reader accepts the separately constructed double-shoulder direction only when both physical assemblies are excluded.

## Contact evidence

- At 06, ((-0.9952538,0,0.8320621)), all four corner upper bounds are below the requested height. The independently checked lower-bend midpoint exceeds 0.832081146 while the requested height is 0.8320621. The regenerated strict missing ray is ((14745299098,18291844783,97200743665)), independent of the kit ray. The reflected Z case also reopens.
- At neighboring 06, ((-0.9948356,0,0.8325621)), a 17-leaf whole-edge reader gives $U<0.832102381$, below the requested height. The external strict disk independently gives YES.
- Both sides of the supplied 06 contact switch reopen. At the lower tip the independent reader places $L$ near 0.4009862252189185 and outside the failure interval. At the upper tip it proves $L<0.4009863228619076<z$. Both the planar and bend candidates survive the range overlap near the switching control, which does not establish a unique crossing.
- All named planar, skew and double-shoulder paired results matched after the physics-only method was fixed. Every mixed or double-shoulder NO in those paired controls has an independently reopened regenerated strict signed ray. The root remains unassigned to any imported control label.

The focused tests in `tests/test_uru_02f5f_edges.py` cover the interior-edge regression, its nearby good tip, all four parameterizations, corruption of exact coverage and source identity, an altered radical sign record, an invented optimistic bound, radial slab containment, and reflected-ray rejection. Run from the dedicated source as

```sh
PYTHONPATH=src:scripts python -m pytest -p no:cacheprovider -o addopts='' -q tests/test_uru_02f5f_edges.py
```
