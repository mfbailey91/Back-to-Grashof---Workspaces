# URU transition laws in the joint-stop opening box

The task is simultaneous legal full pointing at a fixed tip. The shoulder, elbow and wrist on one assembly must all serve the requested direction. The assembly may change with the direction. J6 is coaxial, its calibration is retained and zero roll is legal.

## Proven scope

The three ordered 5E Narrow geometries retain J1 at ±13°, J3 on the two closed bands [−175°,−120°] and [120°,175°], and J6 at ±360°. Let S, U and V be the symmetric half-ranges of J2, J4 and J5. The opening box is S ∈ [170°,180°], U,V ∈ [165°,180°]. The continuous claims are

| Arm | All three stops below 180° | At least one stop exactly 180° |
|---|---:|---:|
| 02 | 2 components | 2 components |
| 06 | 4 components | 2 components |
| 10 | 4 components | 2 components |

A profile with a tighter stop has no automatic topology claim. Every tested point at such a profile keeps its own YES, NO, or OPEN independently of this table.

## Common coordinates and exclusion conditions

Write r = ‖p‖ and s = ‖p−cd‖ with ordered links (a,b,c). Put K = a²−b², m = D(175°) and M = D(120°), where D(e)² = a²+b²+2ab cos e. Full pointing requires the closed yaw wedge and elbow shell

    |x| sin13° − |y| cos13° ≥ c,
    m+c ≤ r ≤ M−c.

The two yaw signs cannot connect across x=0. At each allowed r,z the angular fiber is a closed interval in its own signed sector and contracts to y=0. The meridional height is bounded by Y(r) = √(r²−(c/sin13°)²). The complete profile 02 anchor fills this necessary region. Both set inclusions for widened stops follow because the common necessary conditions are unchanged and expanding a stop preserves every legal configuration.

For positive deficits ζ4=180°−U and ζ5=180°−V, let t be the signed normal to the forearm, ℓ the lateral component and P the magnitude of the backward component. A wrist failure is strict exactly where P>0, |t|<sin ζ5 and |ℓ|<sin ζ4 √(1−t²). The projected planar edge P=√(1−t²) can therefore fail strictly. The two bend edges have lower backward endpoint cos ζ4 cos ζ5 and upper endpoint cos ζ5, each at its own t=±sin ζ5. The producer and independent disk reader use separate bend and swivel deficits.

For an actual wrist miss at an allowed tip, the signed yaw reduction and the original wrist-radius equation determine the legal root. For the opening box the derivative in s² is bounded below by 1−(c/b)(1+sin15°|cot175°|)>0, and the unsquared inverse branch is positive by (b−c)sin175°−c sin15°>0. The upper-arm angle γ is below 66°. Adding the shoulder deficit at most 10° and the tip–wrist tilt at most 13° keeps the meridional projection forward. Both components of the wrist patch remain represented through the two possible signs of ℓ. Holding s and the radial tool component fixed, varying the upward tool component changes the contact height strictly. Thus the endpoints of the mixed failure range occur on the four closed edges with their interiors. The open physical patch and strictly varying shoulder angle generate the open height range (L,U). There are three potentially excluding open bands, namely (L,U), (−U,−L) and (−B,B). A contact can lie in a different band.

When U=180°, any primary bend within ±90° has legal swivel. When V=180°, one of the alternate swivel angles spaced by 180° is legal for U≥165°. In either case the strict wrist miss is empty. When S=180°, the shoulder never fails. These are statements about the original wrist and shoulder representations at the closed turn.

## Arm 10

Shoulder failures are disjoint over the entire wrist-radius interval. Simultaneous wrist failure is excluded by the projection threshold inherited from the unchanged geometry, with a strictly larger legal wrist range preserving this property. Hence each closed full-turn face fills the original necessary region.

For strictly positive deficits take the exact opposite-forearm direction on the negative sheet at wrist elevation θ=γ. One shoulder requires 180°, and the other elbow's wrist points exactly backward. Both therefore fail at that heading. For each r the graph uses

    s² = [b(r²−c²)−cK]/(b−c).

The exact reader admits s within [m,M] over the full allowed radial span. This graph and its height reflection separate the upper, central and lower parts of the negative sheet, including radii where a barrier lies beyond the yaw envelope. Positive and negative anchors and both polar witnesses reopen by inherited independent disk checks and remain legal when any stop opens.

For the upper bound, the whole interval cover verifies L>0. Thus the negative central band includes the equator along its radial span. At fixed physical wrist parameters, polar feasibility is equivalent to X₊²+c²ℓ² ≥ (c/sin13°)², where X₊ is the forward meridional coordinate at the upper shoulder contact. The interval proof excludes this predicate below s=1/2 and proves X₊ increasing above that split. As s increases with r for each parameter pair, every such feasibility condition defines a terminal radial interval. Their intersection is terminal, and the independent polar witnesses show it is nonempty. Each polar band has continuous height bounds and connected fibers. There are three negative and one positive components. The upper and lower interval covers extend over the continuous stop deficits, so the result includes 179.99° without reliance on a grid near 180°.

## Arm 06

With both wrist deficits positive, the outward direction forces s≥s₀, where

    s₀ = √(a²−b² sin² ζ5) − b cos ζ5.

This follows from the exact complementary bend limit at the backward forearm; the strict outward direction excludes r<c+max(m,s₀). When either wrist stop covers a full turn the wrist correction is absent. For the opening box, simultaneous wrist failure would require τC>cosζ4 cosζ5 and C√(1−τ²)<sinζ5, where τ=(K−s²)/(2bs) and C=d·ŵ. The first inequality gives s<1.05. At the corrected inner radius define C₀(s)=(r₀²−s²−c²)/(2cs), where r₀=c+max(m,s₀). On the remaining interval, C≥C₀>0.70, C₀′>−6, τ>0.93 and −τ′>1.9. Thus C₀√(1−τ²) increases, beginning at least at sinζ5. This contradicts the second strict inequality. Positive X consequently fills its guarded region.

In the half-open box the opposite-forearm graph stays strictly above 0.15, which is checked over the whole radial span from m+c to M−c. On the extended radial domain the interval proof also shows B<0.15, L>−0.15, X₊>c/sin13° and a positive derivative of the lower contact height with s. In order, these conditions keep the shoulder exclusion and reflected mixed band away from the polar regions, establish survival of both polar bands at every allowed radius and prove that L increases with r. Since the graph is never crossed, the four validated starting witnesses occupy separate components.

For the central region use B≤|z|≤min(L,Y). For each s its maximum simultaneous-shoulder failure height decreases with r because the radial projection of the tool direction is greater than sin(180°−S). The optimizing s-domain shrinks as r increases. This makes B nonincreasing. The worst-case B bound uses S=170° and r=m+c, so it remains valid when the actual radial floor is raised. As L and Y increase, the central radial set is terminal. B vanishes at or before r=s₁₀+c with s₁₀=a cos10°−√(b²−a²sin²10°). This lies strictly before the outer radius. The two signed halves of the central region join at the verified negative-X equator. Both polar bands retain connected continuous fibers. The negative sheet thus has exactly three components and the positive sheet exactly one.

For S=180° the corrected shell and wedge suffice on both signed sheets via the simultaneous-wrist exclusion above. For a wrist full-turn face, only the both-shoulder band remains. The negative sheet keeps both height strips B(r)≤|z|≤Y(r), with B<0.15<Y even at the smallest radius. The two strips are each connected and meet through the equator after B vanishes. Thus all closed faces have two components, including the faces that keep a nonzero shoulder deficit.

## The three scalar events

For S=170° and U=165° the radial-floor switch is the unique root s₀=m, bracketed by V=170.529139° and 170.531139°. The root s₀ decreases with V because it solves s₀²+2b cosζ5 s₀−K=0. Independently compare the polynomial at m.

When the wrist limits are both nonfull, the both-shoulder obstruction disappears when S reaches 180°−γ(max(m,s₀)). On arm 06, γ(s) increases throughout the elbow interval since s²<K. The brackets are S=172.956907° to 172.958907° for U=V=165°, and S=175.529139° to 175.531139° for U=165°, V=175°. All eighteen bracket endpoints, including the wider steps, replay by direct and independent chord calculations. Below each shoulder bracket the double-shoulder obstruction is present at the inner radial floor. Above it the obstruction is absent at every wrist radius. These scalar events change constraints within the four-component half-open domain.

## Evidence and limits

G1 registered 1,920 point requests. G2 registered 3,840 more. Both signs of each off-axis coordinate occur with both perturbation sides for each sampled feature. G1 retained 43 OPEN after all checked routes. G2 had no combined OPEN. The nested-profile test observed no case where opening a stop changed a checked YES to NO. The fixed-tip and topology proofs have separate receipts. The tighter-stop topology upper bounds and the remaining G1 negative-sheet cases retain their first failed guards. The point rosters and plots are checks on these results.
