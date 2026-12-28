# Family F · Offset R–S–R pointing control

Family F is one specified five-revolute source chain with three compound
positions. Repetitions of a joint word can have different geometry and role
assignments. Family E remains the distinct all-skew 5R investigation.

## Source geometry and role encoding

In a right-handed world frame let the home arm point along (+x). Use
(O=(0,0,0)), (A=(a,0,0)), (W=(a+b,0,0)), and tool home position
((a+b+c,0,0)). The local translations after the three compound positions
are (a e_x,b e_x,c e_x). Dimensions share one physical unit and joint
coordinates are in radians.

| Physical joint | Home axis anchor | Positive home axis | Role |
| --- | --- | --- | --- |
| (R_1) | (O) | (e_z) | Offset base revolute |
| (R_2) | (A) | (e_z) | Physical spherical yaw |
| (R_3) | (A) | (e_y) | Physical spherical pitch |
| (R_4) | (A) | (e_x) | Physical spherical roll |
| (R_5) | (W) | (e_y) | Transverse terminal hinge |

The physical spherical joint is the specified unrestricted (Z!Y!X)
chain. For (a>0), the first two axes are parallel and distinct. With the
tool fixed at (p), the role-ordered parent is (S_v-R-S-R).
Freezing one virtual angular coordinate yields candidate (U_v-R-S-R)
leaves. The real spherical joint is at (A). The virtual joint is at
(p). Its ground vector from (O) never plays the role of a physical axis.
The decomposition uses the existing fixed-position framework and keeps an
admission certificate separate from the ideal task predicate.
[Source geometry and FK](../../src/grashof_workspace/pointing_families/source.py) ·
[Fixed-position decomposition framework](FIXED_POSITION_KINEMATIC_DECOMPOSITION.md)

The ordered parent descriptor is ((a,b,c,r,z)/s), where
(r=operatorname{hypot}(p_x,p_y)), (z=p_z), and
(s=a+b+c+|p|). Signed height and ordered roles remain available.
Scaling back by (s) recovers the dimensional entries. The starting
unit axes are in the source signature. Child admission also retains the
ground/target frame and virtual chart state. A bipyramid section shown at
one target inclination is a section of this more detailed descriptor.

## Exact direction condition and physical lift

For desired unit (d), the required wrist point is (w=p-cd). Write
(R=operatorname{hypot}(w_x,w_y)), (Z=w_z). The distance from (w) to
the moving center (A(q_1)=R_z(q_1)a e_x) ranges over the closed interval

[
left[sqrt{(R-a)^2+Z^2},sqrt{(R+a)^2+Z^2}ight].
]

The intermediate link has fixed length (b). A suitable base angle exists
exactly when this interval contains (b). In the nonaxial case with
positive (a), solving the distance equation gives base angles
(phipmarccos((R^2+Z^2+a^2-b^2)/(2aR))), with
(phi=operatorname{atan2}(w_y,w_x)). The implementation evaluates the
offset with half-angle factors from the minimum and maximum distances.
This retains the separate near and far contacts. An axial wrist or the
explicit (a=0) alternate geometry leaves base azimuth free at an
attained distance, and the solver constructs a representative.

For each base branch let (f=(w-A(q_1))/b). Choose a unit normal (m)
to the plane spanned by (f,d). At collinearity any unit normal
perpendicular to (f) is valid. The three columns (f,m,f	imes m)
define an orientation (Q) in (SO(3)). The physical spherical joint
realizes (R_z(-q_1)Q), and the terminal hinge uses the angle
(operatorname{atan2}(-(Q^T d)_z,(Q^T d)_x)). Thus the distance condition
is sufficient as well as necessary, with actual five-joint coordinates.

At a physical (Z!Y!X) gimbal state with pitch (s_gpi/2),
(s_gin{-1,+1}), orientation determines
(mathrm{yaw}-s_g,mathrm{roll}). The solver records this gauge and a
representative with roll zero. Changing both physical revolute angles along
that gauge leaves (Q) fixed. The shoulder axes have rank two at the
state. Away from gimbal lock its alternate Euler representative is also
recorded. These representatives are not a count of global source
components, and the virtual chart cannot restore lost physical rank.
[Offline F direction predicate and lift](../paper/interactive/pointing_lab/families_f.js)

## Ideal workspace and limiting cases

For the specified B and F geometries the direction predicates agree at
every target and equal dimensions. Their ideal all-assembly pointing
workspaces are consequently equal. F reuses B's scalar extrema over the
meridional projection of the shifted wrist sphere, and constructs its own
physical witnesses. This equivalence does not identify physical shoulder
states, child geometry or component traces. The meridional extremum test,
sphere projection, and directed-section conditions are documented with
Family B.
[Family B scalar construction](POINTING_FAMILIES_BD.md)

At ((a,b,c)=(0.5,1,0.2)), the target ((0.8,0,0)) is FULL. For
example, the distance to the shoulder circle is bounded above by
(lvert0.8-avert+c) on the near side, and below by (0.8+a-c) on the
far side. Those bounds straddle (b). The target ((1.4,0,0)) is PARTIAL:
(+x) reaches a wrist point at distance 1.2 from the origin and its
near–far range contains (b). With (-x), even the nearest shoulder
stands 1.1 units from the wrist. At equatorial targets 0.7 and 1.3 the
radial direction attains a far and near FULL equality respectively. A
target beyond 1.7 lies outside ordinary position reach. The origin lies in
the orbital hole since (a+c<b).

The separate (a=0) alternate geometry has a spherical wrist surface of
radius (b). Its position set is the closed shell
(lvert b-cvertle|p|le b+c). Full pointing occurs only when the
wrist radii attainable by varying (d) collapse to (b): if (c=0) the
full set is the sphere (|p|=b); for (c>0) it is the origin alone
when (b=c), and empty otherwise. For positive (a), (c=0) is a
zero-offset tool case with the same B/F scalar interval criterion.
Floating tolerances admit numerical contact, and the displayed arm is
checked against the target and direction.

## Validation

The repository tests use a separate space-frame product of exponentials
with the specified home axis lines. They check the expected FULL,
PARTIAL, and NONE controls, analytic axial extrema, both tangencies and
base branches, collinearity, gimbal lifts, explicit limiting geometries,
scale and azimuth invariance, and the signed descriptor. They compare the
browser and native FK with independent source poses and difference the
independent POE path for the task Jacobian. Agreement with the existing B
classifier checks shared scalar routing. It does not substitute for
independent FK or the analytic fixtures.
[Family F tests](../../tests/test_pointing_families_f.py)
