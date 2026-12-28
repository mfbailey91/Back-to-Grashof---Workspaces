# Families B and D pointing controls

These derivations apply to the explicit ideal 5R source geometries below. Revolute coordinates are unrestricted, links are rigid, and collision is outside the model. The task fixes the Cartesian tool point \(p\) and the unit tool direction \(d\). Full pointing means every \(d\in S^2\) has a source assembly at that point. This definition allows different assemblies and singular poses. It makes no statement about path connectivity or continuous tracking. [Fixed-position kinematic decomposition](FIXED_POSITION_KINEMATIC_DECOMPOSITION.md)

## Physical geometry

The home frame has shoulder origin \(O=(0,0,0)\), first link endpoint \(E=(a,0,0)\), wrist \(W=(a+b,0,0)\), and tool point \(P_0=(a+b+c,0,0)\). The home tool frame is the identity and its pointing axis is \(+x\). Use \(a,b>0\) and \(c\ge 0\). A zero terminal offset retains the fifth joint and direction definition. Positions and lengths use the same unit. Joint rotations are right-handed radians in physical order.

| Family | Joint 1 | Joint 2 | Joint 3 | Joint 4 | Joint 5 | Parent / leaf |
| --- | --- | --- | --- | --- | --- | --- |
| B · R–U–U | \(z@O\) | \(z@E\) | \(y@E\) | \(z@W\) | \(y@W\) | SRUU / URUU |
| D · S–R–R | \(z@O\) | \(y@O\) | \(z@O\) | \(y@E\) | \(y@W\) | SSRR / USRR |

These are space home axis lines. Each line moves under its proximal joints. The B base and first shoulder axes are parallel and separated by \(a\). Each U consists of two intersecting orthogonal revolutes. D's first three revolutes are concurrent and realize the ZYZ chart on \(SO(3)\). D's third and fourth axes have separation \(a\), and the fourth and fifth axes stay parallel.

## B · Rotating offset base

Write \(w=p-cd\), with cylindrical coordinates \(R=\operatorname{hypot}(w_x,w_y)\) and \(Z=w_z\). The first joint places the first universal at any point on the circle of radius \(a\) in the horizontal plane. The shoulder U can point the length-\(b\) segment toward any direction. The last U can then point the tool toward any direction in the resulting forearm frame.

The squared distances from \(w\) to this circle span the interval

\[
 (R-a)^2+Z^2\ \le b^2\ \le (R+a)^2+Z^2 .
\]

This inequality is necessary and sufficient for the requested \(d\). For \(R>0\), write \(\Delta=q_1-\operatorname{atan2}(w_y,w_x)\), and denote the two distance bounds by \(D_-^2,D_+^2\). One solution is \(\Delta=2\operatorname{atan2}(\sqrt{b^2-D_-^2},\sqrt{D_+^2-b^2})\). This form includes both tangencies and avoids division by \(R\). At \(R=0\), all base positions have the same distance and any base angle is allowed if the bounds hold. In each case the two universals follow by yaw and pitch inversion in their upstream frames.

### Full and partial pointing

Let \((r,z)=(\operatorname{hypot}(p_x,p_y),p_z)\). Project the radius-\(c\) sphere centered at \(p\) into the meridional half-plane. Its exact image is

\[
K=\{(R,Z): R\ge 0,\ (R-r)^2+(Z-z)^2\le c^2\le (R+r)^2+(Z-z)^2\}.
\]

For a fixed \((R,Z)\), the free azimuth of \(w\) makes its distance to \(p\) vary continuously between the two displayed bounds. When \(c=0\), \(K\) is a point. When \(r=0\), the bounding circles coincide and \(K\) is a semicircle. Neither special case requires azimuth division.

With \(D_-(R,Z)=\lVert(R-a,Z)\rVert\) and \(D_+(R,Z)=\lVert(R+a,Z)\rVert\), the directions are all feasible exactly when

\[
 \max_K D_-\le b\le\min_K D_+ .
\]

There is at least one feasible direction exactly when

\[
 \min_K D_-\le b\le\max_K D_+ .
\]

For sufficiency of the latter, join a minimizer of \(D_-\) and a maximizer of \(D_+\) by a path in \(K\). A path exists because \(K\) is the continuous image of the sphere. If neither endpoint is already feasible, then \(D_+\) crosses \(b\) along the path. At that crossing, \(D_-\le D_+=b\). The extrema therefore distinguish FULL, PARTIAL, and NONE without assigning reachability from sampled inverse kinematics.

Each extremum is a finite candidate comparison. Test the objective center, if in \(K\). On each bounding circle test its nearest and farthest points relative to that objective center, retaining those with \(R\ge0\). Every point on either bounding circumference with \(R\ge0\) satisfies the other inequality defining \(K\). Test the circle intersections with \(R=0\) if present. The line \(R=0\) contributes only those intersections. A constant-distance circle arc needs one representative. These cases include all interior and boundary extrema. The runtime records this as an exact implicit predicate evaluated in floating point.

For the meridional slice use \((a,b,c,r,z)/L\), \(L=a+b+c+\lVert p\rVert\). The chosen geometry signature and world vertical axis accompany these five values. Recover \((r,z)\) by multiplication by \(L\), and revolve about the vertical axis to recover the physical workspace. The radial coordinate \(r\) does not encode height and cannot replace \((r,z)\). The origin and the axial line are valid queries.

At \((a,b,c)=(0.5,1,0.2)\), \(p=(0.8,0,0)\) is strictly full. The bounds \(R\in[0.6,1]\), \(|Z|\le0.2\) imply \(D_-^2\le0.29\) and \(D_+\ge1.1\). At \(p=(1.4,0,0)\), \(d=+x\) satisfies the interval and \(d=-x\) violates the nearest distance bound. At equal radial distance to the first target, \(p=(0,0,0.8)\) is partial. The equatorial radii 0.7 and 1.3 give the two full-pointing limiting contacts.

For the fixed virtual section \(d=(\cos\lambda\sin\beta,\sin\lambda\sin\beta,\cos\beta)\), let \(h=p_x\cos\lambda+p_y\sin\lambda\). The direct oracle specializes to \(F^2\le4a^2R^2\), where
\[
 R^2=r^2-2ch\sin\beta+c^2\sin^2\beta,\qquad
 F=\lVert p\rVert^2+c^2+a^2-b^2-2c(h\sin\beta+p_z\cos\beta).
\]
Changing beta evaluates a direct section predicate. Component coverage measurements depend on a separately verified frozen-leaf trace.

## D · Spherical shoulder with two parallel hinges

Choose a plane through \(O\) containing \(w=p-cd\) and \(d\). When these vectors are collinear, choose any compatible plane. In that plane a two-link triangle with wrist at \(w\) exists if and only if

\[
 \delta=|a-b|\le\lVert w\rVert\le s=a+b .
\]

Necessity follows from the triangle inequalities for the first two physical links irrespective of their plane. For sufficiency choose an upper direction \(u\) from a planar triangle solution and plane normal \(n\). The shoulder rotation with columns \((u,n,u\times n)\) maps its home \(xz\) plane onto the chosen plane. Rotate the two downstream \(y\)-hinges inside the plane to align the forearm and then the tool. Euler inversion uses a free angle at either ZYZ pole. When \(w=0\), feasibility requires \(a=b\). Choose \(u=d\) and fold the forearm back to \(O\).

Varying \(d\in S^2\) spans all wrist radii between \(|\rho-c|\) and \(\rho+c\), where \(\rho=\lVert p\rVert\). All headings are feasible precisely when this interval lies in \([\delta,s]\), and some heading is feasible precisely when the intervals intersect. The full-pointing set of physical radii is

\[
 [0,s-c]\cap\bigl([0,c-\delta]\cup[c+\delta,\infty)\bigr).
\]

Discard empty intervals and preserve singletons. Equal proximal links merge the two full-pointing parts where they meet. For \(a=1,b=0.8,c=0.3\) the full set is \([0,0.1]\cup[0.5,1.5]\). At \(\rho=0.3\), the outward heading puts \(w\) at the origin and is blocked, while the inward heading puts \(\lVert w\rVert=0.6\) and is feasible. D's direct workspace coincides with A's by this independent construction. The physical axes, mechanism leaves, singularities, and traced components remain architecture-specific.

The ordered parent query is \((a,b,c,\rho)/(a+b+c+\rho)\) with explicit virtual ground role and D axis signature. Inverting the normalized coordinates requires the perimeter scale. At \(\rho=0\), virtual ground has zero length and its physical endpoint remains defined.

## Implementation and independent checks

The [offline backend](../paper/interactive/pointing_lab/families_bd.js) evaluates the direct predicates and constructs physical joint angles. It works with length normalized by \(L_* = \max(a,b,c,\lVert p\rVert)\). Its numerical comparisons use \(64\epsilon_{64}\) in these units. The returned margins are dimensional. The contact flag indicates near equality in the governing inequalities. A zero inequality margin can occur inside a workspace, such as D at its folded wrist when \(a=b\). The direction singular flag reports triangle or base contacts and the indicated IK chart degeneracies. It does not replace the independent closure Jacobian rank diagnostic.

Use the [focused test](../../tests/test_pointing_families_bd.py) with `PYTHONPATH=src python -m pytest tests/test_pointing_families_bd.py` and Node on the executable path. The tests put joint angles from the offline backend into the project's independent [space POE evaluator](../../src/grashof_workspace/spatial_experiments/serial_chain.py). They check nominal and boundary classifications, forward-generated requests, repeated and coincident constraints, A/D radial agreement, and rotating-base axis invariants. The workspace predicates and joint constructions are independent of child tracing. Their values may inform a seed, while a child solver and a separate source FK check provide measured closure evidence.


## Mathematical references

The source POE conventions and geometric Jacobian use the background in Lynch and Park, *Modern Robotics* (Cambridge University Press, 2017), chapters 4 and 5. [Forward kinematics](https://modernrobotics.northwestern.edu/chapters/chapter4/) · [Velocity kinematics](https://modernrobotics.northwestern.edu/chapters/chapter5/)

McCarthy and Soh, *Geometric Design of Linkages*, second edition (Springer, 2011), gives the linkage analysis background for planar, spherical, and spatial kinematic chains in its corresponding analysis chapters. The specific B and D formulas above follow from the explicit home axes in this document. [Geometric Design of Linkages](https://link.springer.com/book/10.1007/978-1-4419-7892-9)
