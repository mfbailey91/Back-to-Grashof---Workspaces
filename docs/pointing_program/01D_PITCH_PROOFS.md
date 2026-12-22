# 01D · Shoulder pitch connectivity and open sweeps

The physical model is the ideal unrestricted URU with a fixed tool tip. The 01C pitch-turn criterion still decides closed turns and nonzero pitch winding. Apply it before making any yaw requirement. An unreachable target has no assembly. An incomplete pitch image precludes a full pitch sweep. On the axis a full pitch image passes the meridional test. For zero terminal length, full pitch requires the equal-proximal-link fold at the origin and that fold already admits a closed turn. The remaining domain has $r>0$, $|z|>0$, $c>0$, a full pitch image, and neither closed-turn route.

## C · Full pitch on one component

Use the notation of the [01C pitch proof](01C_PITCH_TURN.md). The yaw projection is feasible at a given $H$ exactly when $\ell^2\ge0$ and $D\le ag+b\ell$, since $ag\cos(s-\arg G)$ ranges over $[-ag,ag]$. Both $g$ and $\ell$ increase weakly with $|H|$ when $\ell$ is real. Thus the full-yaw condition is feasibility at $H=0$, namely

$$
r\le c,\qquad D\le a|z|+b\sqrt{c^2-r^2}.
$$

This is also the intersection of the proximal diagonal interval with the transverse projected terminal triangle from 01C.

If yaw is incomplete, $H$ cannot vanish and each connected assembly has a constant sign $\varepsilon$ of $H$. Use the fixed pitch direction $\operatorname{sgn}_+(K)(-\varepsilon r,z)/\rho$ in the $(\cos s,\sin s)$ plane. At $x=|H|$ its positive violation is tested by

$$
L(x)=D+\frac{a(rx+z^2)}{\rho}-b\sqrt{x^2+c^2-r^2}.
$$

At $x=r$ it is positive by failure of the meridional test. If $c\ge r$, it is positive at zero by failure of full yaw, and it is concave between zero and $r$. If $c<r$, on the real domain $\ell\le cx/r$ because the difference of their squares is $(r^2-c^2)(1-x^2/r^2)$. The resulting affine lower bound on $L$ is positive at zero and equals the positive aligned value at $r$. Thus the selected pitch never occurs in that assembly.

If yaw is full, take the closed half of the yaw circle with $J\ge0$. It contains all values of $H$, and changing $J$ to $-J$ leaves the projected condition unchanged. For $\omega=s-\arg G$, the allowed cosine interval has endpoints obtained by intersecting $[-1,1]$ with $[(K-b\ell)/(ag),(K+b\ell)/(ag)]$. The endpoints are continuous in yaw because $g>0$ and every slice is feasible. The two corresponding closed bands of $\omega$ on the two semicircles are path connected individually. A path can first move along an interval to its midpoint, follow that midpoint through yaw, then move along the target interval. The two bands meet exactly when $\omega=0$ or $\pi$ is admissible somewhere. The more favorable of these has left side $|D-ag|$, so the meeting test is $Q(g)=b^2\ell^2-(ag-D)^2\ge0$ somewhere in $[|z|,\rho]$.

When there is no meeting, the sign of $\sin(s-\arg G)$ is invariant on a connected component, including across changes in the sign of $J$. The possible $\arg G$ lie in an interval shorter than $\pi$, and a single $\omega$ semicircle has length $\pi$. Their sum misses part of the pitch circle. In particular at the P-SEPARATE target with positive height, pitch zero has positive sine sign and pitch $\pi$ has negative sign. The exact $K=0$ case is included. If $K=0$ and $Q\ge0$ somewhere, that slice admits every pitch and 01C already supplies a closed turn.

When the projected bands meet, their connected union contains the complete pitch image. To see that the connection is physical, take $X=(K-ag\cos\omega)/b$ and $V_d=\sqrt{\ell^2-X^2}\ge0$. In each projected configuration choose $q_4\in[0,\pi]$, $q_5\in[0,\pi/2]$ with

$$
c\cos q_5(\cos q_4,\sin q_4)=(X,J),\qquad c\sin q_5=V_d,\qquad
e^{i(s+q_3)}(b+X+iV_d)=G-ae^{is}.
$$

The distal equation has a solution since the squared moduli of its two sides equal $b^2+\ell^2+2bX$. The fiber over each projected point is a product of its wrist and elbow solution sets. The wrist solution is unique except at the pole where $q_4$ fills $[0,\pi]$. The elbow solution is unique modulo a turn except when the equation vanishes on both sides, where $q_3$ fills the circle. At $\ell=0$ the transverse wrist direction remains defined, including either limiting chart as needed. Every fiber is connected. The total selected lift is compact. A separation of it would yield disjoint closed images covering the connected projected base, because no connected fiber could intersect both sides of the separation. Hence this physical lift lies in a connected assembly with full pitch coverage.

For exact inputs the quadratic $Q=-Ag^2+2aDg+b^2\Delta-D^2$ has its maximum at the clamped $aD/A$ when $A>0$, and at $\rho$ when $A\le0$. Its value at the unclamped vertex is $b^2(A-K)^2/A$. For $A\ne0$ the roots are $(aD\pm b|A+\Delta|/2)/A$. At a squared endpoint, compare $2aD\sqrt{g^2}$ with $Ag^2+D^2-b^2\Delta$ by retaining the sign of the right side before squaring. All root inclusion and vertex comparisons use exact squared lengths.

## S · One nondecreasing open pitch sweep

Assume the positive case of C in the remaining domain and reflect to $z>0$. The half-yaw chart has $t=\operatorname{atan2}(H,z)\in[-\beta,\beta]$, $\beta=\operatorname{atan2}(r,z)$, and $g=z/\cos t$. Set $s=t-\pi/2+\delta+w$, with $\delta=0$ for $K>0$ and $\pi$ for $K<0$. A slice admits $\pm[m(t),B(t)]$ for $w$, where $m$ and $B$ are the arccosines of the upper and lower ends of the allowed cosine interval, respectively. Put $\psi=\min(\pi/2,B)$. Write $\tau$ for the first nonnegative $t$ with $m(t)=0$.

Full pitch requires $D+az\le bc$. This follows by taking the vertical pitch that maximizes the signed $z\sin s$ term, at which the left side is independent of $H$. At $t=\pm\beta$ this bound admits $w=\pm(\pi-\beta)$. The path therefore starts at $(-\beta,\beta-\pi)$, travels to $(-\beta,-\psi(\beta))$, follows $-\psi(t)$ to $t=-\tau$, and moves along that slice to $w=0$. It follows $m(t)$ to $t=0$, moves along that slice to $w=\psi(0)$, follows $\psi(t)$ to $t=\beta$, and travels on that last slice to $w=\pi-\beta$. Every held-yaw leg is in one closed admissible interval. The endpoints differ by a full positive pitch revolution and by half a yaw revolution.

One has $m\le\psi$ because $D+b\ell\ge0$. Where $\psi<\pi/2$, the numerator $D-b\ell$ is positive and decreases with $|t|$, while $ag$ increases. Thus $\psi$ increases weakly with $|t|$, making the two outer traveling legs monotone in the driven pitch. The only remaining sign is along the return from the first contact to the transverse slice. When $\tau>0$, $Q<0$ before the first root as a function of increasing $g$ from $z$, and yaw feasibility rules out $D-ag>b\ell$. Hence $f(g)=(D+b\ell)/(ag)<1$ strictly before the first root, with $f(g_0)=1$. If $\Delta\ge0$, $f$ is decreasing and could never reach that first root from below. For $\Delta<0$, its derivative has the sign of $-D+b|\Delta|/\ell$. As $g$ increases, this expression decreases and can change sign only from positive to negative. A negative derivative before the first root would force a prior maximum above $1$, contradicting its definition. Thus $f$ increases weakly up to the root and $m=\arccos f$ increases weakly as the path moves back toward $t=0$. At $\ell=0$ use continuity. All joins preserve the real lift of the driven pitch.

### Physical joins

On ordinary pieces, use the signed terminal coordinates of the C proof and recover the elbow by dividing the two complex distal vectors. For $K>0$ the relative target vector is $g-ae^{iw}$. If $g<a$ at the selected contact, its argument crosses from $+\pi$ to $-\pi$ as $w$ changes sign, so add one turn on the departing continuation. For $K<0$ the corresponding vector is $g+ae^{iw}$ and has a positive real part at the contact. The effective distal vector $b+X+iV_d$ remains in the closed upper half-plane.

At an aligned first contact, the initial aligned motion extends all the way to $w=0$ and crosses a wrist pole. Hold $q_4=\pi$ for $K>0$ or $0$ for $K<0$ on that aligned part. Use $q_5=\operatorname{atan2}(V_d,-\operatorname{sgn}(K)X)$ throughout. The adjacent nonaligned leg has $J>0$ and tends to this signed representation because the contact has $X=-\operatorname{sgn}(K)\ell$ and $\ell=c>0$. If the first contact is not aligned, both aligned end movements terminate at or outside $|w|=\pi/2$ and the sign of $X$ stays fixed on them.

The distal diagonal vanishes only at $K>0$, $w=0$, $g=a$ and $\ell=b$. At $g=a$,

$$
Q(a)=-(\ell^2-b^2)^2/4,
$$

so the last equality follows at a contact. Here $K=A>0$ and $a>b$. The incoming held-yaw leg has $w<0$, $g=a$ and $b+X=a^2(1-\cos w)/b$. The two complex arguments both tend to $\pi/2$, so the incoming elbow tends to zero. With $\tau>0$ the departing leg has $g<a$ and $X=-\ell$, with real effective distal part $b-\ell>0$. The identity

$$
ag-A-b\ell=\frac{A(g-a)^2}{ag-A+b\ell}
$$

gives $w/(a-g)\to\sqrt{A}/(ab)$. Consequently the departing elbow tends to $-\arccos(-b/a)$. If $\tau=0$, departure is at the same yaw with $w>0$, and the first and second arguments tend to $-\pi/2$ and $\pi/2$, yielding $-\pi$. At the contact hold yaw, pitch and the physical wrist pair fixed while moving the free elbow between these limits. When the contact is aligned, that wrist yaw is $\pi$; at a nonaligned contact it is $\operatorname{atan2}(J,-b)$.

At $\ell=0$ set $X=V_d=0$. The remaining nonzero terminal displacement is lateral, so the wrist pair is continuous. The projected angular interval may be a singleton and its zero-length motion leg can be dropped while preserving the event. Reflect $q_2,q_3,q_5$ and reverse the parameter for negative height. Add world azimuth to restore the physical yaw. Both transformations preserve the pinned tip, and parameter reversal after reflection makes pitch increasing again.

The construction proves an open monotone sweep for the stated C-positive cases. It supplies no regular-only or prescribed-start guarantee. The half-turn yaw endpoint difference makes the two physical endpoints distinct and no closing segment is present.

## Numerical replay near a fold

Near a folded sheet contact the distal arguments can change rapidly over an arbitrarily short interval of pitch. The replay uses a monotone fourth-power change of parameter on the adjacent legs. It leaves their physical trajectories and the driven-angle monotonicity intact. Anchoring the signed terminal factors at the exact contact avoids cancellation in the one-sided numerical limits. A frozen independent set of 224 rational queries exercised contact perturbations, exact equality, rescaling, azimuth rotation and height reflection. All 80 open sweeps in that set passed the physical replay after the refinement. Earlier depth-limited receipts remain available.
