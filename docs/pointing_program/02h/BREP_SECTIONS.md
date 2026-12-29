# Exact sections of the analytical boundary

The section reader uses the admitted B-rep model card and curve supports.
It checks the whole graph with the appropriate primitive or Arm 02 reader.
Section packets bind the exact request, physical identity and canonical graph
bytes, including trims and local parameter curves. A changed graph cannot
be admitted by resealing a section packet.

## Lines

An affine line segment is parameterized on the closed interval [0, 1]. The
reader splits at exact y and z reflection parameters before restricting the
signed Arm 02 carriers. Rational quadratics retain exact tangencies. Rational
quartics use square-free reduction and Sturm counts, with isolated endpoints
included. Directed Bernstein enclosures isolate the remaining coefficients.
Coincident rational parameters share one event. Overlap between nonidentical
root enclosures preserves an unresolved band.

When a line passes through a signed axial pole, the carrier is centered at
the exact rational pole parameter before the common root is factored out.
The remaining roots still undergo isolation. This keeps the fully owned
outer-pole point distinct from nearby torus events. In the clipped sphere,
a line coinciding with the cap plane keeps that cap ownership even when its
intersection is only a tangent point on the common trim circle.

The middle torus is clipped independently in its unsquared meridian. With
\(\rho^2=h^2+(Z-a)^2\), the carrier is
\((\rho-b)^2+d^2=c^2\). Multiplying away its square root gives
\((\rho^2+d^2+b^2-c^2)^2-4b^2\rho^2=0\). A root on the signed trimmed sheet
satisfies \(0\le u\le c\), which makes \(\rho^2=(b-u)^2\) and selects the
inner branch. On the shoulder-height plane, the additional bound \(h\ge0\)
reduces the carrier to the equatorial circle. The interval classification
then tests the unsquared region with independent rational enclosures of the
10-degree trigonometric constants.

The section packet carries each event's active features, support IDs and
left/point/right grades. Its intervals reference event bounds, distinguish
contacts from positive-length spans and preserve endpoint closure. An exact
intersection with an authored B-rep vertex also records that vertex ID.
Reversal maps the physical parameter enclosure [s, t] to [1−t, 1−s] and
exchanges its one-sided grades. The zero-budget control retains [0, 1] as OPEN.

## Plane readback

Every plane has a canonical rational basis, a point origin and a typed
analytic arrangement. The primitive controls include disks and annuli,
clipped disks with an exact cap chord, torus meridian pairs, a horizon
tangency circle, isolated points and empty sections. Arm 02's horizontal
planes use a closed radial interval and an exact azimuth condition in each
radial fiber. The central meridian is the radial shell clipped by the front
half-plane and the two signed rear disks. Signed outer tangent planes retain
a point at the shared pole. Generic oblique arrangements retain the trimmed
carrier restrictions and a bounded loop-assembly hold.

For the horizontal angular bound, let \(D^2=c^2-u^2\) on the middle strip
and \(Z=t_0+(b/a)u\). Arm 02's lower radial guard implies
\((1-b^2/a^2)c<(b/a)t_0\). Thus
\(r^2-Z^2-D^2\) decreases with \(u\) on [0, c], and its minimum is
\((r-t_1)(r+t_1)\). The latter is nonnegative because
\(2a(r-t_1)=(b-c)^2-(r-a)^2\) across the admitted radial shell. The low
plane meets the same bound at its \(u=0\) end. This proves that the
lateral azimuth bound uses a real arcsine throughout the regular section.
At the outer pole the section is dimension zero.

## Frozen control comparison

The archived replay matches active ordered events, overlapping algebraic
enclosures, endpoint ownership, one-sided physical grades and isolated
contacts against the separate 02H.0 evidence. It never uses archived
outcomes to choose intersections. The 348 Arm 02 registrations and 12
review traversals are compared separately. On the inherited rational
near-tangent request, tighter outward trigonometric bounds prove that the
circle quadratic has negative discriminant. This closes the previously
open band while retaining the deliberate zero-budget control. The separate
exact algebraic tangent remains a distinct request.

From the 02H.2 worktree, with the original local inputs and the project
Python, use a fresh output path and reopen its bytes in a second process.

```sh
export PYTHONPATH="$PWD/src" PYTHONDONTWRITEBYTECODE=1
previous="$PROJECT/outputs/uru_02h_0_jqv"
arm="$OUT/results/arm/graph.json"
for action in build verify; do
  python scripts/uru_02h2_archived_sections.py "$action" --graph "$arm" \
    --predecessor "$previous" --output "$OUT/results/sections/archived-lines.json"
done
```
