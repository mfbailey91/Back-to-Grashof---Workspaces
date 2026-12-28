# Coupled shoulder and wrist topology on Arms 06 and 10

The independently reopened component counts are **four for
`G-06-170-165-150`** and **four for `G-10-170-150-165`**. The original
D07 reader returned PARTIAL at the first recorded cell for each. These
proofs cover the whole calibrated profile. They leave the exact mixed-band
height envelopes open and preserve the 94 previously accepted labels.

| Profile | Ordered lengths | Full-shoulder wrist prerequisite | Polar radial support |
| --- | --- | --- | --- |
| `G-06-170-165-150` | 19/10, 9/10, 1/5 | Outward wrist floor is sufficient | Entire closed radial interval |
| `G-10-170-150-165` | 31/20, 7/5, 1/20 | Uniform two-elbow wrist separation | Nonempty terminal closed interval |

## Surviving assemblies

Use the closed ±13° yaw, the two closed intervals
$120^\circ\le |q_3|\le175^\circ$, and legal coaxial zero roll. At each
fixed tip every heading must have at least one simultaneous legal
configuration. The signed yaw test is
$|x|\sin13^\circ-|y|\cos13^\circ\ge c$. It checks the entire projected
wrist disk. All headings of an admitted tip have a nonzero wrist
projection in the same closed yaw wedge. Write $h_0=c/\sin13^\circ$,
and write $m,M$ for the smallest and largest elbow wrist radii.

For the same wrist stops and the shoulder opened to ±180°, the sealed
[D07 wrist proof](../02g2/D07_TOPOLOGY.md) gives a bounded radial shell and
excludes any two-elbow wrist failure within it. On Arm 06 the convex
double-wrist test shows the second candidate radius is strictly below
the outward floor. On Arm 10 the extrema of the signed forearm
projection are both separated from the two-wrist failure threshold.
Tightening the shoulder preserves the necessary radial bounds and the
geometric wrist exclusion. Its possible extra failures must each use
at least one shoulder.

Over $s\in[r_{\min}-c,M]$, the reader independently verifies
$\cos\gamma<\cos\eta$, where $\gamma$ is the triangle's upper-arm
angle from the wrist radius and $\eta=180^\circ-S=10^\circ$. The two
shoulders cannot fail together. On the positive sheet both shoulders
are allowed because a rear-forbidden shoulder has horizontal placement
at most $b-a\cos\eta<0$ in the physical yaw frame. Thus the positive
sheet is precisely the whole closed radial shell clipped by yaw.

On the negative sheet the only possible total loss is a simultaneous
shoulder failure on one elbow and wrist failure on the other. A local
wrist miss uses backward component $P>0$, normal component $T$, and
lateral component $\ell$ with $P^2+T^2+\ell^2=1$. Both physical wrist
representatives fail exactly when
$|T|<\sin(180^\circ-V)$ and
$P>\cos(180^\circ-U)\sqrt{1-T^2}$. Poles and stop equalities retain
their legal alternatives. The strict parameter patch, expressed in
$(T,\ell)$, is connected. The reader covers its closure conservatively.

## Radius root and the separating heights

Use $w=s^2$, $H=a^2+b^2$, $K=a^2-b^2$ and
$D=\sqrt{4a^2b^2-(w-H)^2}$. The fixed-tip radius equation is

$$
r^2=w+c^2+\frac c b\left[(K-w)P+DT\right].
$$

Its derivative in $w$ is
$1+(c/b)(-P+T(H-w)/D)$ and has a strict interval lower bound.
At the smallest possible $s=\max(m,r_{\min}-c)$ the radius is at
most $r_{\min}$. At $M$ the radius is at least $M-c$. These are
triangle inequalities. They give a unique, continuous root for every
wrist-patch parameter and every admitted radius, including equality.

Set $t=(K-w)/(2bs)$ and $u=\sqrt{1-t^2}$. For the upper mixed failure
the shoulder gap has $\theta\in(\gamma-\eta,\gamma+\eta)$ and

$$
\begin{aligned}
A&=Pt+Tu,& B&=Pu-Tt,\\
X(\theta)&=(s+cA)\cos\theta-c B\sin\theta,&
z(\theta)&=(s+cA)\sin\theta+c B\cos\theta.
\end{aligned}
$$

The increasing derivative $z'(\theta)=X(\theta)>0$ follows from
$s\cos(\gamma+\eta)-c>0$. The reader checks the unsquared positive
factor and a strict increasing convex residual in $w$. The projected
failure height is a single open interval $(L(r),U(r))$. It is the
continuous image of the connected wrist patch crossed with the open
shoulder-arc interval and it is open since height is strictly
increasing along the arc. The two endpoint functions are continuous
extrema over the compact parameter closure. Height reflection produces
$(-U(r),-L(r))$. Rotating the constructed configuration to the
requested tip bearing is legal because the recovered wrist lies in
the tip's verified yaw disk.

The partition checks prove $L(r)>0$. The continuous interior graph
$Z_*(r)$ from $P=1,T=\ell=0,\theta=\gamma$ lies in the open upper
failure band for every radius. The lower graph is its reflection.
These graphs separate the negative central region and its upper and
lower siblings, even when a graph lies outside the accessible yaw
envelope. The independent witness reader places each polar witness
above or below the corresponding graph and checks its direction disk.

## Polar support and the component count

The maximum admissible absolute height at radius $r$ is
$Y(r)=\sqrt{r^2-h_0^2}$. The upper polar region survives exactly when
$U(r)\le Y(r)$. For every wrist-patch parameter this cap condition is
equivalent to $X_+^2+c^2\ell^2\ge h_0^2$, with
$X_+=X(\gamma+\eta)>0$.

- **Arm 06.** The full-domain partition proves $X_+>h_0$ on the
  complete physical wrist rectangle after rejecting boxes whose
  entire radius image is outside the necessary shell. The polar
  support is the whole admissible radial interval.
- **Arm 10.** For $s\le13/20$ each covered cap inequality is strictly
  false. For $s\ge13/20$ the derivative $dX_+/ds$ is positive wherever
  the mapped radius is admissible. For each fixed wrist parameter $s$
  increases with $r$. Hence each cap inequality leaves a closed
  terminal radial interval or an empty set. Their intersection is
  terminal and closed. Independently checked polar disks prove it
  is nonempty.

At fixed radius and height, contracting the tip bearing toward its
signed meridian preserves the entire yaw condition. The surviving
central interval contains the equator for every radius and therefore
forms one connected component. Each polar height interval is closed
and varies continuously on its connected radial support. Its midpoint
gives a path across that support, including a possible endpoint
singleton. The two strict failure graphs keep the three negative
components separate. The positive yaw wedge contributes the fourth.

## Evidence

The producer subdivides continuous wrist-radius, normal and backward
component boxes. The independent reader reconstructs the complete
partition, recomputes the triangle from its chord factors and
computes horizontal and vertical projections through a different
composition of angles. It subdivides a wide leaf when needed. All
accepted leaves have strict interval bounds.

Each profile has four independently verified full-direction disks.
Two reflected strict exclusions at interior mixed-band tips exercise
all elbow and wrist branches. A separate heading proves positional
reach at each of those same tips. The previously blocked heading
becomes legal when the swivel is opened to a full turn with all other
physical inputs held fixed. These directed tests support the branch
interpretation. The component claims use the interval proof.

The output `topology.csv` changes only the two checked physical IDs.
It retains **96 ACCEPT and 12 PARTIAL** decisions, with **65 two-component
and 31 four-component** profiles. The exact height of either mixed
envelope at a general radius remains OPEN.
