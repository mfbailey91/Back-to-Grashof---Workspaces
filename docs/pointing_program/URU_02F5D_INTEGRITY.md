# 02F.5D evidence admission corrections

These corrections apply to a newly reproduced 02F.5C-cohort archive. The pinned worktree, its historical archive and the original Pointing Lab retain their original bytes.

| Gate | Parent observation | Reopened correction |
| --- | --- | --- |
| D1a | Swapping positions 0 and 5837 on P001-overview in both decoded reach orders and resealing both views admitted reach at (−2,−2,−2). The parent offline reconstruction also accepted that common-mode swap. | A fresh independent receipt binds literal physical windows and each ordered raw manifest, policy, source inventory, reconstructed report, registration and view digest. Publication and fresh offline comparison reject the coherently resealed swap. |
| D1b | A 0.91 inside proof at 0.89, removed outer ray, zeroed width, yaw ceiling [99,100], and a positive-sheet inside proof all passed the parent gate. | The corrected reader reopens exact radius, negative sheet, yaw wedge, shell, bracket side and both directed specimens. A proved lower threshold at or above the yaw ceiling is the sole absence rule. All five authentic radius rows reopen. |
| D1c | The chart legend called geometric ε positive and negative physical elbow. | The chart labels geometric ε and publishes the physical relation. Four exact nominated rays reopen both elbow signs under the original directed inverse and independent forward evaluation. |
| D1d | P046-detail[10043] displayed the incomplete disk citation on cold final NO, then changed to the blocker after visiting Evidence. Warming could also attach a final blocker to disk-only OPEN. | Cold, warm, Evidence, saved URL, browser back and exported JSON each resolve citation from exact identity, stage and grade. Final NO cites the blocker. Disk-only OPEN cites the incomplete disk. |
| D1e | A syntactically valid seed of 32 zeroes passed the historical audit. | The frozen 5C generator reproduces the original 96 ordered physical bytes and six ordered strata of 16. Zeroed seed, reordered rows and swapped strata fail. The previous draw carries a retrospective label. |
| D1f | A valid supplied blocker could be described as discovered by the recorded method with zero attempts. | A separate reader admits a directed exclusion without claiming discovery. Deterministic search replay binds the policy, location, first successful ray and attempts across the full two 42,911-case orders. Both orders reopened 8,327 discovered blocked directions. Production also binds the separate discovery receipts. |

## Reach equations

For each fixed tip and centered yaw limit \(\alpha\), the closest admitted vertical yaw plane has horizontal normal separation
\[
\Delta = \max(0, |y|\cos\alpha-|x|\sin\alpha).
\]
The absolute \(x\) accounts for both signed radial possibilities of the wrist center in an admitted vertical plane. Let \(r^2=x^2+y^2+z^2\). The length of the orthogonal projection of the tip into this plane is
\[
\rho = \sqrt{r^2-\Delta^2}.
\]
For ordered links \(a,b\) and paired elbow band with lower and upper angles \(l,u\), the relaxed wrist shell has radii
\[
m=\sqrt{a^2+b^2+2ab\cos u},\qquad M=\sqrt{a^2+b^2+2ab\cos l}.
\]
The closest wrist center in that plane is obtained by clamping the projected radius to this shell.
\[
d^2_{\min}=\Delta^2+\max(0,m-\rho,\rho-M)^2.
\]
A directed enclosure proving \(d_{\min}^2>c^2\) excludes reach. Equality continues to the constructive check. Verified compatible poses establish reach without deciding universality.

## P155 equations and section margins

For P155 on negative X, the wrist-centered disk variables obey
\[
D=\sqrt{r^2-c^2+c^2 A^2},\qquad s=D-cA,\qquad q=\frac{a^2-b^2-s^2}{2bs},\qquad t=\sqrt{1-q^2}.
\]
For the opposing elbow wrist use \(P=qA+tB\) and \(U=tA-qB\). The strict wrist exclusion requires simultaneous positivity of \(P\), \(\sin 15^\circ-|U|\), and
\[
P^2\sin^2 15^\circ-(1-A^2-B^2)\cos^2 15^\circ.
\]
The corresponding lower shoulder crossing is
\[
Z_-=D\sin(\gamma-10^\circ)+cB\cos(\gamma-10^\circ).
\]
The exact admitted threshold is the infimum of this lower crossing over the strict feasible failures. At equality the shoulder remains legal. The exact outside specimen lies above the certified upper bound and inside the yaw wedge.

The regenerated section record reports interval slacks for the disk circumference, opposing forearm sign, alternate wrist pitch and principal wrist yaw, plus the physical outside shoulder clearance. The upper witnesses have small circle and alternate pitch margins. Their principal yaw exclusion has slack. These values describe strict nearby failures and preserve the distinction from limiting contact.

~~~sh
python scripts/verify_uru_02f5c_reach_admission.py --windows "$parent/inputs/physical/windows.json" --raw "$parent/evidence/reach" --proposed "$parent/evidence/reach" --out "$work/raw-reach"
python scripts/verify_uru_02f5d_draw.py --generator "$original_5c_kit/tools/draw_holdouts.py" --freeze "$parent/evidence/challenges/freeze.json" --physical "$parent/evidence/challenges/fresh/physical.json" --audit "$parent/evidence/challenges/fresh/audit.json" --out "$work/retrospective-draw.json"
for order in forward reverse; do
  python scripts/verify_uru_02f5d_discovery.py --inputs "$parent/inputs/matched-physical.jsonl.gz" --disk "$parent/evidence/disk/$order" --missing "$parent/evidence/missing/$order" --order "$order" --out "$work/discovery-$order.json"
done
python scripts/check_uru_02f5d_elbow_labels.py
node scripts/check_uru_02f5d_citations.cjs "$offline_extract" "$work/citations.json" green
~~~

Projection and offline building require `--reach-admission "$work/raw-reach/verified.json"` and `--discovery-admission "$work"`.
