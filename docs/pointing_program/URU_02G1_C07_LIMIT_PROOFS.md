# C07 continuous topology beyond joint-set nesting

The completed proofs concern the calibrated Family A URU mechanisms 02, 06 and 10. J1 is ±13°, J3 consists of the two closed bands −175° to −120° and 120° to 175°, and the coaxial J6 has ±360° with legal zero roll. Ordered lengths, closed stops, task, signed sector and each component witness are bound to the physical ID. The existing proofs in `URU_02F5G_LIMIT_TRANSITIONS.md` are reread before a new result can be added. The 18 scalar event rows remain separate from the 108 topology rows.

## Full-turn wrist

The wrist direction in local forearm coordinates is
`(cos q4 cos q5, sin q4 cos q5, −sin q5)`.
For a nonpolar direction, one inverse uses a principal q5 in [−90°,90°] and the other has the opposite swivel and complementary bend (modulo a whole turn). At U=180° we can use the principal bend with any swivel. At V=180° we can use either bend, and at least one of the two opposite swivels lies within [−U,U] when U≥150°. At a pole, q4 is arbitrary and the principal q5 is ±90°. These arguments apply separately on each elbow assembly. Thus the wrist imposes no heading restriction on any surviving proximal assembly.

The backwards local direction (−1,0,0) has the exact principal and alternate representatives (180°,0°) and (0°,180°). At 179°, 179.9° and 179.99° on either studied axis with the other at 150°, both representatives fail on that wrist assembly. A full turn covers the corresponding closed endpoint. This control is a local wrist statement. The companion disk tests cover the actual physical task at each retained tip.

## Common signed domain and arm 02/10 separation

Write \(r=\|p\|\), \(w=p-cd\), \(s=\|w\|\), \(K=a^2-b^2\), \(m=D(175^\circ)\) and \(M=D(120^\circ)\). As d runs over the sphere, the horizontal projection of w fills the disk centered at p with radius c. The two allowed closed yaw wedges meet only at the origin. The disk with at most that point removed is connected, so the entire disk must be in one wedge. Its center obeys \(|x|\sin13^\circ-|y|\cos13^\circ\ge c\). The horizontal wrist radius is strictly positive because the center has horizontal radius at least \(h_0=c/\sin13^\circ>c\). At a tangent the wrist yaw meets a closed stop.

The wrist norm ranges over the full closed interval \([r-c,r+c]\). The elbow bands give \([m,M]\). Together the radial domain is \(\max(m+c,h_0)\le r\le M-c\). On any signed sheet the allowed yaw fibers contract continuously to the shoulder plane at fixed \(r,z\). The allowed meridional height is \(|z|\le Y(r)=\sqrt{r^2-h_0^2}\), including the singleton at a collapsed yaw apex.

Let \(\gamma(s)\) denote the upper-arm angle from the wrist ray. On positive X both shoulders stay within \(90^\circ+\arcsin(b/a)<S\) for the admitted profiles. On negative X, the two shoulder failures cannot overlap when \(\gamma(s)\ge\eta=180^\circ-S\). For 02 and 10 the producer bounds \((s+K/s)/(2a)\) over \([\max(m,h_0-c),M]\) by its convex endpoint maximum. The checker uses the equivalent convex quadratic \(s^2-2as\cos\eta+K\) and reconstructs \(m\) using the elbow half-chord. The whole signed meridian is legal on each of these arms. S=180° supplies both shoulder representatives on arm 06 as well. Continuous radial and vertical paths connect each signed sheet. The yaw equality still keeps opposite X sheets separated.

## Arm 06 shoulder-only corridors

On the negative sheet suppose the wrist elevation is \(\theta\). Directly lifting the two reversed-yaw shoulder representatives through the closed S limit shows both fail exactly when \(\gamma(s)<\eta\) and \(|\theta|<\delta=\eta-\gamma(s)\). Equality meets an available stop. With fixed \(r,s\) and tip latitude \(\beta\), the wrist direction is on the circular cone around the tip ray with angle \(\lambda\) satisfying \(\cos\lambda=(r^2+s^2-c^2)/(2rs)\). Varying its azimuth continuously gives every height in \(s[\sin(\beta-\lambda),\sin(\beta+\lambda)]\).

For \(\beta\ge0\) the upper endpoint is nonnegative. The lower endpoint lies below the upper boundary of the open failure strip precisely when \(\beta-\lambda<\delta\). Reflecting the elevations handles \(\beta<0\). This gives \(|\beta|<\delta+\lambda\) for each admissible s with \(\delta>0\), including \(\lambda=0\). At \(\delta=0\) the strict shoulder-failure strip is empty. The union over s consists of centered open intervals, so it is one centered open interval or the empty set. This construction is legal in azimuth when the common yaw wedge holds because every projected point of the cone is a wrist center within the covered disk.

The strict failure height obeys \(|p_z|\le|w_z|+c<M\sin\eta+c\). For arm 06 at \(\eta=20^\circ\) this upper bound is below 0.79 and \(Y(m+c)\) is above 0.79. Both signs of height 0.79 therefore provide radial corridors across the entire closed domain. For each r a surviving height can connect vertically to the corresponding constant-height corridor. The comparison \(M^2<K\) makes \(\gamma(s)\) strictly increasing. At
\(s_\eta=K/(a\cos\eta+\sqrt{b^2-a^2\sin^2\eta})\)
the shoulder gap closes. The producer obtains the same root by subtraction. Every wrist radius satisfies \(s\ge s_\eta\) when \(r\ge s_\eta+c\). The independent reader checks \(s_\eta+c<7/5<M-c\), so the entire vertical fiber at 7/5 joins the two corridors. The negative equatorial witness there is independently checked by a full direction disk. The negative sheet is connected and the positive sheet gives a second component.

The two 170°/narrower-remaining-wrist cases are also compared at the same shoulder setting with earlier admitted full-turn controls. Their proof of wrist task-set equality depends on the two inverse representations with the actual stops. It uses no inclusion of the old joint box in the tightened joint box.

## Thirty retained holds

For D, the old near-fold derivative estimate fails if it uses all s down to the elbow fold. The new bound clips the wrist interval using the signed yaw lower radius and the exact outward-wrist necessary radius. For the latter, the outward direction has zero wrist lateral component and the backwards figure on both elbows requires the complementary bend threshold for a short swivel stop. This gives the extra radius lower bound \(s_0\) from the older quadratic. Use \(s\ge\max(m,h_0-c,s_0)\) before bounding the ratio \((a^2+b^2-s^2)/\sqrt{4a^2b^2-(s^2-a^2-b^2)^2}\). It decreases on the relevant elbow domain. The independent reader uses two positive chord factors. The derivative and physical positive radical branch remain strictly positive across the complete attainable interval in all twelve D rows. This separates a failed sufficient estimate from an actual second root.

For E, the real rotation from wrist ray to tip ray never exceeds \(\arcsin(c/s)\). The checked inequality \(\cos(\gamma(s)+\eta)>c/s\) proves forward projection across the same exact interval, using interval subdivision instead of combining unattained angle maxima. The independent reader reconstructs the normalized elbow triangle and the complementary trigonometric factors. In particular, `G-10-160-165-165` passes with a lower enclosure above 0.0012619. The matched D, E and F stop controls supply two literal physical profiles and the same exact tip per group. All six disks independently reopen.

The first remaining obligation on the thirty tightened profiles is the coupled failure-band connectivity argument over the complete radius interval. The new local inequalities do not assign a count. Resume with a checked global opposing-wrist exclusion or explicit simultaneous-wrist patch, complete signed intervals, opening or joining paths and independent component witnesses. No component count was inferred from the sampled control points.
