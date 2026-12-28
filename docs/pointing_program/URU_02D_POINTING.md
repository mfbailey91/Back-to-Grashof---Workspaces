# Work 02D pointing evidence

The Pointing Lab and its joint-limit editor use the same point-evidence policy.
The ideal Atlas preserves its ideal geometry and shows the linked limited
point decision separately. A finite direction mask is a diagnostic census.
The unresolved limited full-pointing layer has no exported full-pointing
surface or numerical volume. A proved empty profile has an explicit empty-set
status. The 02C solvers and default 02C mesh route remain available for replay.

The point record keeps reach, requested direction, coverage and the evidence
for each. A valid direction witness can establish position reach. A forbidden
direction removes full pointing even when reach is open. Conflicting position
or coverage decisions are quarantined. A point result carries no claim about
neighboring cells. The browser serializes original lifted stops, unrounded
target and heading, provenance, solver and evidence versions, and requested
and effective reconstruction settings. The digest is a compact client
identifier. The full request key is compared for cached evidence. Release
artifacts carry separate SHA-256 checksums.

## W with only wrist pitch constrained

Use equal proximal lengths `a=b`, terminal length `c=a/4`, and complete
circles at the first four joints. Let `R=2a` and `rho=||p||`. Writing
`w=p-cd`, `s=||w||`, the two equal-link elbows put the forearm at angle
`delta=acos(s/R)` on either side of the wrist radius. For a nonvertical wrist
the remaining meridian is fixed. For a vertical wrist any meridian is legal.
For `s>0`, let `t` be the component of `d` along the wrist radius, and let
`h` be its orthogonal component in the meridian. Minimizing over the two
elbows gives a required absolute pitch sine of
`abs(abs(t)*sin(delta) - abs(h)*cos(delta))`.

The inward radial direction needs `rho+c <= R`. The outward radial
direction needs `abs(rho-c) >= R*cos(A)` when `rho != c`. For `rho>c`,
one of the two meridian headings with `p·d=c` has a nonvertical wrist. It
needs `sqrt(rho²-c²) <= R*sin(A)`. At 45° the outer radial lower bound is
larger than the transverse upper bound. The inner region and the folded
radius fail their respective radial conditions.

For sufficiency away from the folded radius, write
`u=abs(t)*sin(delta)` and `v=abs(h)*cos(delta)`. The shortest possible
wrist radius bounds `u-v` by `sin(A)` whenever the outward condition holds.
For `rho<c`, `v<=rho/R`, which is smaller than `sin(A)` whenever the
radial lower condition permits that inner region. For `rho>c`, put
`m=sqrt(rho²-c²)` and `beta=acos(m/R)`. If `s<=m` then `v-u<=m/R`.
Otherwise

```text
abs(t) = (s²-m²)/(2cs)
sin(beta-delta) = (s²-m²)/(s sqrt(R²-m²) + m sqrt(R²-s²)).
```

The inward reach bound gives `R²-m²>=2Rc`, and `c=a/4` gives
`sqrt(2Rc)>=2c`. Hence `asin(abs(t))+delta>=beta`. Using
`abs(h)<=sqrt(1-t²)` bounds `v-u` by `cos(beta)=m/R<=sin(A)`.
This includes coincident elbows at `s=R`.

At the folded radius `rho=c`, the inward heading needs
`2c>=R*cos(A)`. With `s>0`, `abs(t)=s/(2c)` and
`s*sqrt(1-(s/R)²)` increases over `[0,2c]`. Thus
`u<=sqrt(1-(2c/R)²)<=sin(A)` and `v<=c/R<=sin(A)` when the inward
condition holds. At `s=0`, fold the two equal links along the requested
direction and use zero terminal wrist pitch. A complete proximal yaw and
pitch allow all folded source meridians.

| W pitch interval | Analytical full-pointing set for unit proximal links |
|---|---|
| ±45° | Empty. Position reach is nonempty. |
| ±60° | Closed radial band `1.25 <= rho <= 1.75`. The transverse and inward-reach upper bounds both equal 1.75. |
| ±80° | The radius-0.25 contact sphere and closed bulk band `0.25+2 cos(80°) <= rho <= 1.75`. |

The authored-decimal radius comparisons for the rational boundaries use
integer squared radii, including coordinates such as `(0.15,0.20,0)`.
The irrational 80° boundary uses an integer enclosure of the unique root
of `8x³-6x+1` on `(0,1/2)`. Computed coordinates within the floating point
guard remain open near a boundary. A computed locked-shell contact with
missing generating information also remains open. Its one-ULP authored
neighbor can be excluded by the reviewed locked-shell position predicate.

## Nonnegative half-pitch reflection

With the first four joints unrestricted, choose the canonical wrist pitch
in `[-90°,90°]`. A negative wrist pitch maps by
`(q1+pi, pi-q2, -q3, -q4, -q5)`. The shoulder and elbow reflection keeps
the wrist center. The wrist yaw and pitch signs compensate for the reflected
frame, keeping the tool direction. The model recovers legal lifts and checks
reported poses by forward kinematics. A tightened first-four joint disables
this shortcut. The center XY section recovers all 8,920 ideal FULL samples
for W's half-pitch control.

The closed five-stop exclusion and reviewed locked-zero exclusion continue
to apply only within their checked profiles. Other pitch or coupled-wrist
limits use the direct reference and can remain open. In the mixed challenge,
movement between categories is recorded per point. A smaller set of open
headings in a changed FULL cohort is not a paired improvement claim.

```sh
node docs/paper/interactive/pointing_lab/check_uru_02d_evidence.cjs
node tests/check_uru_02c_full.cjs docs/paper/interactive/pointing_lab --02d
```
