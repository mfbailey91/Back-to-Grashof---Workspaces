# 02F.5F F1–F2 signed physical scope and common domain

The decision is universal pointing at a fixed tip. Different directions can use different elbow assemblies. The locked evidence binds the original six-axis calibration, ordered model-unit lengths and complete closed stop components. The reduced five-axis request supplies its static and task identities. J6 is inline with the tool through the tip and has a legal zero representative. Changing that spin interval, the order of the links, the architecture, calibration or any other stop moves the request outside this solver. An explicit selected ray keeps its sign and has a different task identity. Unsupported calibrated inputs abstain. Malformed requests and damaged proof packets fail admission.

## Common shell and signed projected yaw

Write \(p\) for the tip, \(r=\|p\|\), and \(w=p-cd\) for the wrist center for unit direction \(d\). The projected wrist centers fill the closed horizontal disk of radius \(c\) centered at \((x,y)\). The admitted yaw representation has two wedges meeting only at the origin. Removing that point from the disk leaves a connected set, so the entire disk has to fit in one wedge. This is equivalent to

\[
|x|\sin13^\circ-|y|\cos13^\circ\ge c.
\]

It implies \(r\ge c/\sin13^\circ>c\) and \(|x|>c\). Every wrist stays on the selected sheet, away from zero horizontal radius. The wrist radii range over the closed interval \([r-c,r+c]\). The two legal elbow components have the same wrist-radius image, \([m,M]\), with \(m=D(175^\circ)\) and \(M=D(120^\circ)\). Their joint membership therefore requires \(m+c\le r\le M-c\). The independent reader also compares squared \(r\), uses \(m^2=(a-b)^2+4ab\cos^2(87.5^\circ)\), and obtains the yaw trigonometry from the complementary angle.

## Both wrists cannot fail under the guards

For either elbow write the tool direction components in the forearm frame as forward \(f\cdot d\), lateral and meridional normal \(n\cdot d\). A principal bend of magnitude at most \(90^\circ\) always fits the bend stop. If its swivel fails, the alternative swivel fits, and that alternative bend also fits when the principal bend magnitude is at least \(15^\circ\). Wrist poles admit an arbitrary swivel. Away from a pole, simultaneous failure of the two wrist representations of one elbow therefore implies

\[
-f\cdot d>\cos^2(15^\circ),\qquad |n\cdot d|<\sin15^\circ.
\]

The inequalities are strict because the joint stops are closed. The two forearm unit vectors sum to \(2\cos\beta\,\widehat w\), and the difference of their consistently oriented meridional normals is \(2\sin\beta\,\widehat w\) up to sign. With \(C=d\cdot\widehat w\) and \(t=-\cos\beta=(a^2-b^2-s^2)/(2bs)\), a double failure requires \(tC>\cos^2(15^\circ)\) and \(|C|\sqrt{1-t^2}<\sin15^\circ\).

On 02 and 10, \(t\) decreases in \(s\) and the endpoint checks on \([c/\sin13^\circ-c,M]\) show \(|t|<\cos^2(15^\circ)\). On 06 the outward direction first requires

\[
s_0=\sqrt{a^2-b^2\sin^2(15^\circ)}-b\cos15^\circ,\qquad r\ge r_0=c+s_0.
\]

The radius above uses the positive root of \(s_0^2+2b\cos15^\circ s_0-(a^2-b^2)=0\). For \(0<r<c\), an outward heading requires a wrist radius \(c-r<m\). The origin is blocked in the same way with the chosen \(+X\) direction. For \(c\le r<r_0\), an outward heading either has \(s=r-c<m\) or has \(t>\cos15^\circ\). In the latter case the principal swivel is \(180^\circ\) and the complementary bend is strictly past \(165^\circ\) on both elbow branches. Thus below the bound the exact outward ray is a valid exclusion on both signed sheets. At equality the alternate wrist bend meets its closed limit.

For \(r\ge r_0\), \(s\ge s_0\). On the 06 wrist shell \(t>0\) and decreases. A double failure requires \(t>\cos^2(15^\circ)\), which bounds \(s\) above by the chosen strict cutoff. Put \(C_0(s)=(r_0^2-s^2-c^2)/(2cs)\), so \(C\ge C_0>0\) on that smaller interval. The reader uses the cutoff \(21/20\) and directed bounds \(C_0>0.80,\;C'_0>-6,\;t>0.93,\;-t'>1.9,\;1-t^2<0.14\). Hence the derivative of \(C_0\sqrt{1-t^2}\) multiplied by \(\sqrt{1-t^2}\) is greater than \(-6(0.14)+0.80(0.93)(1.9)>0\). This function equals \(\sin15^\circ\) at \(s_0\), which contradicts the second strict miss condition for any \(s\ge s_0\). The producer verifies a different cutoff and outward bounds on its shorter derivative interval.

## Positive sheet and scope of the result

All three profiles satisfy \(b/a<\sin66^\circ\). The direct-yaw shoulder angles therefore have magnitude at most \(90^\circ+\arcsin(b/a)<156^\circ\), within the actual closed stop at \(170^\circ\). Each legal wrist center has both shoulders in scope, and at least one wrist then serves every direction. This proves the positive sheet throughout its geometrically prescribed closed wedge and radial band, with the 06 correction. On the negative sheet the positive-shoulder argument cannot be used. The common gates and double-wrist proof there leave the mixed and simultaneous-shoulder tests to F3/F4.

The same angular bound also ensures that the whole mixed-candidate shoulder band has \(|\theta|<76^\circ\). The wedge implies the angle between the tip and wrist rays is no more than \(13^\circ\). Their resultant axial projection into the outward wrist meridian stays positive throughout the mixed band.

Interval contacts keep a legal mathematical equality. Where the rational input does not establish the exact relation and the enclosure still crosses zero, the route reports the first unresolved guard. For F2-only evidence the surviving negative tips retain their explicit pending reason. A verified full result says nothing about collision, motion continuity or roll.

## Evidence and replay

- The parent geometry returned OPEN at both signed \(x=\pm1.21633\) controls despite an independently blocked outward ray. Its general Narrow shape predicate admitted changed ordered lengths. The observations are in `domain-study/parent-negative.json`.
- The focused tests reopen the outward inverse and separate full-disk YES controls, signed off-axis yaw exclusions, outer one-sided checks and the exact task and calibration mutation tests.
- The physical-only supplemental run first sealed 4,186 queries with no outcome data in the solver. Both traversals independently verified every F2 packet and matched exactly. Post-score F2 had 2,040 YES, 52 NO and 2,094 negative-sheet OPEN, with zero disagreements. The per-arm counts and hashes are in `domain-study/grid-domain/summary.json`.

~~~sh
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1
python -m pytest -q -p no:cacheprovider tests/test_uru_02f5f_domain.py
python "$evidence/domain-study/f2_readback.py" --release "$parent" \
  --external "$kit/research/evidence/grid_packets.jsonl.gz" \
  --out "$new_f2_readback" --workers 4
~~~
