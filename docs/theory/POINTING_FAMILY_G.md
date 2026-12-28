# Family G · Axial RRS

Family G is the ordered **R–R–S** member of the specified five-revolute
architecture set. The third physical joint is a ZYZ spherical wrist.
The home joint axes are world \(z\) at \(O\), \(y\) at \(E=a e_x\), and
\(z,y,z\) at \(W=(a+b)e_x\). The axes are applied in that moving-frame order.
The home tool position is \((a+b+c)e_x\) and the observed tool direction is
the moving \(+x\) axis. The link and tool lengths share one physical unit.

The fixed-position parent is \(S_v R R S\). Its fixed-azimuth child is
\(U_v R R S\). Only the first compound joint is virtual. The two proximal
revolutes and the three physical wrist revolutes remain individually visible
in the source coordinates and hardware view.

## Direction equation and physical inverse

At a fixed target \(p\), a requested unit direction \(d\) requires the wrist
center \(w=p-cd\). The two proximal revolutes reach the wrist surface

\[
w=R_z(q_1)(a+b\cos q_2,\ 0,\ -b\sin q_2).
\]

Write \(R=\sqrt{w_x^2+w_y^2}\). Membership is the union of the two exact
meridional equalities

\[
(R-a)^2+w_z^2=b^2 \quad\text{or}\quad (R+a)^2+w_z^2=b^2 .
\]

The positive and negative signed radial branches are both consulted, including
the folded spindle sheet. Equivalently this is the zero set of

\[
T(w)=(\|w\|^2+a^2-b^2)^2-4a^2(w_x^2+w_y^2).
\]

Its two factors are the original circle equalities with \(b^2\) subtracted.
At \(R=0\), base azimuth is free. Otherwise each accepted sign fixes an
azimuth offset of \(0\) or \(\pi\), and the signed radial coordinate and
\(w_z\) determine \(q_2\) by \(\operatorname{atan2}\).

The wrist can produce any unit direction. For the browser inverse it is
convenient to choose \(q_4=\pi/2\), an ordinary physical ZYZ configuration
away from the middle-angle singularities. In the proximal moving frame,
\[
R_z(\alpha)R_y(\pi/2)R_z(\gamma)e_x
=(-\sin\alpha\sin\gamma,\cos\alpha\sin\gamma,-\cos\gamma).
\]
This is a constructive inverse for \(\alpha,\gamma\), with a free azimuth
choice at the poles. Every returned representative is checked against the
five physical rotations of the source. The other directions and roll
configurations may belong to different components.

## Exact workspace classification

Let \(r=\sqrt{p_x^2+p_y^2}\), \(z=p_z\), and
\(D_\pm=\sqrt{(r\pm a)^2+z^2}\).
The dimensional minimum and maximum distances from \(p\) to the wrist
surface are
\[
m=\min(|D_- - b|,|D_+ - b|), \qquad M=D_+ + b.
\]
This follows from aligned and opposite wrist azimuths, for which the
extremization takes place on the two meridional circles. The wrist is a
continuous image of the connected two-angle torus, so its distances to \(p\)
fill \([m,M]\). Ordinary reachability is \(m\le c\le M\). The signed
ordinary-position clearance is \(\min(c-m,M-c)\).

For \(c>0\), full pointing requires the entire wrist sphere \(\{p-cd:
d\in S^2\}\) to lie in \(T=0\). If \(r>0\), a horizontal pointing circle
gives an interval of \(R\) values at fixed \(w_z\). The monic radial
quartic cannot vanish on that interval. If \(r=0\), insert \(t=d_z\) and
compare the \(t^2\) coefficients. The resulting equality
\(4c^2(z^2+a^2)=0\) forces \(a=z=0\). The constant coefficient then
requires \(b=c\), which is sufficient.

| Physical geometry | Full-pointing workspace |
| --- | --- |
| \(a>0,\ c>0\) | Empty, including ring, horn and spindle wrists |
| \(a=0,\ c>0,\ b=c\) | The origin only |
| \(a=0,\ c>0,\ b\ne c\) | Empty |
| \(c=0\) | The reachable wrist surface \(T(p)=0\) |

The direction set at a reachable point may have zero solid angle. `PARTIAL` means a nonempty proper subset of directions.
It does not require nonzero solid angle. The two exceptional full cases
have rank-deficient positional maps. At \(c=0\) the wrist contributes no
position motion. At \(a=0,b=c,p=0\) both terms in \(p=w+cd\) have tangent
variations in the same plane.

Near a reach boundary the browser compares the squared quantities by
exact integer arithmetic on the input numbers' decimal representations.
This separates contact from a positive clear band in ordinary position.
For a rounded zero-tool target whose equality cannot be established,
the direct result can be `UNKNOWN`. The equality inverse uses a
length-scaled residual and FK verification. These numerical checks
never produce a finite-thickness display of the wrist surface or the
direction curves.

## Direction section and globe

At fixed \(\lambda\), use
\(d(\beta)=(\cos\lambda\sin\beta,\sin\lambda\sin\beta,\cos\beta)\).
Inserting \(p-cd\) into \(T\) gives a trigonometric polynomial of degree
at most two. The finite evaluator isolates roots of the tangent-half-angle
quartic in two bounded charts. Their overlap covers \(\beta=\pi\).
Derivative partitions detect tangencies, and the original signed-radius
circle residual refines roots where the algebraic factors nearly meet.
Roundoff-sized multiple roots can retain an unresolved interval. This
does not assign positive arc length to a finite set. Algebraic full-circle
cases are handled before root isolation.

For the globe, fix \(q_2=\theta\) and intersect the horizontal wrist ring
with the sphere of radius \(c\) centered at \(p\). If \(r>0\), choose the
horizontal ray of \(p\) as the local \(x\) direction. Write
\(H=a+b\cos\theta\) and \(w_z=-b\sin\theta\). The horizontal coordinate
\(u\) of a wrist on that ray's component is
\[
u=\frac{r^2+(z-w_z)^2+H^2-c^2}{2r}.
\]
The perpendicular coordinate is one of \(\pm\sqrt{H^2-u^2}\) when
\(|u|\le|H|\). Roots of another degree-two trigonometric polynomial
partition the \(\theta\) domain. At an axial target, the equation in
\(\theta\) instead reduces to a scalar first harmonic and yields latitude
circles or polar points. The renderer receives verified heading points
or polylines sampled along these branches. The default sampling budget
is 96 over a full wrist cycle plus branch endpoints. Rendering can omit
poorly resolved subdivisions. A line or point on the sphere does not
fill a direction cell.

At \(a=1,b=c=.6,p=(1,0,0)\), the \(xz\) section is the whole great circle
although \(d=+y\) is missing. In any other great-circle plane through the
vertical axis, this control has only its two polar contacts. This
follows by substitution, which reduces \(T\) to a multiple of
\((\cos^2\lambda-1)\sin^2\beta\).

## Task obstruction and roll control

For an **axial** tool the task factors through two proximal angles and
two coordinates on \(S^2\): \((q_1,q_2,d)\mapsto(w(q_1,q_2)+cd,d)\).
Its rank is at most four and the smooth task image has no open subset
of the five-dimensional position-plus-pointing space. At a rank-three
fixed-position source the restricted pointing rank is at most one.
An extra continuum of source configurations may be internal roll at
fixed \(p,d\).

The regular fixture uses \(a=1,b=.6,c=.3\), \(p=(1.7,.2,.2)\), and
\(d=(1,2,2)/3\). The proximal coordinates are zero and the wrist
center is \((1.6,0,0)\). At this fixture the position rank is three,
the position-plus-direction rank is four, and augmenting position by
pointing azimuth gives rank four. The regular meridian with
\(\lambda=\operatorname{atan2}(2,1)\) contains finite \(\beta\) contacts
near \(0.841068670568\) and \(1.554972920564\) radians.

The analytical roll benchmark holds the proximal coordinates fixed and
uses \(Q(\theta)=Q_0 R_x(\theta)\) in the physical wrist. The tool point and
tool direction stay fixed. The reconstructed physical ZYZ coordinates
remain away from both poles and close modulo complete turns.
`analyticRoll(theta)` exposes the physical angles and the constant
virtual \(\lambda,\beta\). Its beta winding and pointing span are zero.
This benchmark is distinct from any trace produced by numerical
continuation. A measured ray can coincide with one of the two direct
section contacts without establishing the other contact on that
component.

The role-aware normalized parent descriptor is
\((a,b,c,r,z)/(a+b+c+\|p\|)\), with the axis signature carried separately.
The four-radii glyph and the bipyramid use \(\|p\|\) for virtual ground
length. An inclination slice restores the additional signed height
before evaluating a direction or workspace predicate.

This result concerns the specified axial tool. An off-axis tool offset
adds wrist-center dependence on roll about \(d\), which changes the rank
argument. That geometry and the all-skew family remain separate studies.

## Reproduction and related evidence

- [Production offline G evaluator](../paper/interactive/pointing_lab/families_g.js)
- [Independent POE and analytical tests](../../tests/test_pointing_families_g.py)
- [Fixed-position decomposition theory](FIXED_POSITION_KINEMATIC_DECOMPOSITION.md)
- [Existing family leaf query and source conventions](POINTING_FAMILIES_LEAVES.md)

Run `PYTHONPATH=src python -m pytest tests/test_pointing_families_g.py`.
The tests compare 90 independently generated configurations, check the
discrete and full-circle section fixtures, and forward-verify the
65-frame regular roll circuit. The tests use no numerical continuation.
