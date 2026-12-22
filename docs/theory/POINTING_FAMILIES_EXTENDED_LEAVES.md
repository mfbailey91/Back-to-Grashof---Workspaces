# Ordered URSR and URRS source leaves

The existing [B–D source-leaf construction](POINTING_FAMILIES_LEAVES.md) supplies
the shared body-local loop assembly. The F/G extension uses the same ordered
directions and keeps the original B/C/D geometry identities and evidence.
The spherical-joint chart is placed at the downstream seed orientation for
the new leaves. Physical wrist and shoulder angles are retained separately
from the SF4 coordinates.

## Parent and child transformation

With the source tool orientation $R$ and its observed $+x$ direction,
set $V=RC$, where $C=R_y(\pi/2)$ maps the virtual $+z$ to source $+x$.
The position closure attaches the spherical joint to the fixed target $p$.
In the world chart $V=R_z(\lambda)R_y(\beta)R_z(\alpha)$, freeze
$\lambda$. A child satisfies the same position closure with its orientation
on this meridian. The orientation is reconstructed by extracting signed
$\beta$ in the fixed meridional frame and the remaining $z$-rotation
$\alpha$. At a pointing pole, each $\lambda$ has a compatible
$\alpha$. The union over $\lambda$ thus recovers the projected source set,
including these multiple lifts.

The loop traverses the reversed virtual universal joint first, then the
three physical groups from proximal to distal. The incremental U coordinates
are $\alpha_0-\alpha,\,\beta_0-\beta$. Its seed axes are the observed
direction and $R_z(\lambda)e_y$. The $\beta$ coordinate designates
pointing. Movement of $\alpha$ alone changes the virtual tool orientation
about that pointing axis.

For the physical S joint, write $P$ for the rotation up to the joint and
$Q$ for its native spherical rotation. At the seed the two physical
rotations are $P_0,Q_0$. The two adjoining body deltas have respective
rotations $PP_0^T$ and $PQ(P_0Q_0)^T$. Conjugating their relative
rotation, $P_0QQ_0^TP_0^T$, by the seed attachment frame
$P_0Q_0$ gives the solver rotation $Q_0^T Q$. The inverse is therefore
$Q=Q_0 R_x(x)R_y(y)R_z(z)$. All attachments remain at the same
physical centers. F's native ZYX rotation is at the offset intermediate
joint and G's native ZYZ rotation is in the terminal wrist. Native Euler
sheets are rewrapped using the previous physical angles. A native Euler
pole retains equivalent orientation representatives and leaves the physical
rank flag intact.

The regular seed gate evaluates position rank three, fixed-section rank
four, and physical S angular rank three at the actual source. The kernel
independently checks fast closure rank six and body-local closure. An
exceptional position in G can have a valid source parent with position
rank at most two, so it is excluded from regular child admission.

## Three measured controls

| Case | Source position / task / section ranks | Measured ray returns | Observed designation |
| --- | --- | --- | --- |
| F full at $p=(.8,0,0)$ | 3 / 5 / 4 | Both, at most $3.58\times10^{-16}$ relative return residual | $\beta$ winding magnitude one |
| F partial at $p=(1.4,0,0)$ | 3 / 5 / 4 | Both, at most $1.58\times10^{-12}$ relative return residual | Zero winding, roughly 4.094 rad span |
| G regular at $p=(1.7,.2,.2)$ | 3 / 4 / 4 | Both, at most $2.23\times10^{-15}$ relative return residual | Zero $\beta$ winding, $\alpha$ winding magnitude one |

F uses $(a,b,c)=(.5,1,.2)$ at both targets. Its nominated seed headings
are $(.2,.3,\sqrt{.87})$ and $(.8,.36,.48)$, respectively. The exporter
constructs the seeds directly using an offset-base circle root and an
independent plane-normal orientation. G uses $(a,b,c)=(1,.6,.3)$ and
$d=(1,2,2)/3$.

The measured scope is `LOCAL_ONLY` for each child. The published
[section comparison](../../results/pointing_families_six/leaves/section_comparisons.json)
checks 772 numerical samples and 129 analytic samples. The sampled circular
Hausdorff distances for F are 0.02453 rad and 0.01933 rad for full and partial.
G's regular direct section consists of two isolated angles,
approximately 0.84106867057 and 1.55497292056 rad. The measured roll is
within $8.99\times10^{-10}$ rad of the first root and misses the second,
which is 0.71390425 rad from its sampled image. The strict point query
excludes 30 out of 192 rounded measured G directions. The numerical trace
has position residual at most $1.43\times10^{-10}$ and direction
residual at most $8.08\times10^{-11}$ when replayed through source FK.
Both error reports and the independent $2\times10^{-9}$ rad root
comparison appear in the artifact. The equality predicate remains unchanged.
The largest numerical $\beta$ span on either G ray is
$1.633\times10^{-9}$ rad. No solid-angle or entire-section coverage
follows from this return.

The [job ledger](../../results/pointing_families_six/leaves/ledger.json)
carries two earlier attempts each for B/C/D. Three new attempts completed
with no repeats. Each allotted 192 steps per ray, 90 seconds and 512 MiB
RSS. The three workers consumed 4.237 seconds of CPU time and at most
106640 KiB RSS.

## Separate analytic G roll

At the nominated G target, keep the first two physical angles fixed and use
$Q(s)=Q_0R_x(s)$, $0\leq s\leq2\pi$. With the seed frame described
above the spherical chart is exactly $(s,0,0)$, away from its local
Y-chart seam. The virtual increments are $(-s,0)$, so the current
$\alpha=\alpha_0+s$ and $\beta=\beta_0$.
The physical orientation's third column is perpendicular to $d$,
whose world $z$ component is $2/3$. Hence the native wrist middle
angle remains regular, with $|\sin q_4|\geq2/3$ along the explicit
circuit. The q lift, fast loop and independent body equations are checked
at 129 phases. The [analytic record](../../results/pointing_families_six/leaves/G-analytic-roll.json)
uses zero continuation charges. It states a zero pointing span and
constant exact direction on that circuit.

## Reproduction

Run from the project root with the installed Python project and Node.
The first command requests three fresh, capped numerical jobs. The other
commands check archived evidence without continuation.

```sh
PYTHONPATH=src python scripts/export_extended_pointing_leaves.py --out /tmp/pointing-fg-reproduction
PYTHONPATH=src python -m pytest tests/test_pointing_families_extended_leaves.py tests/test_pointing_families_leaves.py
node docs/paper/interactive/pointing_lab/check_extended_families_leaves.cjs
```
