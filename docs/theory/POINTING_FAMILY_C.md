# Family C — shoulder U, elbow U, terminal R

Family C is a five-revolute source with a shoulder universal, an elbow universal and a terminal hinge. The terminal and last elbow hinges are parallel and separated in every assembly. This architecture is distinct from Family A even when the three physical lengths agree.

| Joint | Home point | Home axis | Physical group |
| --- | --- | --- | --- |
| 1 | O = (0, 0, 0) | +z | Shoulder U |
| 2 | O | +y | Shoulder U |
| 3 | E = (a, 0, 0) | +z | Elbow U |
| 4 | E | +y | Elbow U |
| 5 | W = (a+b, 0, 0) | +y | Terminal R |

Home tool point is (a+b+c, 0, 0) with unit direction +x. The physical lengths satisfy a,b > 0 and c ≥ 0, expressed in a consistent length unit. The source uses right-handed active rotations and unrestricted revolute angles. Joint 2 and Joint 3 are skew at distance a. Joints 4 and 5 are parallel at distance b. Those distances are invariant under preceding joint motions.

## Exact direction rule

Write k = +z, Q = Rz(q1) Ry(q2), u = Q(+x), n = Qk, and w = p−cd. The upper arm ends at a u and the unit forearm direction is f = (w−a u)/b. Joint 3 can choose any common hinge-plane normal m perpendicular to n because m = Q Rz(q3)(+y). Joints 4 and 5 then independently set f and d in that plane. Thus the conditions are |w−a u| = b and n · ((w−a u) × d) = 0. For f and d collinear, there is always a compatible normal perpendicular to n and f. Otherwise the normal is parallel to f × d.

For nonvertical u, n is parallel to the projection k−(k·u)u. At a vertical u the yaw is free and can choose a horizontal n orthogonal to the required plane normal. The following common polynomial condition therefore applies at every u, including the poles.

```text
g(u) = [k−(k·u)u] · [(w−a u) × d] = 0
```

When w ≠ 0, first require |a−b| ≤ |w| ≤ a+b. Set h = (|w|²+a²−b²)/(2a|w|). Every triangle solution is u = h ŵ + sqrt(1−h²)(e₁ cos t + e₂ sin t), with e₁,e₂ perpendicular to ŵ. Expanding g gives a trigonometric polynomial of degree at most two because u·(u×d) = 0 and ŵ·(w×d) = 0. Thus direction feasibility is equivalent to the existence of a root on that circle, equivalently min g ≤ 0 ≤ max g. A tangent triangle gives a singleton. When w = 0, a = b is necessary and u = d produces f = −d.

The Python and offline JavaScript implementations multiply by (1+x²)² in two half-angle charts with x = tan(t/2) in [−1,1]. The charts are centered at 0 and π and cover the full circle without divisions near an omitted point. The quartic roots are isolated by recursively partitioning at derivative roots. The implementation tests both endpoints and stationary zeros along with strict sign changes. Near-identically-zero polynomials are handled explicitly. Candidate angles are lifted to physical q by orienting the elbow plane and solving the two hinge angles. Source FK independently checks every pose against the target and requested direction. An unresolved numerical lift is reported as unknown.

The direction criterion itself is exact. Its floating-point evaluator uses a normalized position tolerance of 2×10⁻¹⁰ and the same absolute unit-direction tolerance, a geometric contact threshold of 2×10⁻¹², and a relative polynomial value threshold of 64 machine epsilons when isolating stationary roots. Those checks do not establish nonsingular workspace or continuous inverse kinematics.

## Pointing workspace and parameter coordinates

An independent polynomial source expression takes (Cᵢ,Sᵢ) on the five unit circles. Set x=(C₁C₂,S₁C₂,−S₂), n=(C₁S₂,S₁S₂,C₂), y=(−S₁,C₁,0) and v=C₃ x+S₃ y. Then f=C₄ v−S₄ n, d=(C₄C₅−S₄S₅)v−(S₄C₅+C₄S₅)n and p=ax+bf+cd. The focused test constructs exact rational source sin/cos tuples and compares both directions of the implementation against this expression.

The exact all-assembly full-pointing rule is the semialgebraic condition

```text
for every d with |d|²=1, there exists u with |u|²=1,
|p−cd−a u|²=b² and g(u)=0.
```

The first yaw gives axial symmetry. The parent query uses (a,b,c,r,z) with r = hypot(pₓ,pᵧ), signed z = p_z, and the ordered home axes above. Numerical evaluation scales lengths and target by max(a,b,c,|pₓ|,|pᵧ|,|p_z|). The UI may use its documented shared normalization for display. Neither map moves the physical attachment points or substitutes |p| for signed height.

The position-only workspace is the exact radial shell with outer radius T = a+b+c and inner radius max(0, 2 max(a,b,c)−T). The triangle inequality gives necessity. For sufficiency, set q3 = 0, place the three links in the target meridian, and use the three coplanar pitches and freely selected yaw. Accordingly a target in the shell and missing a direction is PARTIAL. The shell for w gives the necessary all-direction envelope | |p|−c | ≥ |a−b| and |p|+c ≤ a+b. This envelope is sufficient for targets on the z-axis because w, d and k then lie in a common plane. A triangle solution u in that plane gives g = 0 for each requested direction.

### Certified inner region

Let R = |p| ≤ c and require [c−R,c+R] ⊂ [|a−b|,a+b]. For each nonzero w choose the two triangle solutions in the plane of w and d. Their forearms have axial projection j = (|w|²+b²−a²)/(2b|w|) and transverse projections ±sqrt(1−j²). At both solutions the u·(w×d) term vanishes. If |j| ≤ |ŵ·d|, their plane cross products with d have opposite signs or vanish. A root of g follows on the connected triangle circle. The collinear case uses a plane containing k and w. The zero-wrist case uses the direct construction above.

For unequal proximal lengths a uniform sufficient inequality is max(|j(c−R)|, |j(c+R)|) ≤ (c−R)/(c+R) when c−R > 0. The maximum occurs at an endpoint because w + (b²−a²)/w is monotonically increasing for b ≤ a and positive convex for b > a. For a = b the condition is |w|² ≤ 2a(c−p·d). A uniform sufficient test is R²+c²−2ac+2|a−c|R ≤ 0. For (1,1,0.5) these bounds certify the closed ball R ≤ 0.5, including the requested R ≤ 0.1 control. This is a sufficient all-direction certificate and does not specify the full workspace boundary.

### Architecture separation

Use (a,b,c)=(1,1,0.5), w=(1.99,0,0), d=(−112/113,15/113,0) and p=w+0.5d. Here |p|≈1.4959 lies in the radial full-pointing set of A and D. For C the admissible u=(h,s cos t,s sin t), h=199/200 and s²=1−h², gives

```text
g = h d_y (1−2 s² sin² t) + s d_x cos t
g ≥ h d_y (1−2s²) − s |d_x| > 0.03045.
```

The strict sign follows by comparing the positive rational term squared with s² d_x². The source also reaches the same p with d=+p/|p| by the collinear construction. The target is therefore PARTIAL, with a specific infeasible direction inside the A/D ideal envelope.

### Bounded meridional map

The export covers r ∈ [0,2.8], z ∈ [−2.8,2.8] at step 0.05 for the nominated (1,1,0.5) geometry. Certificates apply to entire closed cells, using exact rational endpoints. Certified FULL cells fit wholly in the inner ball. Certified NONE cells lie wholly beyond the position shell. PARTIAL cells lie in the reachable shell and outside the full envelope or have a proved missing direction throughout the cell. Every unresolved base cell is refined once to step 0.025. Unresolved subcells remain UNKNOWN.

The stronger PARTIAL certificate chooses d=(−4/5,3/5,0) for the meridional target p=(r,0,z) and rotates both together for other azimuths. With a=b, N=w×d and s²=1−|w|²/(4a²), the constant part of g is N_z/2. The oscillating terms satisfy

```text
g ≥ 3r/10 − a s − (|z|/(2a)+s)s(3r/5+|z|).
```

This follows from u=h ŵ+s v, |v|=1, with v perpendicular to w, and |N|≤3r/5+|z|. A rational upper enclosure for s and rational cell bounds give a strict positive lower bound or leave the cell unresolved. The map records the unknown-cell volume as a rational multiple of π for the swept grid volume. It is an overestimate of uncertified *reachable* volume because boundary cells may contain unreachable points.

Regenerate from repository root after installing the package.

```sh
python -m grashof_workspace.pointing_families.c --map docs/paper/interactive/pointing_lab/families_c_map.js
```

The export is an analytical direct layer, independent of any numerical component trace. No child or sampled direction is used to certify a cell. The fixed-position source has a virtual spherical closure at p and the frozen child has ordered word U-U-U-R with the virtual U first. Any returned child component or partial traced section has its own evidence and cannot by itself establish all-direction coverage. The relevant general constructions are described in the [fixed-position decomposition](FIXED_POSITION_KINEMATIC_DECOMPOSITION.md) and the [planar–spatial parameter bridge](PLANAR_SPATIAL_PARAMETER_BRIDGE.md).
