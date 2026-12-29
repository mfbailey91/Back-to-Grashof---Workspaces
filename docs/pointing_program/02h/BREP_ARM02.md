# Arm 02 Typical90 analytical boundary

The model is calibrated at ordered lengths `(8/5, 6/5, 1/5)` with the
simultaneous Typical90 stops. The region describes full pointing with coaxial
roll free. The radial distance is `r`, with bounds `r_i` and `r_o`.
Use `Z=|z|` and `Y=|y|`. The ten-degree yaw rotation maps `(x,Y)` to
`(h,d)=(-Cx+SY,Sx+CY)`.

## Signed charts

The middle support uses `(r,ψ)` on the exact closed rectangle
`r_i ≤ r ≤ r_o, 0 ≤ ψ ≤ π/2`. Write `k=bc/a`, `w=cos(ψ)`,
`Z=t0(r)+kw`, and `d=c sin(ψ)`. Then
`D(r,w) = r² − Z² − d²` decreases with `w` because
`t0(r) k > c² − k²`. Its minimum factors as

```text
D(r,1) = (r + t1(r))(r_o − r)(r − (a − b + c))/(2a).
```

This proves `h=√D>0` except at the two signed outer corner copies.
The meridian identity `h²+(Z−a)² = (b−c cos(psi))²` places the strip on the
inner torus branch. At `ψ=0` it gives `d=0, Z=t1(r)`, exactly
the rear-sphere curve at 170 or 190 degrees. At `ψ=π/2` it gives
`d=c, Z=t0(r)`, exactly the low-plane trim. On the low plane
`h²=r²−Z²−c²` stays positive for `0 ≤ Z ≤ t0(r)` by the strip inequality
at `ψ=π/2`. The signed low charts meet at `Z=0`.

The two radial supports use stereographic coordinates
`(y,z)/(r+x)`. The omitted center `(-r,0,0)` violates the rear-sphere
clip because `t1(r)>0`. The azimuth notch removed from each radial
support is a disk. Its upper and lower rims are arcs at `Z=t1(r)` on
the inner sphere. Each rim collapses to one vertex on the outer sphere.
The remaining radial surface is a disk with one outer trim loop.

With `(r,ψ)` as written, the middle chart has outward orientation
`s_y s_z`. The local `h` component of its ordered cross product is
`−(r/a)c cos(ψ)`, opposite the regular outward `h` component.
The signed rotation to XYZ has determinant `−s_y s_z`. For the low chart
the local cross product points toward decreasing `d`, giving outward
orientation `−s_y s_z` after the same transformation. The rear chart
uses `(r,θ)` and orientation `−s_z`. The raw cross product is
proportional to `−s_z` times the radial vector of that shifted sphere.
At its chart origin the radial stereographic cross product points along
positive X. This yields orientation `+1` on the outer radius and `−1`
at the inner wall.

## Pole link

At `Z=r_o−ε`, set `v=x²+y²`,
`v*=2 r_o epsilon−epsilon²` and
`v0=2 (b−c) epsilon−epsilon²`. For `0 < ε ≤ 1/100`,
the inner radial shell is inactive and the active lateral branch has
`u=c−(v−v0)/(2b)>0`. Between `v0` and `v*`, define

```text
K(v) = (1−v0/v)(c/b−(v−v0)/(4b²)).
K'(v) = (4bc v0 + v0²−v²)/(4b² v²).
```

The middle clearance is equivalent to
`sin²(theta+10deg) >= K(v)` in that sector. The checked rational bound
`a epsilon (r_o+b−c−epsilon) < bc(2(b−c)−epsilon)` gives `K'(v)>0`.
Each near-pole horizontal section thus has one continuous, positive radial
boundary around its center and tends to the same physical pole vertex.
Along the outer radial-middle trim, cancelling the shared factor
`1−cos(psi)` gives the limiting squared sine of the azimuth deficit
`a c/(b r_o)`. The reported half-angle is
`170 degrees − asin(sqrt(a c/(b r_o)))`.

## Readback

The graph has 12 bounded oriented faces, 28 shared regular edges and
18 vertices. Opposite coedges use the same global curve and independently
derived local parameter maps. The rear rims on the outer sphere have
dimension zero. Two separate contact records refer to those existing
vertices. The topological reader checks the directed loops, the local cycle
at each vertex and Euler characteristic 2 for the one shell.

The analytic edge descriptors store radius or signed shared support,
normalized parameter interval, endpoint IDs and common subdivision.
The incident reader re-derives each pcurve by substitution in the carrier
equations, then replays both evaluations at each endpoint and five interior
parameters. These numerical replay checks measure agreement. The exact
ownership, coverage and pole-link conditions use the inequalities above.
A face ledger can be read without any tessellation.

`brep.arm02.build(physical)` creates the graph and
`brep.arm02.reopen(graph, physical)` verifies its scope and incidence.
`edge_point` and `pcurve_point` use the canonical edge parameter.
A coedge with direction `−1` traverses it in reverse. The pcurve returns
local UV and `face_point` lifts these parameters to numerical XYZ.
