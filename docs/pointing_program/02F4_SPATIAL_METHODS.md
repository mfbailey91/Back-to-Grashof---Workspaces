# URU full-pointing spatial proof

The quantity is the set of fixed tips at which the admitted assembly union supplies every unit tool direction. These rules use the static joint stops. A separate pose and its independent forward kinematics can inspect an individual direction.

## Closed wrist-sphere geometry

Use normalized spatial coordinates with equal proximal links `a = b = 1` and `0 < c < 1`. For W5 the elbow arcs are `[-140°, -100°] ∪ [100°, 140°]`, Q2 is `[-170°, 170°]`, and both wrist axes are `[-165°, 165°]`. Wfree has a single elbow arc `[80°, 140°]` and unrestricted Q2, Q4 and Q5. Each uses Q1 `[-α, α]` for `0 < α < 90°`, possibly with complete physical source lifts translated by whole turns. Source calibration is applied before the domain check.

The elbow law gives wrist-center radii `[2 cos 70°, 2 cos 50°]` for W5 and `[2 cos 70°, 2 cos 40°]` for Wfree. The projected wrist sphere is the closed XY disk of radius `c` centered at `(x,y)`. A nonzero projected wrist center can use either the positive-radius sector centered on +X or its negative-radius reflection. Their interiors are disjoint and their only shared point is the apex. The disk interior with that point removed is connected and must stay within one wedge. Closure then places the entire disk in the same closed wedge. An apex cannot provide a bridge between sectors. Since the two active normals have unit length, containment requires and is implied by

```
|x|sin α - |y|cos α ≥ c .
```

It follows that `r ≥ |x| ≥ c / sin α > c`. The nearest and farthest points on the wrist sphere are consequently at radii `r-c` and `r+c`. Putting both inside the closed elbow shell gives `L ≤ r ≤ H`, where `L = 2 cos 70° + c` and `H` is the family's upper wrist-center radius minus `c`. Any strict violation proves full-pointing NO independently of the available position evidence. If `H sin α < c` or `H < L`, the contradiction holds at every tip.

## Simultaneous shoulder and wrist construction

Wfree has a selectable yaw lift and elbow solution whenever the two inclusions hold. Its unrestricted shoulder and wrist realize the resulting configuration. W5's planar shoulders differ from the signed wrist-center bearing by half the elbow angle. When `c = 1/4` and `13° ≤ α ≤ 15°`, the wedge gives `|x| ≥ (1/4)/sin 15°`. The bound `r ≤ H` gives a tip elevation below 22° because `(1/4)/sin 15° > H cos 22°`. The wrist center swings by at most `arcsin(c/r) ≤ α`, hence it elevates by less than 37°. On the positive sheet both shoulder magnitudes stay below `37° + 70° = 107°`. On the negative sheet each stays more than `50° - 37° = 13°` from its forbidden half-turn. Reducing the lift to `[-180°, 180°]` places both inside the actual ±170° stops. The implementation also permits other ratios using a pointwise directed elevation check. It leaves a passing yaw and shell case OPEN when the shoulder construction cannot be proved.

For either elbow, take the usual wrist yaw and pitch representation with pitch in ±90°. If it fails the yaw limit, a wrist direction outside the opposing forearm cap can choose the supplementary pitch representation. Simultaneous failure places a tool ray within the cap about the negative forearm axis with cosine greater than `cos²15°`. This is the 02F.3 complementary elbow inequality. Wrist poles admit a free yaw. The W5 forearm axes are separated by the elbow angle, at least 100°. A unit ray meeting both failure-cap thresholds would have a projection on their bisector greater than `cos²15°`, strictly greater than the bound `cos 50°`. Thus at least one of the two already-admitted shoulder and elbow assemblies also supplies the wrist direction. The non-strict radial and bearing inequalities keep exact stops in the closed construction.

The ±90° shoulder counterexample defeats the unchecked formula. At negative X and tool +X, the required wrist point is `(-1.25, 0, 0)`. With `cos Q2 ≥ 0` and each planar link of length one, the signed radial component cannot be below −1. The physical scope checker excludes that profile and the independent 02F.3A heading verifier rejects the ray.

The target-independent proof reader can certify a whole profile by bounding the cosine of elevation from below by `c/(H sin α)`. For an applicable W5 profile, comparing that bound against `cos(40° - α)` proves the negative-sheet shoulder condition everywhere that the required yaw and radial inequalities hold. The whole-profile receipt is bound to geometry and exact physical stops. A different finger ratio may support an independently checked fixed-tip result even when that whole-profile comparison remains open.

## Thresholds and a proved region

The axial positive interval is `[max(L,c/sin α),H]` when nonempty. At `α★ = asin(c/H)` the wedge and shell demand `H ≤ |x| ≤ r ≤ H` and force `y = z = 0`. The two algebraic points `(±H,0,0)` meet both closed inequalities. Their shoulder and wrist construction remains legal. The exact symbolic claim and outward angle brackets are saved separately from rational request coordinates. The unit pin's own threshold is `asin(1/4)`.

The proof around `(517/500,0,0)` at 14° applies to the full closed cube of half-width `1/10000`. It bounds `|x|` below, `|y|` above, all three squared coordinates jointly, and both admitted shoulders before applying the complementary wrist argument. No grid interpolation enters this claim. At 13° the profile-level inequality proves emptiness independently of sampling. The inherited heading proof still exhibits a legal pose at the unit tip with tool +X.

## Fixed-tip readback

The 31 registered controls include the axial sweep, both exact threshold brackets, both signed sheets away from the axis, the narrower shoulder, and the 14° box. The independent cover disables all 02F.3A shortcuts at six fixed tips. It verifies both axial ±1 targets in 254 visits and the two admitted off-axis cases in 282 visits. The two nearby excluded off-axis cases required 445 and 414 visits at depth seven. Six independently checked cardinal headings at the box center and each of two signed box corners provide separate pose inspection. The universal claim at the tiny box comes from the closed inequalities above.

From the recovered source root, use the project Python environment and a fresh output directory.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts"
run=$(mktemp -d)
python -B scripts/check_uru_02f4_spatial.py register --out "$run/registry"
python -B scripts/check_uru_02f4_spatial.py solve --physical "$run/registry/physical.json" --out "$run/candidates"
python -B scripts/check_uru_02f4_spatial.py score --physical "$run/registry/physical.json" --expected "$run/registry/expected.json" --candidates "$run/candidates" --out "$run/score.json"
```
