# 01C · Shoulder pitch turns in the ideal URU

The tool tip is pinned and all five physical joints are unrestricted. A turn is a closed configuration path on the five-angle torus. The result allows pauses and singular configurations. Regularity of an entire revolution remains a separate question.

## Projected closure

Rotate the target to $(r,0,z)$ and restore its world azimuth to the base yaw in every pose. At relative yaw $u$ set

$$
H=r\cos u,\quad J=-r\sin u,\quad G=H-iz,\quad g=|G|,\quad
\ell^2=c^2-J^2,\quad K=(\rho^2+a^2-b^2-c^2)/2.
$$

The downward-positive complex plane uses $e^{is}$ for shoulder pitch $s$. The elbow-to-target planar vector is $d=G-ae^{is}$. The wrist contributes lateral displacement $J$ and a planar vector of length $\ell$. When $\ell^2\ge0$, the two standard triangle inequalities for the projected forearm and wrist are

$$
|b-\ell|\le |d|\le b+\ell
\quad\Longleftrightarrow\quad
|K+a(z\sin s-H\cos s)|\le b\ell.
$$

The equivalence follows by squaring the nonnegative triangle bounds and using $g^2-\ell^2=\rho^2-c^2$. Necessity follows from the physical planar projection. For sufficiency, choose a triangle assembly in the plane, add lateral displacement $J$, and recover the unrestricted wrist angles from the resulting length-$c$ vector. This includes collapsed triangles. The maximum over $s$ on one yaw slice is $D+ag$, where $D=|K|$.

## Necessity for a closed turn

At $g>0$, the direction $f(u)=\operatorname{sgn}_+(K)(-H,z)/g$ maximizes the absolute value in the projected closure inequality. Use $\operatorname{sgn}_+(0)=1$. Along a closed mechanism path this direction has degree zero. For $z\ne0$ it stays in a fixed open half-circle. For $z=0$ and $g>0$ its sign is constant.

If the pitch angle has nonzero degree, its relative map to $f(u)$ also has nonzero degree and must attain coincidence. The projected inequality at that coincidence gives $D+ag\le b\ell$. If the path has $g=0$ at any time, feasibility already implies that inequality because the projection is independent of pitch there. Therefore a nonzero winding requires at least one fixed yaw slice with full pitch coverage.

The possible projected ground lengths form the interval

$$
\max\bigl(|z|,\sqrt{\max(0,\rho^2-c^2)}\bigr)\le g\le\rho.
$$

Since the fixed-slice inequality has nonnegative sides, it is equivalent on this interval to

$$
F(g)=(b^2-a^2)g^2-2aDg+b^2(c^2-\rho^2)-D^2\ge0.
$$

When $b\ge a$, convexity puts a maximum at an interval endpoint. When $b<a$, $F$ is nonincreasing on the nonnegative interval. The upper endpoint gives the meridian test $D+a\rho\le bc$. For $r\le c$, the lower endpoint gives the transverse test $D+a|z|\le b\sqrt{c^2-r^2}$. For $r>c$, the lower endpoint has $\ell=0$ and $g>0$, so it cannot pass. Thus any nonzero winding requires one of the two stated routes.

The implementation evaluates each route with squared-length fractions. With $A=a^2g^2$, $B=b^2\ell^2$, and $W=B-A-D^2$, the test is $\ell^2\ge0$, $W\ge0$, and $W^2\ge4AD^2$. Retaining the sign of $W$ matters even when the last test is an equality.

## Continuous physical construction

At an admitted fixed yaw and nonzero distal diagonal $d$, choose either sign of the triangle angle $\phi$ between the projected wrist and forearm. Recover the elbow and wrist from

$$
q_3=\arg d-\arg(b+\ell e^{i\phi})-s,\qquad
(X,Y,V)=(\ell\cos\phi,J,\ell\sin\phi).
$$

Here $V$ is positive down. For $J=0$ use $(q_4,q_5)=(0,\phi)$. Otherwise take $q_4=\operatorname{atan2}(Y,X)$ and $q_5=\operatorname{atan2}(V,\sqrt{X^2+Y^2})$. The fixed sign of $J$ keeps this wrist yaw on a single continuous half-circle. The triangle angle is evaluated from the two nonnegative half-angle radicands. Their zeroes are the exact inner and outer contacts. The physical wrist angles close without winding when $\phi$ returns.

When $g<a$, the curve $G-ae^{is}$ winds once around zero. When $g>a$, it winds zero times. In each case the effective forearm $b+\ell e^{i\phi}$ has zero degree because its direction is a continuous function of one triangle angle in a closed real interval. This gives winding $(0,1,0,0,0)$ for $g<a$ and $(0,1,-1,0,0)$ for $g>a$. The axial route has $g=0$ and keeps all but the shoulder pitch fixed. If $\ell=0$, the full-slice inequality forces $g=0$ and $a=b$. The folded proximal links then stay at the shoulder and the terminal attaches along the pitch axis. At $c=0$ both wrist angles are free.

When $g=a>0$, full coverage forces $b=\ell\ge a$. Write $G=ae^{i\beta}$ and $s=\beta+t$, $0<t<2\pi$. The distal direction has argument $\beta+t/2-\pi/2$ and the effective forearm argument is $\phi/2$. The one-sided elbow limits differ by a half-turn. At $t=2\pi$ the distal projected diagonal vanishes. Fix the shoulder pitch and wrist triangle angles, and rotate the free elbow by $-\pi$ to connect back to the initial pose. The in-plane contributions cancel throughout the dwell and the lateral terminal displacement stays fixed. Both signed distal branches give winding $(0,1,-1,0,0)$ with the chosen dwell. This constructs a closed monotone one-turn path on every passing slice, including the limiting cases.

## What the negative decision settles

On the equator, a failed transverse test prevents a feasible pose at $H=0$. A connected assembly therefore stays on one side of that plane. The maximizing pitch direction is fixed on that side and is excluded by failure of both routes. This proves that no connected assembly covers the pitch circle in these cases. The reviewed equatorial labels distinguish $c^2$ below the axial squared-distance interval from $c^2$ above it. The sign of $K$ selects the forbidden pitch direction and serves a different purpose.

Away from the equator the same degree argument rules out every nonzero winding when both routes fail. A full union image at such a target leaves full coverage on one component and an open sweep unresolved. A partial union image excludes full coverage on every component.

## Replays and challenges

The 400 equatorial queries reproduce 195 full pitch images, 156 constructive turns, and 39 full-image obstructions. The obstruction split is 32 below the axial distance interval and 7 above it. Each equatorial row also passes the direct axial and meridional interval tests. Across five sections, all 714 accepted default paths were replayed at 360 initial steps and compared with both physical position evaluations. Sixteen selected paths include a distal-fold dwell. The preparation used a different priority between available routes and selected eight dwells.

The independent non-grid check uses direct interval containment on 128 frozen targets. The varying-yaw challenge tries closed Fourier yaw laws while testing each projected distal triangle over a pitch sweep. It is a search for a contradictory candidate and carries no exclusion authority. The topological argument supplies the negative result.
