# Work 01D · Ideal URU assembly connectivity

Fix the Family A tip in base XYZ, allow free tool direction and roll, and treat each physical revolute angle as a circle. The home axes are z, y, y, z, y. Positive pitch turns local +x toward −z. Ordered lengths satisfy a,b > 0 and c ≥ 0. Singular configurations and pauses are allowed.

The atlas distinguishes an angle's full image over all assemblies, a covering component, a nondecreasing sweep, nonzero winding, a once-around loop, a monotone once-around loop, and a turn with positional rank three everywhere. Existence on some assembly and availability from a selected pose have separate decisions. The latter requires that exact start or a verified connector. The numerical paths use an unwrapped five-angle lift and carry separate physical verification.

## Shoulder pitch

Test the meridional and transverse fixed-yaw routes first. Either supplies a monotone turn. If both fail, the 01C degree argument excludes every nonzero pitch winding. Full yaw is unnecessary for a closed turn, as T2 demonstrates.

For the remaining elevated, reachable full-pitch cases, use \(p=(r,0,z)\), \(A=a^2-b^2\), \(\Delta=c^2-r^2-z^2\), \(K=(A-\Delta)/2\) and \(D=|K|\). One component covers pitch exactly when the full-yaw test \(Y\) passes and
\[
\max_{|z|\le g\le \sqrt{r^2+z^2}}[b^2(g^2+\Delta)-(ag-D)^2]\ge 0.
\]
Full pitch already supplies the independent vertical feasibility condition. The endpoints and possible interior vertex decide the inequality exactly. A negative discriminant is unnecessary for separation. Real roots can both lie outside the admissible interval. Equality can occur at an endpoint or a double root.

Failure of full yaw fixes the sign of the horizontal projection in each yaw strip. Each strip excludes a fixed pitch. With full yaw, the two inverse-cosine sheets meet precisely at a Q contact. If they remain disjoint, the sign of the relative pitch sine is invariant. In the elevated case, pitch zero and pitch π require opposite signs. P-SEPARATE has full marginal images in all five physical joints and a strict sheet separator for pitch. For the equatorial full-pitch obstruction, use the 01C argument on the two yaw strips.

At a contact, the compact lifted set with a nonnegative transverse terminal component and one half of yaw projects onto the connected sheet union. Its fibers are connected, including a wrist yaw interval at a pole and an elbow circle at distal collapse. This proves component coverage. The seven-leg construction adds a continuous nondecreasing pitch lift with net pitch 2π and net yaw π in magnitude. It crosses a wrist pole on a consistent signed representation and uses an elbow dwell at the distal collapse when required. See the companion proof for the precise exceptional joins. An open witness ends on a distinct physical pose and stores the actual five-angle displacement and wrapped endpoint mismatch. Only closed witnesses carry an integer winding vector.

## Five-joint decisions

| Joint | Full image and motion evidence | Regularity and selected start |
|---|---|---|
| Shoulder yaw | The worst-yaw slice decides full yaw. A constant feasible diagonal gives a monotone closed loop. Axial paths honor the selected diagonal and elbow sign. | Exact rank proof where recorded. An axial rotation may start at any verified axial pose. |
| Shoulder pitch | The exact image predicate is independent. M or T decides closed winding. The component and sweep criteria decide the remaining elevated full-image cases. | Selected and regular turns require their own witnesses or proof. |
| Elbow | The diagonal interval decides image coverage. A triangle lift with the appropriate fold law gives a once-around path for full coverage. | A general rank-three decision is unresolved. |
| Wrist yaw | The full-image pole construction gives a closed turn. A supported nonpolar construction may also be regular. | A pole witness can keep the tool axis stationary. Check its selected pose independently. |
| Wrist pitch | The signed wrist region gives image coverage and a continuous rim construction when full. Dwell events preserve the moving free coordinate and the fixed driven angle. | A marked pause alone supplies no rank or selected-start conclusion. |

## Evidence and extension

The frozen 01C input manifest, compact reference table, independent control predictions, new exact decisions and measured receipts use separate files. A finite set of samples tests a constructed path or challenges a theorem. The proof and its exact domain establish global results.

For a later stop calculation retain the common five-angle physical witness, exact contacts, signed chart changes, free-family intervals and the unwrapped offsets of each segment. Intersect those laws with permitted angle intervals in the physical joints. Static reachability needs one allowed pose. A continuous task needs an allowed connected traversal. A closed revolution also needs its endpoint relation and winding. This study stops before applying limits.
