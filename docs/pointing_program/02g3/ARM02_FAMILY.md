# Arm 02 · How the bend stop changes the full-pointing boundary

## Result

All seven Arm 02 profiles held in D07 have exactly two path components, one on each signed yaw sheet. This count includes the case 160/150/150 already solved in the first 02G.3 checkpoint. The ledger therefore goes from 87 to 94 accepted profiles relative to D07, or from 88 to 94 relative to that checkpoint. Fourteen profiles remain held.

In the profile `G-02-170-150-165` the exact joint-limited full-pointing workspace reduces to

\[
\boxed{\quad |x|\sin 13^\circ-|y|\cos 13^\circ\ge c,\qquad
\sqrt{x^2+y^2+z^2}+c\le \sqrt{a^2+b^2-ab}.\quad}
\]

The two inequalities are necessary and sufficient **for this physical ID**. Both include equality. The other six profiles lose real material on the negative sheet. They still have two components. We have resolved their connectivity and confirmed strict obstructions at selected tips. Their exact negative-sheet boundary height functions remain open.

| Shoulder | Swivel | Bend | Components | Rear tip challenge | Negative sheet |
|---:|---:|---:|---:|---|---|
| 160° | 150° | 150° | 2 | A fails | Clipped |
| 160° | 150° | 165° | 2 | A fails | Clipped |
| 160° | 165° | 150° | 2 | A fails | Clipped |
| 160° | 165° | 165° | 2 | A fails | Clipped |
| 170° | 150° | 150° | 2 | B fails | Clipped |
| 170° | 150° | 165° | 2 | B succeeds | Entire yaw-clipped shell |
| 170° | 165° | 150° | 2 | B fails | Clipped |

A is $(-0.98,0,\pm0.76)$ and B is $(-0.894,0,\pm0.86)$. All four positions lie strictly inside the inherited radial challenge interval $[1.240,1.241]$ and pass the yaw clearance. Keep the shoulder at 170° and swivel at 150°. Widening the bend from 150° to 165° restores full pointing at B. Widening swivel instead leaves a missing direction. This controlled comparison isolates a physical effect of the bend stop.

## Domain and continuous argument

Use the ordered lengths $a=8/5,b=6/5,c=1/5$, closed base ±13°, two closed elbow intervals with $120^\circ\le|J_3|\le175^\circ$, and free coaxial tool roll within ±360°. The shoulder, swivel and bend limits above are symmetric half ranges $S,U,V$. The classifier checks the entire physical model, including ordered geometry, calibration and stops. We ask for a legal configuration for **every** tool direction. The configurations may differ with direction.

The [first Arm 02 derivation](ARM02_MIXED_TOPOLOGY.md) gives the branch equations. Apply its inequalities again for each physical model, using $\eta=180^\circ-S$ and the model's actual wrist gaps. Put $r=\|p\|$, $h=c/\sin13^\circ$, $M=\sqrt{a^2+b^2-ab}$, $R=M-c$. The yaw disk and elbow impose the two displayed bounds. The yaw floor already clears the folded elbow and outward wrist floors. For every direction the wrist radius $s$ lies in $[h-c,M]$ and both elbow assemblies exist.

On this interval let $K=a^2-b^2$, $t=(K/s-s)/(2b)$, $u=\sqrt{1-t^2}$ and $\cos\gamma=(s+K/s)/(2a)$. Strict interval guards verify the following statements independently for each profile.

- The upper arm separates from the wrist by $43^\circ<\gamma<49^\circ$. Both shoulders cannot fail together, and both are legal on the positive sheet.
- No direction can defeat both wrist pairs. Such a loss requires $|t|>\cos(180^\circ-U)\cos(180^\circ-V)$.
- The only remaining failures are a shoulder and the opposite wrist on the same heading. Choose the upper such pairing. Its shoulder offset $\delta$ obeys $|\delta|<\eta$. The opposite wrist fails when $|T|<\sin(180^\circ-V)$ and $P>\cos(180^\circ-U)\sqrt{1-T^2}$, using the backward forearm and meridional normal coordinates $(P,T)$. The lateral component has either sign.
- Put $A=tP+uT$ and $B=uP-tT$. The tip height is
  \[
  z(\delta)=(s+cA)\sin(\gamma+\delta)+cB\cos(\gamma+\delta).
  \]
  At fixed $s,P,T$ and lateral sign the tip radius remains fixed. The reader proves $B>0$ and $z'(\delta)\ge s\cos(\gamma+\eta)-c>0$ for the whole closed arc when differentiating in radians. The derivative bound follows by squaring a positive linear factor and checking an increasing quadratic on the full wrist interval.
- The lower arc endpoint has positive height. The upper one satisfies $z(\eta)/r>\cos13^\circ\sin(43^\circ+\eta)>\sin45^\circ$. This inequality still holds for $\eta=10^\circ$. The global allowed height fraction is strictly below $\sin45^\circ$.

Consequently any physical failure continues toward the upper yaw cap. For every intermediate allowed target the meridional construction rotates to the target bearing about world up. Its recovered wrist remains in the yaw disk of that tip, hence has a legal signed yaw branch. The shoulder and opposing wrist still fail strictly. Reflection in height gives the lower pairing. Thus every full-pointing tip can decrease its absolute height at fixed radius and bearing. At zero height it can rotate to its signed meridian and move along the whole permitted radial interval. The yaw gap separates the two contractions. A strip need never enter the yaw cap for this argument to hold.

## Stronger clearance proof for 170/150/165

The shoulder derivative places the lowest possible upper obstruction at $\beta=\gamma-10^\circ$. We conservatively include the closed shoulder and wrist gap endpoints. Write $p_*=\cos30^\circ\cos15^\circ$, $T_*=\sin15^\circ$, and $Z=\sqrt{R^2-h^2}$. Every obstruction must satisfy $P\ge p_*$ and $-T_*\le T\le T_*$. A physically allowed tip must have $z\le\sqrt{r^2-h^2}\le Z$ in the upper pairing. Define

\[
C_P=t\sin\beta+u\cos\beta,\qquad C_T=u\sin\beta-t\cos\beta.
\]

Both coefficients are strictly positive on every certified interval. Two complementary bounds dispose of the whole wrist domain.

**Direct lower bound.** The lowest possible height and an upper bound on radius satisfy

\[
z\ge s\sin\beta+c(p_*C_P-T_*C_T),\qquad
r^2\le \min\{R^2,\ s^2+c^2+2cs[\max(t,0)+T_*]\}.
\]

If the lower height exceeds the cap computed from that radius bound, no upper obstruction is physical.

**Coupled radius bound.** The first test can be loose because the lowest height may require a smaller radius. Eliminate $T$ using $A=tP+uT=(r^2-s^2-c^2)/(2cs)$. The lower height becomes the affine function

\[
L(A)=s\sin\beta+\frac{c}{u}(p_*\cos\beta+C_T A).
\]

The allowed height cap as a function of $A$ is $Y(A)=\sqrt{s^2+c^2+2csA-h^2}$. Its derivative is $cs/Y(A)$ away from zero. If $C_T Z/u<s$, then $L-Y$ decreases up to $A_R=(R^2-s^2-c^2)/(2cs)$. Continuity covers the zero-height endpoint. A strict $L(A_R)>Z$ therefore rules out a failure throughout the interval. This remains sufficient when $A_R$ lies beyond physically attainable headings because the two scalar functions extend to that endpoint.

The first certificate partitions $[0.68,1.45]$, a strict superset of the wrist range, into 28 contiguous rational intervals. Twelve use the direct test and sixteen use the coupled test. The minimum certified positive height differences exceed $6.8\times10^{-6}$ and $2.53\times10^{-4}$ model units respectively. These are lower bounds on the verified cells. They do not estimate the actual minimum.

**Second evaluation.** Recompute from the triangle determinant on 37 independently selected cells in $w=s^2$. Let $H=a^2+b^2$, $D=\sqrt{4a^2b^2-(w-H)^2}$, $E=2as\sin\beta=D\cos10^\circ-(w+K)\sin10^\circ$ and $J=2as\cos\beta=(w+K)\cos10^\circ+D\sin10^\circ$. The independent formulas are

\[
C_P=\frac{(K-w)E+DJ}{4abw},\quad C_T=\frac{DE-(K-w)J}{4abw},\qquad
L_R=\frac{E}{2a}+\frac{cb p_*J}{aD}+\frac{b C_T}{D}(R^2-w-c^2).
\]

The outer-radius test checks $2 Z b C_T<D$ and $L_R>Z$. The direct test uses the independent radius bound $w+c^2+(c/b)[\max(0,K-w)+D T_*]$. Both evaluations use rational interval arithmetic and the project's directed square root and trigonometric primitives. Neither uses triangle meshes. The second evaluation checks the same geometric lemma with different algebra, parameter and subdivision.

Both mixed bands therefore miss the entire allowed cap. No obstruction remains within the two necessary inequalities, proving sufficiency there. Reflection covers both signs of height. The other six cases have 12 independently verified strict missing rays in total. The family records 23 affirmative direction disks, including both signed equatorial witnesses under every stop triple.

## Reproduction

In the project Python environment, set `PREVIOUS` to the preserved 02G.2 handoff directory and `OUT` to a new destination. Skip the first command that writes evidence when reopening a completed run.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1
python3 scripts/uru_02g3_arm02_family.py --previous "$PREVIOUS" --output "$OUT"
python3 scripts/uru_02g3_arm02_family.py --previous "$PREVIOUS" --output "$OUT" --verify
URU02G2_TEST_RUN="$PREVIOUS" python3 -m pytest -p no:cacheprovider -o addopts= -q tests/test_uru_02g3_arm02_family.py
```

The stage pins the prior D07 manifest, rechecks its held profile evidence and writes seven sealed certificates, `summary.json` and a 108-row `topology.csv`. The original decision ledger remains unchanged. The `classify_clear` function caches the whole-profile bound checks for this exact stop model. An uncertain yaw sign remains OPEN. These results do not certify a mesh, volume, continuous inverse-kinematic selection, collision freedom or transfer to any other geometry.
