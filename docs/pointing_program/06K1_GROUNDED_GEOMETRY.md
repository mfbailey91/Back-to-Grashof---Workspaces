# 06K.1 · Independent geometry for a fixed J1

Use the admitted KUKA model and the static tip and unit-axis task. With
J1 grounded, work first in the rotated-back shoulder frame. The local
elbow coordinates are `(-a sin q2, 0, a cos q2)` with `a = 400 mm`.
For a requested tip `p`, heading `d`, and inline length `c`, let
`w = p − c d` be the required wrist. The forearm length is `b = 390 mm`.

## Read the elbow alternatives without solving motor angles

Let `v = (w_x,w_z)`, `R² = v·v`, and `k = (w·w+a²−b²)/2`.
When `R² > 0`, the two planar elbow candidates are

```text
(E_x,E_z) = [k v ± sqrt(a²R²−k²) (-w_z,w_x)] / R².
```

A negative discriminant excludes both and an exact zero gives one
candidate. If `R = 0`, positive `k` excludes the whole elbow arc since
`a > b`. The arc clip is `E_z ≥ −a/2`. The elbow bend inequality is
`w·w ≥ a²+b²−ab`, obtained from the triangle law and the ±120° stop.
For each surviving candidate, `(w−E)·d / b ≥ cos130°` is the wrist clip.

The independent reader retains quadratic radical signs for the normalized
input heading, the elbow discriminant, and the shoulder test. It also
checks the producer's outward wrist enclosures and each accepted
physical witness against the independent screw-axis kinematics. It
retains unresolved signs and validates the authored J1 stop before
converting a legal prefix to a floating FK representation.

## Why these cone tests suffice for the admitted travel

In the frame after J2, a signed elbow bend `q4` produces the forearm's
transverse component
`sin(q4) [cos(q3) X₂ + sin(q3) Y₂]`. Reversing the bend and adding
180° to J3 leaves that vector invariant. At least one of the two
bearings is inside the closed J3 interval ±170° because its omitted arc
has width 20°. The argument also applies at the elbow cone boundary.

In the resulting forearm frame the wrist uses the sign convention
`Rz(q5) Ry(−q6)`. Reversing J6 and adding 180° to J5 leaves the
same requested tool heading. One of the two J5 bearings again lies
inside ±170°. This argument works for the resulting forearm frame from
either permissible signed elbow assembly. With `q4 = 0`, a bent wrist
fixes a wrapped sum `t = q3+q5`, with
`q3 ∈ [max(−170,t−170), min(170,t+170)]`. With `q6 = 0` the J5
bearing is free. When both bends vanish, J3 and J5 are independent.
J7 has the original independent invisible ±170° interval throughout.

Cutting J3 to ±10° invalidates this sufficiency argument. Take
`p = (0,508,400)`, `d = (0,1,0)`, and `c = 118 mm`. The wrist
`(0,390,400)` forces the unique elbow `(0,0,400)`. Both cones pass,
but the signed elbow constructions need J3 at +90° or −90°.
Neither lies in the deliberately narrowed interval.

## Unlimited control and the collapsed circle

Allow unrestricted J2 through J6 and keep J1 grounded. As the elbow
travels around the circle `C` of radius `a`, its minimum and maximum
distances to the wrist are
`sqrt((R−a)²+w_y²)` and `sqrt((R+a)²+w_y²)`.
Continuity gives precisely the closed interval between those values.
For this model `a > b`, so the upper inequality is automatic and the
wrist region is the radius-`b` tube about `C`.

At a tip with projected radius at most `c`, one required wrist is on
the normal axis and has distance at least `a > b` from `C`. For a tip
with projected radius greater than `c`, the direction from its closest
circle point through the tip reaches distance `dist(p,C)+c` at the
required wrist. Its projected radius stays positive and the same
azimuth remains the closest point. For a tip on `C`, a plane-normal
direction gives distance `c`. The reverse bound follows from the
triangle inequality. Thus for `0 ≤ c ≤ b` the ideal full-pointing tip
region is the closed torus tube of minor radius `b−c`, reducing to
the circle at equality. Larger offsets give the empty region.

The proper coordinate map `(x,y,z) → (x,z,−y)` aligns this elbow circle
with the existing ideal Family B meridional chart. Sixty-three exact
authored comparisons include inner and outer contacts, an axis case,
the collapsed circle, and an empty larger-tool control. A regular tube
has surface area `4π² a(b−c)` and volume `2π² a(b−c)²`. A circle has
dimension one and zero surface area and volume. These are unlimited
controls. They establish no all-heading result under the physical stops.
