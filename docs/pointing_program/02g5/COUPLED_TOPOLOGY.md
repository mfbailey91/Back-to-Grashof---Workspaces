# Coupled-limit topology in Work 02G.5

The independently reopened ledger contains 108 physical profiles. All 96
accepted decisions from 02G.4 are retained. Seven profiles now have complete
four-component proofs. There are 103 ACCEPT and five PARTIAL decisions.
The accepted counts are 65 with two components and 38 with four.

| Batch | Newly verified profiles | Total accepted |
| --- | --- | ---: |
| T1 | G-10-170-150-150, G-10-170-165-150 | 98 |
| T2 | G-10-160-150-150, G-10-160-150-165, G-10-160-165-150, G-10-160-165-165 | 102 |
| T3 | G-06-170-150-150 | 103 |
| T4 | Five Arm 06 scopes retained as PARTIAL | 103 |

The topology registry binds the physical ID, ordered links, exact calibrated
stops, flange convention, full-pointing task and proof revision. Every new
entry joins one historical hold. The unchanged 02G.4 ledger is first reopened
through its own reader. Both ledgers retain the same 108 IDs. The result uses
proof files named for the physical ID and a before/after ledger for review.

## Four-component proof

These cases inherit the mixed-band argument from
[02G.4](../02g4/COUPLED_06_10.md). Full pointing needs at least one
simultaneous legal solution on every heading. Separate shoulder or wrist
tests are insufficient if the two failures happen on opposite elbows.
The accepted cases exclude the simultaneous two-shoulder and two-wrist
obstructions on the admitted shell. The remaining mixed bands are strict,
open height intervals in the negative signed sheet.

For each admitted tip radius the inverse wrist root is unique and
continuous over the connected physical wrist parameter patch. The independent
partition checks that the mixed intervals start above the equator and checks
their far contacts against the closed yaw cap. On Arm 10 each polar component
has a nonempty terminal radial support. On the promoted Arm 06 case each
polar component has the whole remaining closed radial support. Both
negative polar regions and the connected central region have path
contractions to their signed meridian. The strict failure bands separate
those three regions. The positive yaw sheet contributes one more. Four
independently reopened direction disks test the four regions on each
accepted physical profile. Two reflected all-branch exclusions verify that
each separating band contains a strict blocked direction. A different
heading proves same-tip reach, and the blocked heading becomes legal when
only J4 is opened to a full turn. These directed tests challenge the
geometry and the continuous partition carries the topology proof.

T1 uses the original mixed-band cover and reader after generalizing the
registry. T2 retains the forward-side sign before squaring. The squared
residual as a function of wrist radius squared has positive curvature.
Writing the residual in distance from the left interval endpoint gives
$R_0+g d+A d^2$ with $A>0$. Its lower bound on the positive half-line is
$R_0-\min(g,0)^2/(4A)$. The wider half-line matters for the proof because
the old slope test rejected a negative initial slope on the bounded
interval. For Arm 10 at 160° the computed slope is approximately
−0.4524311427 and the certified lower bound is approximately +0.0205816533.
The reader expands the polynomial and checks its two finite interval
endpoints and any interior stationary point. For wrist pair 165°/165°,
a separately checked full-shoulder argument compares the largest
absolute forearm backward projection with $\cos(15^\circ)^2$. A strict
gap excludes simultaneous wrist loss. This admission is limited to the
calibrated Arm 10 scope.

For T3 the verified two-wrist strip at full shoulder excludes the radii
between the outward floor near 1.2665186308 and the second radius near
1.2676341165. The producer takes the strict bound and attainment proof from
the previously checked D07 wrist argument. The reader reopens that proof,
recomputes the second radius with a conjugate-root formula, and verifies
that it is the active lower bound in global guards, starting rectangles,
radius pruning, polar support and all witness checks. The algebraic second
radius itself remains included in the necessary shell because the
two-wrist radius exclusion is strict. A direction check below the boundary
and a complete direction disk above it check the physical change. At that
exact radius any remaining mixed obstruction still has to be considered.

## The five remaining Arm 06 profiles

The remaining profiles are G-06-160-150-150, G-06-160-150-165,
G-06-160-165-150, G-06-160-165-165 and G-06-170-150-165.
The old outer cell is $r\in[1.444,1.445]$. Intersecting its physical
wrist range with $[r_{\rm lo}-c,r_{\rm hi}+c]$ eliminates simultaneous
two-shoulder and two-wrist failure there. For G-06-160-150-150 the two
lower margins are +0.02000739486 and +0.19066452304. Both mixed
combinations are still possible. Verified upper and lower outer probes
lose the direction because one elbow fails J2 and the opposite elbow's
two wrist representations fail separately on J4 and J5. Reflected
probes exchange the elbow signs.

At the inner equator, these five profiles genuinely lose the outward
heading when both elbows require a shoulder angle in the forbidden rear
arc. All five independently read back two J2 exclusions on the physical
yaw branch. For example, G-06-160-150-150 at
$(-131519/100000,0,0)$ has a legal inward heading and the outward
direction $(-1,0,0)$ is excluded. This is an actual obstruction,
while failure of a sufficient global test only leaves an open claim.

The radius events include the elbow, yaw and wrist bounds and the
admissible shoulder roots
$a\cos\eta\pm\sqrt{b^2-a^2\sin^2\eta}$. The small outward
shoulder-transition enclosures are [1.362751, 1.362753] at 160° and
[1.233790, 1.233792] at 170°. Each encloses the low shoulder root
translated by the tool length. At the contact the two closed shoulder
stops include equality. Each case still needs an incidence proof
showing how its inner two-shoulder gap and the two mixed bands join
after clipping by the shell and yaw boundaries. The recorded probes
give no new component count. Exact mixed height envelopes remain open
even for the seven profiles whose component counts are now proved.
