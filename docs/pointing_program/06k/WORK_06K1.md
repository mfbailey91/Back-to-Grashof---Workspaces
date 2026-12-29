# 06K.1 · Grounded KUKA directional oracle

Given a fixed legal J1, express the tip and requested ray in the frame
rotated back by that angle. The center of the wrist is $w=p-cd$.
The elbow is in the $y=0$ plane, $E_x^2+E_z^2=a^2$. Its inner
product with $w$ is $k=(\lVert w\rVert^2+a^2-b^2)/2$. Write
$R^2=w_x^2+w_z^2$ and $D=a^2R^2-k^2$. For positive $R^2$,
the candidates are

$$
(E_x,E_z)=\frac{k(w_x,w_z)\pm\sqrt D(-w_z,w_x)}{R^2}.
$$

Negative $D$ excludes both candidates. Zero $D$ retains one
tangency. At zero projection $k>0$ because $a>b$, which excludes
the entire elbow arc. The radius floor $\lVert w\rVert^2\ge156100$
follows from J4's cosine bound. Each surviving elbow must satisfy both
$E_z\ge-a/2$ and $(w-E)\cdot d / b\ge\cos130^\circ$.

The interval arithmetic bounds every sign for the declared ray and
coordinates. An indeterminate order stays OPEN. Both constraints use
the same elbow. Stops are closed. Algebraically certified equality
can admit the exact stop even when its floating inverse angle differs
by rounding. Measured residual tolerances apply only to FK readback.

In the frame after J2 the forearm is
$R_z(q_3)R_y(q_4)e_z$. In the frame after J4 the marked direction is
$R_z(q_5)R_y(-q_6)e_z$. Nonzero bend has two representatives with
opposite bend sign and spin bearings separated by a half-turn. Each
spin interval spans at least a half-turn, so one sign admits a legal
spin. Changing the elbow sign changes the wrist's basis without
restricting the subsequent bearing. A zero wrist bend leaves J5
free. A zero elbow bend with nonzero wrist bend constrains J3+J5 and
leaves the interval of compatible splits. At both zero bends the
spins are independent. J7 is free within its admitted interval.

The narrower-spin control isolates a missing physical lift even when
both cosine cones hold. The four ordered regroupings preserve the
signed conditions. Family A has a different tangent map.

The unlimited torus uses the full elbow circle and the sphere of
possible wrist centers for all requested headings. The stopped
oracle evaluates one heading at a time. Its plotted finite fields
illustrate the grades and preserve unresolved points.
