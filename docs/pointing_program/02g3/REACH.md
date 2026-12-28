# URU 02G.3 · Joint-limited reach reconstruction

**Scope.** For each Cartesian tip, one admissible unit tool axis and one legal configuration suffice. The full-pointing question quantifies over every direction and uses separate evidence. This work builds implicit physical regions, adaptive volume bounds and section enclosures. All inherited reach triangulations retain their earlier dispositions. No solids were generated here.

## A sufficient regime for an exact reach equation

Use the calibrated Narrow URU with ordered lengths \(a\ge b>0,\ c>0\), yaw \(\pm13^\circ\), shoulder \(\pm170^\circ\), elbow magnitudes \([120^\circ,175^\circ]\), wrist axes \(\pm165^\circ\) and a legal zero coaxial roll. Write

\[
m^2=a^2+b^2+2ab\cos175^\circ,\qquad M^2=a^2+b^2-ab,\qquad K=a^2-b^2.
\]

For \(p=(x,y,z)\), define the distance to the nearest admitted **vertical plane** and its projected radius by

\[
n=\max(0, |y|\cos13^\circ-|x|\sin13^\circ),\qquad
\rho=\sqrt{\|p\|^2-n^2}.
\]

Both horizontal signs on that plane matter. Test the following three sufficient guards.

1. \(M-m\ge 2c\).
2. \(\max_{s\in\{m,M\}}(s+K/s)/(2a)<\cos10^\circ\).
3. For \(u(s)=(s-K/s)/(2b)\), require \(\max(0,u(M),-u(M-2c))<\cos^2 15^\circ\). This test applies after guard 1.

The implementation conservatively requires strictly positive enclosed slack on all guards. Under these hypotheses the following single closed inequality characterizes the joint-limited **reach** set.

\[
\boxed{\quad n^2+\max(0,m-\rho,\rho-M)^2\le c^2.\quad}
\]

**Necessity.** For any wrist radius \(s\) in the elbow shell, a point on a legal yaw plane has squared tip distance at least \(\|p\|^2+s^2-2s\rho\). The nearest plane maximizes projected length. Minimizing over the closed shell gives the displayed condition.

**Sufficiency.** Put \(D=\sqrt{c^2-n^2}\). The projected interval \([\rho-D,\rho+D]\) intersects \([m,M]\). Prefer the endpoint \(s=\rho+D\) whenever \(\rho+D\le M\). This endpoint is at least \(m\) by intersection. Otherwise choose \(s=\rho-D\). In this second case \(s>M-2D\ge M-2c\ge m\), and \(s\le M\) by intersection. Use the selected radius on the projected tip ray. When \(\rho=0\), choose an arbitrary in-plane ray with \(s=D\). This gives exactly the prescribed terminal length. The tool vector's in-plane projection then points along or opposite to the wrist ray, including the zero-projection case.

Both elbow choices are legal. Let \(\gamma\) be the upper-arm deviation from the wrist radius. Its cosine \((s+K/s)/(2a)\) is convex in \(s>0\), so guard 2 yields \(10^\circ<\gamma\le90^\circ\). The two shoulder angles are separated by \(2\gamma>20^\circ\), larger than the forbidden shoulder arc. At least one survives, including at a polar wrist.

For either elbow, the forearm's dot product with the unit wrist radius is \(u(s)\), increasing with \(s\). The forearm lies in the yaw plane. Write \((X,Y,Z)\) for the unit tool axis in the forearm frame. For \(s=\rho+D\), the projection points inward and \(X=-(D/c)u(s)\ge-\max(0,u(M))\). For \(s=\rho-D\), it points outward and \(X=(D/c)u(s)\ge-\max(0,-u(M-2c))\). Hence guard 3 guarantees \(X>-\cos^2 15^\circ\). Only a sufficiently negative \(X\) could defeat both equivalent wrist representations.

Failure of the principal wrist representation requires \(X<0\) and \(|Y|<|X|\tan15^\circ\). In this sector failure of the alternate representation requires \(|Z|<\sin15^\circ\). Squaring and adding to \(X^2\) would imply \(|X|>\cos^2 15^\circ\), a contradiction. At least one wrist representation therefore works on each elbow. Roll zero is legal. This yields a simultaneous legal configuration.

**Two Narrow profiles satisfy all three guards.** The first implementation required a two-sided bound on \(|u|\). This rejected arm 02 near its folded limit even though the inward projection there makes \(X\) positive. The signed test admits arm 02 while preserving arm 10. The following lower slack bounds come from directed rational enclosures, rounded down.

| Narrow arm | Thickness | Shoulder | Old absolute wrist margin | New signed wrist margin |
|---|---:|---:|---:|---:|
| 02 | 0.62435 | 0.01663 | −0.00967 | 0.65566 |
| 10 | 1.18318 | 0.19842 | 0.20346 | 0.51091 |

The other eight Narrow profiles fail at least one guard. In particular arm 06 does not pass the shoulder test. Failure of a guard establishes no physical exclusion. This derivation has numerical cross-checks and remains subject to independent mathematical review. At contacts the closed formula is authoritative, with any interval evaluation unable to distinguish the sign retained as OPEN.

See the [independent projection check](REACH_PROJECTION.md) for a separate inverse reconstruction, forward-kinematics and joint-stop validation on the two admitted profiles.

## Other approaches used in this run

For the other registered Narrow lines the nearest-plane distance still supplies exclusions. For inclusion intersect the projected tool circle with the elbow annulus and choose \(s=\min(M,\rho+D)\) if \(s\ge\max(m,|\rho-D|)\). The resulting shoulder pair is separated when guard 2 holds locally at \(s\). For \(s=\rho+D\), a projected tip ray of absolute elevation above \(10^\circ\) also suffices. If both shoulders belonged to the same open forbidden arc, their shorter arc midpoint would belong to it too, contradicting this elevation.

The wrist is admitted when \(n/c\ge\sin15^\circ\), since \(|Y|\) alone then clears the principal limit. A second test accepts a nonnegative forearm dot product. Write \(A,B\) for the angles between the wrist radius and the forearm and tool axis respectively. If their cosines are nonnegative and \(\cos^2 A+\cos^2 B\ge1\), the angular separation is at most \(A+B\le90^\circ\). Here \(\cos B=(\|p\|^2-s^2-c^2)/(2cs)\). Inconclusive tests remain OPEN. The code makes no extrapolation from this sufficient construction to all other Narrow profiles.

Arm 02 Typical90 uses the calibrated six-feature distance description in `uru_02g2/sections/reach_distance.py`. The new evaluation propagates interval coordinates through all six eligibility and distance tests. YES requires a valid feature within distance \(c\) throughout the cell. NO requires that every feature is excluded or too distant throughout. The chart from the earlier exact meridian reader and the Narrow independent circle reader supply separate point comparisons.

## Measured scope

The archived 222 adverse reach edges are distinct from the 396 full-pointing edges. The new interval partitions cover all 222, including 201 positive bands and 21 excluded gaps. Every edge has two explicitly unresolved transition strips. The maximum total unresolved parameter length is \(115/274877906944\), about \(4.18\times10^{-10}\) of one edge. All 717 D06 probes match. There is no uniqueness claim for events inside an OPEN strip, and no change in the old mesh score.

| Physical case | Prior volume bounds | New volume bounds | Section and area bounds |
|---|---|---|---|
| 10 Narrow | [0, 5.379] | [2.7393, 3.0289] | \(z=0\), [1.31919, 1.33212] |
| 02 Narrow | [0, 9.387] | [5.55645, 5.94942] | \(z=0\), [2.26487, 2.28138] |
| 02 Typical90 | [92.542, 122.615] | [105.2478, 109.9148] | \(x=-1.35\), [22.22262, 22.26575] |

Volumes and areas use model units cubed and squared. Rounded bounds above expand outward. These enclosures reflect both stronger predicates and deeper subdivision. The entire signed cube is evaluated, with no reflection or orientation assumption about the physical model. Of 8,448 fresh arm–position challenges and 1,160 independently tested decisive cell centers, no opposing grades were observed. The finite comparisons do not establish continuous correctness. Continuous coverage rests on the inclusion and exclusion arguments and directed arithmetic.

## Reproduction

Run inside the integration checkout with the project Python environment. Set `PREVIOUS` to the archived 02G.2 run or handoff and `OUT` to a new reach output directory.

```sh
export PYTHONPATH=src:scripts PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python scripts/uru_02g3_reach.py --previous "$PREVIOUS" --output "$OUT"
python scripts/uru_02g3_reach.py --previous "$PREVIOUS" --output "$OUT" --verify
URU02G2_TEST_RUN="$PREVIOUS" python -m pytest -p no:cacheprovider -o addopts= -q tests/test_uru_02g3_reach.py
```

`reach.json` binds the two pinned physical inputs, analytical guards, challenge counts, measures, convergence and file digests. `edge_covers.jsonl` gives exact rational endpoints on \([0,1]\). Six compressed JSON files hold disjoint-interior quadtree and octree leaves grouped by level and grade. In a free coordinate, index \(i\) at level \(k\) spans \(L[2i/2^k-1,\ 2(i+1)/2^k-1]\) with \(L=a+b+c\). Axis numbers start at zero. Any contact of two cells shares a measure-zero boundary. Lower measures count YES leaves and upper measures include every OPEN leaf. `reach_sections.png` highlights unresolved boundary cells. Replay recomputes the line and spatial results and compares uncompressed evidence. The image is hash-checked against its recorded bytes. Replay shares the original interval code. The separate point checks use earlier project algorithms.
