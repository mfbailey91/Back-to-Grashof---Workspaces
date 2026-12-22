# B3 · An obstruction for nominal five-stop full pointing

Use the Family A source convention Z–Y–Y–Z–Y and tool axis +X. Let the link lengths
(a,b,c) be positive. Measure yaw and the remaining angles in calibrated source
coordinates. This proof requires three angular hypotheses.

- The complete Q1 image modulo $2\pi$ fits inside a closed arc of width strictly
  less than $\pi$.
- Every admitted Q3 angle lies strictly between collinearities and the sign
  of $\sin Q3$ is constant across all lifts.
- Every admitted Q4 and every admitted Q5 angle excludes odd multiples of
  $\pi$.

Q2 can have arbitrary travel. The proof applies to every tip for a mechanism
satisfying these hypotheses. Position and any individually selected heading
have their own tests.

## Exact obstruction at any tip

Write $p=(x,y,z)$, $r=\|p\|$, and $\rho=\|p_{xy}\|$. A requested heading $d$
requires the wrist at $w=p-cd$. For any nonaxial wrist, source yaw can select
either orientation of its horizontal bearing, and the associated planar radial
coordinate carries the orientation sign.

When $\rho\le c$, the horizontal wrist disk has radius $c$. The line
bearings of legal yaw leave a nonempty open gap modulo $\pi$ because the
covering arc is strictly narrower than $\pi$. Choose a line in this gap. In the
interior case the line crosses the interior of the disk. At tangency
$\rho=c$, choose the line to avoid the single perpendicular line through
the disk's tangent point. The distance to the chosen line is then strictly
less than $c$, so a nonzero interior wrist projection exists. This projection
has neither allowed oriented bearing. The associated heading comes from the
horizontal displacement divided by $c$, with its vertical component chosen
to make unit norm. A nonzero wrist projection avoids the free-yaw center.

When $\rho>c$, the radial heading pair $\pm p/r$ places the wrist at radii
$r-c$ and $r+c$. Feasibility of both with a noncollinear elbow requires

$$
|a-b|<r-c,\qquad r+c<a+b.
$$

Equality in either relation forces a collinear elbow. Failure of either bound
therefore gives a missing radial heading across every allowed assembly.
The strict bounds imply $a+b-|a-b|>2c$, hence $\min(a,b)>c$.
With $B=b-c>0$ they also imply the strict reduced triangle
$|a-B|<r<a+B$.

At most one yaw orientation of $p_{xy}$ is admitted. If both are excluded,
either radial heading misses. Otherwise work in the signed yaw sheet of the
one possible bearing. Construct $p=a u+B v$ with unit planar vectors
$u,v$, taking the reduced elbow sign from the source domains. Let that sign
be $\sigma$, the yaw orientation sign be $s$, and set
$R=r^2, H=\rho^2, k=(R+B^2-a^2)/(2B)$. The requested reversal is

$$
d=-v=A+C\sqrt L,\qquad
A=-kp/R,\quad
C=-\sigma s(zx,zy,-H)/R,\quad
L=(R-k^2)/H.
$$

The term orthogonal to (p) is the signed planar quarter turn. Its square
before dividing by $R^2$ is $HR$. Thus $A\cdot C=0$ and
$\|A\|^2+L\|C\|^2=1$ by exact rational identities. The strict reduced
triangle gives $L>0$. The wrist $w=p+cv=au+bv$ keeps the chosen signed
bearing because $\rho>c$. Its law of cosines fixes the elbow magnitude,
and the allowed sign fixes the elbow and shoulder geometry modulo turns.
Additional calibrated stops can remove configurations from this unique
geometric branch. Local tool direction $-X$ then requires Q4 or Q5 at an
odd half-turn. Both are forbidden.

## Source lineage and verification

The earlier `FiveStopFullPointingExclusion` recognized identity-calibrated
physical source components that lift into Q1 ±60°, Q2 [−135°,120°],
Q3 [15°,145°], Q4 ±165°, and Q5 ±165°. It used binary64 radian conversion,
period shifts, trigonometry, square roots and normalized display vectors.
The new certificate records the exact source intervals after calibration,
period indices, one narrow yaw sector and the elbow sign. Named degree turns
are rational. Literal-radian comparisons use directed enclosures for
multiples of pi. A hypothesis requires a strict bound before approval.

The independent reader binds the physical request and verifies every yaw
lift, elbow interval and wrist gap from the submitted strip indices. It
checks the applicable disk, radial or reversal obstruction with exact
squared distances. Quadratic rays retain rational coefficients and an
exact unit-norm identity. A displayed approximation is labeled separately.

The released 09, 10 and W profiles satisfy the obstruction. Tightened
released controls reverify the inherited hypotheses. Shoulder growth beyond
120° and other widened but still nondegenerate sectors are verified
extensions. The profile audit separately lists queries outside the theorem.
Those include the W free-wrist controls and a reflected disconnected
regression. Equality, paired wrist reversal, both elbow signs, a closed
180° yaw sector, reflected calibration, shifted disjoint yaw components,
zero tool length and rescaling have separate tests. An explicit independent
FK construction recovers the nominal missing ray when either wrist is
allowed its odd half-turn, checking the role of that hypothesis directly.

Run `scripts/check_uru_02f3_nominal.py` with the published 02F.2 and 02F.2A review
directories and a fresh output file for the complete profile audit. The
reported mechanism scope follows the theorem for all tips. The sampled
representative tips aid inspection of its different obstruction types.
