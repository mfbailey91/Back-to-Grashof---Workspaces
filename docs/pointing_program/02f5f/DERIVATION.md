# Fixed-tip full pointing with the 5E Narrow stops

At a fixed Cartesian tip p, every unit direction d must have one simultaneous legal configuration. The configuration can depend on d. The calculation uses the original ordered lengths, calibration and six joint definitions. J6 observes its calibrated range with tool roll free.

The signed yaw wedge follows by requiring the wrist-center disk projected in the horizontal plane to remain in one legal yaw sector. The elbow law of cosines gives the common shell from the radial extrema of the wrist-center sphere. Arm 06 has a stronger inner bound from the exact outward direction. These closed inequalities and the exclusion of simultaneous wrist failure are checked in [Domain and scope](derivations/DOMAIN.md).

For the positive sheet both shoulders are legal after the common conditions. In the negative sheet the two legal assemblies are tested simultaneously. A strict failure belongs to one of three families:

1. One shoulder and the opposite wrist fail.
2. The reflected pairing fails.
3. Both shoulders fail.

An opposite-wrist miss is an open patch on the backward heading sphere. The limiting mixed heights are enclosed by evaluating all four closed, continuously parameterized edges. The construction and independent use of the original wrist-radius equation are in [Continuous edge cover](derivations/CONTINUOUS_EDGES.md).

For both shoulders to fail, the upper-arm offset γ must be below η = 10°. Arms 02 and 10 retain separated shoulder intervals. For arm 06, the relevant wrist-radius interval is `[r-c,s10]`, where `s10=a cos(η)-√(b²-a² sin²(η))`. It shrinks to a point at `r=s10+c`. Put `D=(r²+s²-c²)/(2s)`. The upper height on a fixed wrist radius is

```text
D sin(η-γ) + √(r²-D²) cos(η-γ).
```

Inside the interval its derivative has the sign of `b(r²-c²)-c(a²-b²)-(b-c)s²`. The endpoint signs isolate the maximizing endpoint or this polynomial’s unique positive root. The independent reader reconstructs the objective from the meridional distance D, selects the mode in squared-radius coordinates and evaluates the small root using its conjugate. A separate interval maximization encloses the original objective on test radii across both maximizing modes. The shoulder exclusion uses the open interval `(-B,B)`. At a limiting shoulder contact a heading on the boundary may remain legal.

With height z, the negative sheet permits full pointing when z avoids each of `(L,U)`, `(-U,-L)` and `(-B,B)`. Equality with a single endpoint stays legal for that band. An overlapping band is checked on its own. A bound that straddles a decision stays OPEN. If analytical grading remains OPEN, a distinct inherited fallback may produce evidence without raising the analytical numerator.

[Continuous topology](derivations/TOPOLOGY.md) uses the open failure barriers, closed yaw envelope, global range covers and independent disk witnesses. It counts components of the Cartesian full-pointing workspace. The count gives no joint-trajectory assertion.
