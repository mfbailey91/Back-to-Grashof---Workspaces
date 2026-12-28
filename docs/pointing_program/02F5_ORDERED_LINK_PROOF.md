# Ordered URU links and five calibrated stops

The claim concerns all tool directions at one fixed tip. Each direction can use a different simultaneous configuration. The arm lengths $a,b$ are ordered and the finger length $c$ is positive. All angular intervals in the theorem are closed.

| Domain | Certified decision |
|---|---|
| Centered yaw $0<\alpha<90^\circ$, a signed elbow magnitude band $0<l<h<180^\circ$, free shoulder and wrists | The geometric test is necessary and sufficient. Either single signed band suffices, as does the paired mirror band. |
| Same yaw, both mirror elbow bands, centered shoulder and centered wrists with wrist radii $U,V\in[90^\circ,180^\circ]$ | Geometry is necessary. The two-elbow guard below is sufficient. |
| Asymmetry, folds, extra disconnected elbow or yaw arcs, literal ranges wider than one turn, finite one-sided elbows, collapsed links or wrists | The new analytical rule abstains. |
| Entire finite-stop profile | A global radial or yaw impossibility proves EMPTY. The both-sheet guard proves equivalence when it succeeds. A verified axial configuration family proves NONEMPTY even when the uniform guard fails. Residual cases are OPEN. |

## Free shoulder and wrists

At tip $p=(x,y,z)$ and unit direction $d$ the wrist center is $w=p-cd$. Its XY projection ranges over the entire closed disk of radius $c$, because any vector in a unit XY disk extends to a unit 3D vector. The two signed yaw wedges have disjoint interiors and meet only at the origin. A positive-radius disk with at most its origin removed is path connected. Any segment that meets the origin can be replaced by a two-segment path through an interior disk point outside its line. A disk contained in the union must therefore lie wholly within one closed wedge. Its distances to both supporting lines of the chosen wedge are at least $c$ exactly when

$$
|x|\sin\alpha-|y|\cos\alpha\ge c.
$$

This gives $r=\Vert p\Vert\ge|x|\ge c/\sin\alpha>c$. Thus the wrist surface has attainable radii exactly $[r-c,r+c]$, with extremes on the rays $p/r$ and $-p/r$. With $D(e)^2=a^2+b^2+2ab\cos e$, $D$ is strictly decreasing in elbow magnitude on $(0,\pi)$, and each signed band realizes $[m,M]=[D(h),D(l)]$.

$$
m+c\le r\le M-c,\qquad |x|\sin\alpha-|y|\cos\alpha\ge c.
$$

For sufficiency take any $d$, form $w$, and choose the signed yaw sheet with horizontal radius $\rho=\pm\Vert w_{xy}\Vert$. Use $q_1=\arg(\pm w_{xy})$ in its calibrated lift and a legal elbow $e=\pm\arccos((\Vert w\Vert^2-a^2-b^2)/(2ab))$. With the physical ZYY plane convention, set $q_2=\arg(\rho-iw_z)-\arg(a+b e^{ie})$, taking an allowed circular representative. Rotate $d$ into forearm coordinates $(u,v,k)$. For $u^2+v^2>0$, the wrist solution is $(\operatorname{atan2}(v,u),\operatorname{atan2}(-k,\sqrt{u^2+v^2}))$. Its complementary solution adds $\pi$ to $q_4$ and uses $-\sqrt{u^2+v^2}$ as the second argument of $q_5$. At a wrist pole $u=v=0$, use any legal $q_4$ and the signed $q_5=\pm90^\circ$. Neither a yaw apex nor an elbow fold can occur in the stated domain.

The two signed wedge inequalities give a separation proof for any yaw failure. An exact ray can often be constructed by moving the projected center along the worst supporting normal. The implementation uses a signed rational squared ray and checks it strictly outside both wedges. A strict inner or outer radial failure uses the corresponding axial extreme whenever the radial argument applies.

### Profile extent and exact contact

Put $L=m+c$ and $H=M-c$. The largest possible wedge margin over $r\le H$ is $H\sin\alpha$, reached by the axial tips $(\pm H,0,0)$. Hence

$$
c_* = \min\left((M-m)/2,\ M\sin\alpha/(1+\sin\alpha)\right).
$$

At equality both inequalities are closed. A radial-only profile contact $L=H$, $H\sin\alpha>c$ gives a positive-area part of the sphere $r=H$ and has zero three-dimensional volume. A yaw-only contact $L<H$, $H\sin\alpha=c$ gives exactly the two axial tips, because $|x|\le r\le H$ and the $y$ term can only reduce the margin. A double contact gives the same two tips.

For symbolic radial-only and double examples choose $a=b=1$, $l=120^\circ$ and $h=2\arccos(1/6)$ expressed as an exact angle. Then $M=1,m=1/3,c=1/3,L=H=2/3$. Yaw $45^\circ$ supplies strictly positive yaw slack, while yaw $30^\circ$ gives zero yaw slack exactly. The physical degree transport accepts rational literals. A decimal approximation to the symbolic $h$ is handled by directed bounds and carries no equality claim. For an exact rational-degree yaw-only profile example use $a=3/5,b=4/5,l=90^\circ,h=170^\circ,c=1/3,\alpha=30^\circ$. The axial tip has an exact yaw and outer-radial contact while the profile radial gap is positive. The source controls also cross the near shell, far shell and yaw boundaries individually using exact rational tips.

At $a=b=1$, $[l,h]=[100^\circ,140^\circ]$, the radial term is $\cos50^\circ-\cos70^\circ$. The 14° yaw term limits the threshold to approximately 0.250425405 model lengths. The authored finger lengths 0.2504 and 0.2505 reopen as NONEMPTY and EMPTY respectively.

## Finite shoulders and wrists

Let $s=\Vert w\Vert\$. The triangle gives

$$
\cos\gamma=(s^2+a^2-b^2)/(2as),\qquad
\cos\beta=(s^2+b^2-a^2)/(2bs).
$$

The derivative of either expression with respect to $s$ is proportional to $1-(j^2-k^2)/s^2$, where $j$ is the link adjacent to the relevant offset. Evaluate both endpoints and $\sqrt{j^2-k^2}$ if positive and in the radial interval. Both offsets are angles in $[0,\pi]$, and the cosine may be negative. This is important under link-order reversal.

The tangent cone from the origin to the wrist sphere gives the orientation bound $E=|\operatorname{elev}(p)|+\arcsin(c/r)$. In the certified wedge $\Vert p_{xy}\Vert>c$, so $E<90^\circ$. On the positive signed sheet the shoulders differ from a source angle within $E$ of zero by $\pm\gamma$. Their circular distance from zero is bounded by $E+\gamma_{\max}$. On the negative sheet the signed planar bearing is within $E$ of $\pi$, so the two shoulder distances from zero are at most $E+\pi-\gamma_{\min}$. This uses circular triangle inequality, so a branch that crosses the seam is treated according to its calibrated lift. A comparison in cosine space also proves the sine of the summed angle nonnegative before relying on cosine monotonicity, since $E+\gamma_{\max}$ and $E+\pi-\gamma_{\min}$ are below $3\pi/2$.

For a forearm $f$, the principal wrist pitch has absolute value at most $90^\circ$. If its yaw is outside the centered stop $U\ge90^\circ$, the opposite yaw is inside. Missing that complementary wrist requires principal pitch magnitude strictly below $\pi-V$. If both alternatives miss, then

$$
-f\mathbin{\cdot}d=\cos(\pi-|q_4|)\cos|q_5|>
\cos(\pi-U)\cos(\pi-V).
$$

The inequalities are strict because contacts are legal. At a wrist pole $q_4$ is free and the allowed pitch includes the pole, so the failed case is regular. The two forearms obey $f_++f_-=2\cos\beta\widehat w$, which has norm $2|\cos\beta|$. Simultaneous misses are impossible when the maximum of $|\cos\beta|$ over the wrist radius interval is at most the cap product. This is a sufficient implication. It relies on both shoulders being legal and preserves equality. D04 has an entirely negative forearm cosine enclosure, approximately $[-0.980149,-0.831146]$, and fails the magnitude test. Using the signed cosine instead would incorrectly pass its cap check.

For a whole-profile bound the wedge implies $\Vert p_{xy}\Vert\ge c/\sin\alpha$ and $r\le H$. Thus $E\le\arccos(c/(H\sin\alpha))+\alpha$. If directed evaluation verifies this bound is below $90^\circ$, the same shoulder and wrist arguments apply with $[m,M]$ on each sheet. Failure of that uniform guard leaves two distinct sets, the geometric necessary domain and the finite sufficient interior. Verified axial or off-axis tips can prove nonemptiness without upgrading gaps in between.

## Cross-checks and remaining scope

The checker independently reconstructs the packet fields and asserts the method-specific conditions. Positive and negative off-axis proofs use $a=2/3,b=4/3,c=1/25$, paired $120^\circ$–$175^\circ$ elbows, centered $13^\circ$ yaw, $170^\circ$ shoulder and $165^\circ$ wrist stops. Their tips are $p=(\pm934214853/1025000000,913211/16015625,0)$. The previous analytical routes remain OPEN on both. Each tip also has measured physical FK witnesses for six axes and a separate oblique direction. These measured rays check implementation behavior. The directed two-elbow proof supplies the continuous coverage claim.

B01 is the independent counterexample to a six-axis test. All six named axes admit simultaneous configurations. An oblique tool direction fails both signed yaw wedges. A separate oblique failure generated by the wrist disk separator verifies without reading the authored oblique ray.

The finite tests do not characterize the boundary when complementary wrist or shoulder guards fail. Those tips remain OPEN in the new rule and require a verified all-branch ray exclusion or a sphere proof from the fallback. A tip-specific certificate employs the full ordered physical ID. The trace uses the exact length scale $a+b$, and the profile cache uses calibrated ordered geometry and degree components at the fixed directed arithmetic precision of the versioned module.
