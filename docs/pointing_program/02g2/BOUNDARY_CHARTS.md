# Boundary charts and reconstruction scope

All section coordinates are shoulder-centered. A closed physical interval
and a cut through an exported triangle mesh have separate records. The
section routines canonicalize a plane by its first nonzero coefficient
before deriving an orthogonal basis. They intersect the actual serialized
vertices with rational arithmetic and cancel internal coplanar edges.
Contact vertices and coincident spans are retained. A budget-limited line
bracket remains open.

## Signed Narrow full pointing

For the three calibrated profiles, the positive proof admits the intersection
of a spherical shell and the two signed yaw half-spaces. The existing wrist
clearance argument raises the inner radius of Arm 06. At fixed Y and Z, the
left endpoint is the greater of the inner sphere intersection and the yaw
wall. The right endpoint is the outer sphere intersection. The shell and
walls are closed. The outer apex and, where present, the inner apex are
represented by their algebraic definitions and outward enclosures.

The adaptive candidate samples angular meridian intervals with a common
endpoint at each apex. The refinement indicator measures chord deviation
at three interior parameters. This is sampled geometry. The negative
chart reopens the directed band ends and the parent radius-event roster,
then reconstructs the negative patches with common seam vertices. Its
off-axis contact fidelity and whole-layer qualification remain open.

## Typical90 full pointing

With ordered proximal lengths a and b and tool length c, the shell is
bounded by m+c and a+b-c, where m is the folded wrist radius. A nonempty
shell gives 2c ≤ a+b-m. Since m > a-b, this entails c < b. For a tip at
radius r and absolute height t, let t0 = (r²+a²-b²-c²)/(2a) and
u = a(t-t0)/b. The rear closure height is t1 = t0+bc/a.

When the omitted yaw ray has positive forward projection and transverse
separation d < c, put v = sqrt(c²-d²). The fixed-stop polar condition is

sqrt(r²+a²-2at-d²) + v ≤ b.

The first radicand equals b²+v²-2bu. Since v ≤ c < b, both sides of
sqrt(b²+v²-2bu) ≤ b-v are nonnegative. Squaring gives v ≤ u. Where the
ray does not project forward or d ≥ c, there is no omitted slice to
exclude. A pole is a single point, and the rear closure is included at
equality.

The seam clearance satisfies
r-t1 = (r-a+b-c)(a+b-c-r)/(2a). On the middle strip the function
r²-t²-c²+u² is convex, with its largest derivative at t1. That derivative
is negative because t1-ac/b ≥ a-b/√2+c[(m+b)/a-a/b] > 0. The last
inequality follows from m > a-b and c < b. Consequently the radicand
guard follows from its nonnegative value at t1. The limiting squared
lateral ratio on the outer pole is ac/(b(a+b-c)).

The Cartesian reader compares the signed lateral separation and squared
height allowance. It independently handles the shell, exact pole and
rear equality. The sampled surfaces meet at shared radial, lateral and
rear vertices. The report records their numerical volumes and mesh links
separately from the physical chart and any continuous topology claim.

## Reach

The Typical90 reach reader constructs the minimum distance to the closed
allowed wrist-center region. The side projection is clipped radially.
The polar part considers its interior, the side/cap join, the axis
segment, and the valid arcs of both spheres. The two arc eligibility tests
ensure each proposed nearest point lies on the active arc. Tool length c
bounds the distance. The interval estimate for each edge uses the
1-Lipschitz property of this distance. A cell is wholly classified only
when its distance enclosure separates the reach boundary.

The local Arm 02 rear chart is an exact independently verified subset of
this construction. The whole clipped surface and the global Narrow
projection remain held. Arm 08 retains its independently replayed
registered positions. Its outer and inner shells are measured in
float64 with stable summation and an independent axis-flux integral on
the same serialized triangles. Neither measured volume nor center
coverage determines whole-boundary fidelity.


A reflected octree enclosure for Arm 02 labels an entire cell YES only
when its upper distance bound fits inside the tool-length offset. The
lower distance bound certifies exterior cells. The remaining cells
appear in the explicit unknown partition. A separate Narrow enclosure
uses the shortest and longest wrist radii from the closed elbow band,
the tool length and the necessary signed yaw wedge distance. This
enclosure only establishes exterior cells. It preserves the rest as an
unresolved superset of reach.
