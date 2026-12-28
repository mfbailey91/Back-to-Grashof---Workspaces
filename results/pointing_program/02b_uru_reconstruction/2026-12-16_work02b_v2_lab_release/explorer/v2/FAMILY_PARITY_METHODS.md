# Family parity methods

The physical source and archived numerical children are the controls defined in
the original [family guide](FAMILIES.md). The additional views below reuse those
models. A is the reference route. B, C, D, F and G use the same control layout
with architecture-specific evidence.

## Rendering and normalized sections

The articulated renderer constructs each bearing from its home role and actual
instantaneous world axis. A bearing rotates about that line and connects to the
actual physical group in the source transform. Axes can be displayed through the
housings. Solid parts are illustrative and carry no collision or fabrication
claim. The parallel-link skeleton and four decomposition scenes share the pose,
axes and camera. A closure scene can display a source representative at the
current section. It labels a *saved child state* only after checking its fixed
target, selected λ, and measured β.

The order `(a,b,c,ρ)` yields a four-radius glyph and a geometric assemblability
envelope. Let their sum be `s`. The viewer uses the same three affine coordinates
of the normalized tuple as the original atlas. A horizontal plane fixes its third
coordinate C. The trajectory plane contains the fixed-arm line and the contrast
origin. In B, C, F and G, varying ρ varies both $r$ and $z$ at the active signed
inclination. That inclination remains a physical query input. Identical glyphs
can have different behavior at different inclinations. Color on these two cuts
samples the family predicate, and the marker status comes from a separate direct
evaluation. D uses the existing exact radial condition at every inclination.
The change-point overlay marks ordered length equalities.

## Direction sections

Use $d(\beta)=(\sin\beta\cos\lambda,\sin\beta\sin\lambda,\cos\beta)$.
The face-on circle, strip and projected arcs share a direction-set calculation.
Moving β changes the direction with the same target and physical dimensions.
Tool roll and the combined numerical component image have separate scope.

### B and F · Finite quartic section

With $w=p-cd$, $R=\operatorname{hypot}(w_x,w_y)$, and
$F=\|w\|^2+a^2-b^2$, the two shoulder-circle distance inequalities are
equivalent to $F^2\leq4a^2 R^2$. Writing $H=p_x\cos\lambda+p_y\sin\lambda$
gives $R^2=p_x^2+p_y^2-2cH\sin\beta+c^2\sin^2\beta$ and
$F=\|p\|^2+c^2+a^2-b^2-2c(p_z\cos\beta+H\sin\beta)$.
Their difference has degree at most two in trigonometric harmonics. Two bounded
tangent-half-angle charts turn it into quartic polynomials. Derivative
partitions isolate crossings and possible tangencies. Candidate crossings are
refined against the original unsquared feasibility clearance. Contacts and
singleton directions have separate markers. If the expanded polynomial is
too poorly conditioned, the viewer uses guarded angular cells instead.
The original clearance has Lipschitz constant at most $c$ in β, since the
wrist moves at rate at most $c$ and the near/far distance functions are
1-Lipschitz. The displayed lower and upper arc lengths account for uncertain
cells. F's source inverse solves the same set with its own spherical
intermediate and terminal hinge rotations.

### C · Exact meridians and conservative angular cells

In a plane containing the target and world vertical, the wrist and terminal
direction are in that plane. If the wrist shell inequality holds, choose an
upper-arm triangle solution in the same plane. The cross product normal is
perpendicular to both the vertical and upper-arm direction, so C's compatibility
condition holds. Vertical and parallel directions use the source model's
degenerate constructions. Such a section has exact radial-shell intervals.
The `Plane through target` control constructs that known meridian. A proven
whole-sphere or empty query can also decide the section.

For a generic plane, let $u(t)=h\hat w+\sqrt{1-h^2}(e_1\cos t+e_2\sin t)$
be the upper-arm circle of admissible triangle solutions. Use the scalar
$g=N_z-a(u\times d)_z-u_z(u\cdot N)$ with $N=p\times d$ and a fixed
nonparallel reference axis to build the circle basis at each cell. At the
midpoint of a β cell of half-width $\eta$, $\|\Delta d\|\leq\eta$ and
$\|\Delta w\|\leq c\eta$. The implementation bounds the changes in wrist
radius, normalized wrist direction, triangle latitude $h$, and circle basis.
These give a bound $\delta_u$ on the displacement of the same $t$ representative.
Consequently $|\Delta g|\leq(2\|p\|+a)(\eta+\delta_u)$. Opposite guarded
signs at two fixed $t$ values prove feasibility throughout the β cell.
To exclude the entire $t$ circle, test a common sign and subtract its
within-circle Lipschitz allowance, using
$|\partial_t g|\leq\sqrt{1-h^2}(a+2\|N\|)$ at the midpoint. An entirely
out-of-shell β cell is also impossible. Singular or indecisive cells stay
unresolved. These are conservative geometric bounds with a floating guard
in normalized units. They do not rely on interpolation of sampled poses.
Each starting 5° interval is refined at most twice. The separately drawn 144
direct samples add direction-level information and have no arc-length weight.

### D · Closed radial intervals

D's spherical shoulder gives the same wrist shell as A by a different source
construction. Its fixed-λ direction set therefore uses the exact radial-shell
interval evaluator. The arm shown for every accepted direction is always D's
own forward-checked source pose.

### G · Equality section and wrist roll

G uses the same two-circle frames for display and solves the wrist distance
as an equality in the direction section. Contact directions can be isolated.
At an exceptional full meridian the section is a whole circle, while the
sphere can still be partial. A regular saved roll and the separate analytical
roll keep β fixed to within their respective numerical and exact contracts.
See the [G derivation](../../../theory/POINTING_FAMILY_G.md) and the
[measured comparison](../../../../results/pointing_families_six/leaves/section_comparisons.json).

## Workspaces, playback, and export

The [mesh notes](workspace_atlas/FAMILY_MESHES.md) give implementation details
and reproduction for the family galleries. The analytical layer uses D's closed radial
surfaces, B/F's display extraction from their direct meridional predicate,
C's certified and necessary bounds, or G's exact full-pointing strata with
a display extraction of its ordinary position set. A separate Cartesian
grid builds the sampled mesh. G's full point and full surface stay
lower-dimensional in sampled display mode. Both physical-arm overlay toggles use the transparent
analytical or bounded layer. The overlay never changes the request or chooses
the arm configuration.

A requested pose has a directly checked position and direction. For a limited
target the reference option searches for a verified feasible heading at the same
position. For a provably unreachable target it projects onto a reachable
position envelope and checks a reference pose there. The latter has distinct
requested and measured position readouts. If the check fails, the viewport keeps
the requested marker and omits the pose. Neither fallback makes a global claim
about nearest orientation.

Saved animations select only recorded samples at the measured target and λ.
Other animations change the query, or run a documented isolated one-revolute FK
motion. Morphing lengths holds the Cartesian target fixed. The 3D target
animation holds the requested direction fixed and varies all three spherical
target coordinates. Diagram and orbit animation output is direct display
evidence, separate from the prior six measured continuation jobs.
