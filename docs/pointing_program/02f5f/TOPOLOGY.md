# Connected components of the three fixed Narrow arms

The checked counts are **two on arm 02, four on arm 06, and four on arm 10**. The objects are continuous sets of Cartesian tip positions that admit every tool direction. The proof uses closed stop limits and all legal elbow and wrist representations.

## Shared reduction

Let $a,b,c$ be ordered lengths, $r$ the tip radius, $s$ the wrist radius, $\gamma$ the arm-to-wrist offset and $\beta$ the forearm-to-wrist offset. The calibrated stop deficits are $\alpha=13^\circ$, $\eta=10^\circ$ and $\zeta=15^\circ$. The admitted common proof excludes a simultaneous wrist failure after the corrected radial and yaw requirements. It proves the positive sheet is its entire closed shell and yaw wedge. Its radial interval has strict positive width. The calibrated six-axis scope and arm 06 outward-wrist correction are bound to each independent F2 receipt.

At fixed $r,z$, put $h=\sqrt{r^2-z^2}$. The yaw condition in the chosen signed sheet is $h\sin(\alpha-|\phi|)\ge c$. The angles form a closed interval centered at $\phi=0$. Moving $\phi$ toward zero preserves the inequality and the two signs of X stay separated. This contraction is continuous because $h\ge c/\sin\alpha>0$, including at the yaw tangent. The remaining feasibility bounds depend on $r,z$. Their yaw envelope is $Y(r)=\sqrt{r^2-(c/\sin\alpha)^2}$.

## Mixed failures

A wrist miss has backward projection $-P$, signed normal $t$, and lateral component $\ell$, with $P^2+t^2+\ell^2=1$. Its interior satisfies $|t|<\sin\zeta$, $|\ell|<\sin\zeta\sqrt{1-t^2}$. This is one connected open patch of the backwards hemisphere. At each fixed $r$, its closed parameter patch uniquely determines $s$ from the original radius equation. The reader bounds the derivative in $s^2$ over the entire enclosing bracket and checks positive square roots.

For the opposite shoulder failure vary wrist elevation through $\theta\in(\gamma-\eta,\gamma+\eta)$. The meridional projection $X(\theta)$ is the derivative of the resulting tip height with respect to $\theta$. Both ends are positive. The interval is less than $180^\circ$, so positive harmonic interpolation gives a positive interior. The open height image of the connected failure domain is therefore a single open interval $(L(r),U(r))$, with endpoint values from the compact closed patch. Its reflection $(-U,-L)$ gives the other mixed failure. The unique radius root varies continuously, so the projected interval endpoints are continuous. Rotating the horizontal pair to the requested azimuth preserves the construction. The closed projected wrist disk lies inside the admitted yaw sector.

Inside the first interval use $t=\ell=0,P=1,\theta=\gamma$. The wrist is directed exactly opposite its forearm and the other shoulder is at $180^\circ$. For $K=a^2-b^2$ the graph has

$$
s_*^2=\frac{b(r^2-c^2)-cK}{b-c},\qquad
Z_*=\frac{(b s_*^2+cK)\sin\beta}{as_*}>0.
$$

These are strict failures. The graphs $\pm Z_*$ exist throughout the permitted radial interval. They remain separating barriers when a graph moves beyond the yaw envelope, since any connecting path would have to make the continuous function $z\mp Z_*(r)$ vanish where the path has admitted yaw. The same sign partition also separates connected subsets.

## Arm-specific checks

**02.** The independent cover proves the lower mixed height is positive and that its squared horizontal radius is strictly less than $(c/\sin\alpha)^2$ over the full closed wrist patch. Thus $L>Y$. Neither mixed interval meets either allowed height sheet. The shoulder failure intervals are disjoint, leaving one negative shell-and-wedge component.

**06.** The cover proves $U<Y$, $U>0.3$, $L>-0.3$, and strict increase of $L$ with $r$. It also establishes that the both-shoulder exclusion is strictly below height $0.3$. For $\gamma<\eta$, the interval of two-shoulder-failure heights has supremum $B$ from the original wrist-radius objective. At fixed $s$ it decreases with $r$ because the radial tool component exceeds $\sin\eta$. The wrist-radius domain shrinks and its supremum tends continuously to zero at the corrected shoulder equality. Thus $B$ is nonincreasing. The upper and lower polar bands survive throughout the radius interval and remain separated. The central condition on nonnegative height is $B\le |z|\le\min(L,Y)$. Since its floor decreases and its ceiling increases, the surviving radii form a terminal interval. The central halves meet at the verified negative-X equatorial tip where $B=0$.

**10.** The shoulders are separated. The verified lower mixed height stays positive, so the full equator is available. For a fixed physical wrist parameter pair the upper height is positive and the polar feasibility inequality is equivalent to $X_+^2+c^2\ell^2\ge(c/\sin\alpha)^2$. It is false below $s=13/20$ and the positive horizontal projection strictly increases above that cutoff. The unique wrist radius increases with $r$, so each condition leaves a terminal radial interval. Their intersection is terminal, including any closed endpoint. The independently verified upper and lower disk witnesses show this intersection is nonempty.

Each surviving closed height interval moves continuously over its radial interval. An in-band path first contracts azimuth to zero, then moves within the height interval and follows its midpoint function along the shared radial interval. A point fiber is handled by the same formula. The continuous barrier functions distinguish the bands. Adding the positive component gives the counts above.

## Independent evidence

The topology cover encloses the complete real (s,t,P) domain. It uses no workspace grid values. The second reader reconstructs every partition interval, bounds the triangle using the product of its two chord margins, and independently checks all derivative and separation bounds. The three cases used **522 / 512 / 1024** cover leaves and **540 / 512 / 1024** independent box evaluations. Ten generated witnesses were separately admitted by the simultaneous direction-disk reader. The four focused mutations and scope tests passed.

Use `scripts/uru_02f5f_topology.py verify --registry "$release/prepared/registry.json" --packet "$output/topology/topology_package.json"` to reopen the continuous count evidence.
