# 06K.2 independent free-prefix readback

Given a rational tip, a rational nonzero heading and an inline tool length, the reader normalizes the heading in a quadratic field and constructs the wrist as \(w=p-cd\). Positive rational heading rescalings use the same canonical input to the field. The squared Cartesian wrist radius must be in the closed interval \([156100,624100]\) mm². Inside that interval, the elbow satisfies \(E\cdot w=k\), where \(s^2=w\cdot w\), \(k=(s^2+a^2-b^2)/2\), and \(D=a^2s^2-k^2\).

Write the shoulder floor as \(F=-a/2\). The sign of

\[
k w_z-Fs^2 + \sqrt{D(s^2-w_z^2)}
\]

determines whether the shoulder half-space intersects the elbow circle. Equality retains contact. The wrist constraint asks for the **minimum** \(E\cdot d\) on that clipped circle. It is enough to test the unrestricted minimizing elbow against the shoulder floor. With \(q=w\cdot d\) and \(P=s^2-q^2\), the sign of

\[
(k w_z-Fs^2)\sqrt{P}-(s^2 d_z-qw_z)\sqrt D
\]

does this test. The reader compares the signs of the two terms first and squares only when their relative magnitudes determine the sign. If the minimizing elbow is permitted, its objective is \((kq-\sqrt{DP})/s^2\). At \(D=0\) there is a single elbow. At \(P=0\) the wrist objective is constant. In these cases the value is \(kq/s^2\).

If the unrestricted minimizer violates the shoulder floor, the clipped minimum is at one of the shoulder-rim intersections. Take \(U=w_x^2+w_y^2\), \(K=k-Fw_z\) and \(T=(a^2-F^2)U-K^2\). Intersecting the Cartesian line \(w_xE_x+w_yE_y=K\) with the circle \(E_x^2+E_y^2=a^2-F^2\) gives the lesser objective directly,

\[
\frac{F d_z U + K(w_xd_x+w_yd_y) - \sqrt T\,|w_xd_y-w_yd_x|}{U}.
\]

The final sign compares the minimum with \(w\cdot d-b\cos(130^\circ)\) using outward bounds. An undecided sign remains `OPEN`. This proof path uses Cartesian intersection and exact algebraic sign predicates instead of the producer's projected arc construction. The numerical chart readback checks interval order and seam endpoints and measures deficits at the three registered locations of each interval. Those observations carry no heading grade.

Each published signed pose must satisfy the literal joint stops and reproduce the wrist, elbow, tip and direction under the independent screw model. The reader repeats the calculation at both J7 endpoints. For nonaxial elbows sufficiently separated from a prefix stop, it also checks the complete pair of physical bearings and the allowed regular bend pairs from transverse-cosine tests. At a declared straight elbow or wrist it independently reopens the allowed spin intervals and verifies their endpoints. A numerical enumeration within the configured switch tolerance is recorded as unchecked. Axial elbow bearings form a continuous family, so representative bearings there are not counted as an exhaustive enumeration. These checks concern one direction at one tip.
