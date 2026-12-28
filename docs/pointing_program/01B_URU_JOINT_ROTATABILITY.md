# Ideal URU joint rotatability

The study pins the tip of the ordered Family A chain while allowing arbitrary tool directions. Joint axes are Z–Y–Y–Z–Y and the tool axis is local +X. Positive pitch sends +X toward −Z. Each joint image is the set of angles reached anywhere in the fixed-position configuration set. A connected component's image and a closed path's winding describe additional properties.

## Reach, tool and elbow

Write $I=[|a-b|,a+b]$ and $J=[|\rho-c|,\rho+c]$, where $\rho=\|p\|$. The first two links realize every diagonal in $I$, and the terminal link at the pinned tip realizes every diagonal in $J$. Overlap decides reach. Full tool pointing requires $J\subseteq I$ and full elbow coverage requires $I\subseteq J$. The ordered design signs are $u\ge0,\ vw\le0$ for tool and their reverse for elbow. Exact squared-radius comparisons preserve a simultaneous equality and violation.

The cosine law $R^2=a^2+b^2+2ab\cos q_3$ maps the overlap to both elbow branches. At W's horizontal target $(1.5,0,0)$ the cosine lies in $[-0.21875,0.53125]$. The two elbow arcs coexist with full tool pointing. A13 has coincident diagonal intervals and A14 has an inner equality alongside an outer violation.

## Shoulder geometry

For a frozen yaw, the projected terminal and ground lengths are $\ell=\sqrt{c^2-J_y^2}$ and $g=\sqrt{\rho^2-J_y^2}$, where $J_y$ is the signed lateral target offset. The proximal plane closes exactly when $[|g-\ell|,g+\ell]$ intersects $I$. Increasing $|J_y|$ decreases the upper endpoint. The lower endpoint is $|\rho^2-c^2|/(g+\ell)$ when the denominator is positive. It increases or stays fixed. The sum threshold yields two translated yaw cones or a full circle. Zero lengths and coincident circles are handled explicitly. At fixed yaw and elbow the shoulder-plane intersections give both arm branches. A terminal direction lifts to two signed wrist representations away from a pole.

For fixed shoulder pitch $s$, the distance from the wrist to the tip is the continuous image of the connected yaw–absolute-forearm torus. For fixed absolute forearm angle, the squared distance is affine in the cosine of relative yaw. Its extrema reduce to the two aligned yaw circles, with near and far distances $|D_\pm-b|$ and $D_\pm+b$. Root events occur at $D_\pm=|b-c|$ and $D_\pm=b+c$. An intermediate contact can require the off-plane yaw exhibited by A04.

The compact pitch condition first eliminates common-side failures with $Z+\delta\le k$, where $Z=|z|$, $\delta=|b^2+c^2-\rho^2-a^2|/(2a)$ and $k=bc/a$. This is necessary because the horizontal split vanishes at vertical shoulder pitch. For $b>c$, opposite-side failures additionally require

$$\max_{0\le t\le1}\left(r\sqrt{1-t^2}-|Zt-\delta|\right)\le k.$$

The maximum is at an endpoint, the cusp, or the stationary point below the cusp. The corresponding squared comparisons use exact inputs. With links $(1,2,0.5)$ and target $(1.8,0,0)$, the first condition passes. At zero pitch, aligned distances $0.8$ and $2.8$ straddle the forbidden sides of $[1.5,2.5]$ and pitch is excluded.

A05 gives a different obstruction. Links $(1,1.5,0.8)$ and target $(2,0,0)$ permit every pitch over two yaw strips separated by $|2\sin q_1|\le0.8$. One strip excludes pitch zero and the other excludes $\pi$ by $5+2\sqrt{3.36}>2.3^2$. A connected assembly stays in one strip, so none covers the whole shoulder-pitch circle.

## Coupled wrist geometry

The forearm-frame terminal coordinates are $(X,Y,Z_w)=c(\cos q_4\cos q_5,\sin q_4\cos q_5,-\sin q_5)$. The disk supplies the signed heights and $|Y|\le r$ supplies a compatible yaw. In that yaw plane $h=\sqrt{(b+X)^2+Z_w^2}$ and $g=\sqrt{\rho^2-Y^2}$. Squaring the triangle inequalities gives $(g^2-a^2-h^2)^2\le4a^2h^2$, which expands to $(bX-B_0)^2+a^2Y^2\le a^2\rho^2$ for $B_0=(\rho^2+a^2-b^2-c^2)/2$. Conversely, solve the triangle and subtract the phase of $(b+X)-iZ_w$ from its elbow. If $h$ or $g$ vanishes, the corresponding free joint is explicit.

The signed wrist region is the convex intersection of disk, strip and ellipse. Wrist yaw projects it onto signed diameters since either sign of $\cos q_5$ can occur. Full yaw requires the origin. Testing the vertical diameter gives necessity by symmetry in $Y$. Wrist pitch maps the full closed radial range, obtained by convexity. On each branch, the favorable sign of $X$ weakly improves the ellipse term. Exact rational and quadratic-radical comparisons give its extrema from endpoints, intersections of the quadratic bounds, and their stationary points. Direct coupled membership retains both signs. A08 admits only $(0,0)$ and $(\pi,\pi)$ despite both marginal wrist images containing both values.

## Continuous motion and its limits

| Joint | Positive construction | Open strata |
|---|---|---|
| Shoulder yaw | In T1 the wrist center is stationary and the forearm-frame terminal X stays positive as yaw winds. Any axial tip stays fixed under global yaw. | General off-axis full-yaw components. |
| Shoulder pitch | In T2 a noncollinear distal triangle follows the shoulder through one turn, with the elbow winding oppositely. | Other full-pitch components, apart from obstructions such as A05. |
| Elbow | A meridian loop fixes the triangle sign away from tangency. The complex sum $a+b e^{iq_3}$ has degree 0 for $a>b$ and degree 1 for $b>a$. The terminal vector stays in a closed half-plane relative to the target. At equal proximal lengths the zero diagonal permits a shoulder dwell with wrist pitch compensating. | Regular-only traversal at folds and collinear equalities. |
| Wrist yaw | At a pole, yaw winds while tool direction stays fixed and the frame rotates. A small disk within the strict ellipse interior and nonzero strip gives a regular nonpolar turn. T4 is an explicit nonpolar example. | Other nonpolar branch structure and singular approaches. |
| Wrist pitch | A rim-to-origin segment supplies all $c|\cos q_5|$. Opposite yaw half-turns at the two poles keep the direction fixed during those dwells. The two proximal halves retrace one another. If the effective distal vector vanishes, its free elbow circle joins the limits during an extra dwell. At zero projected ground the fixed triangle formulas have common limits. T5 is an explicit regular turn without a dwell. | Regular-only and dwell-free traversal for arbitrary branches. |

The five T paths are regular over their control geometries. In T2, T3 and T5 the meridional columns are independent by strict triangle closure, with world yaw supplying a transverse column. T4 has a strictly positive projected ground and a noncollinear effective triangle. In T1 the two planar columns have determinant proportional to $2(-0.48)-0.36H$ where $|H|\le0.2$. Wrist yaw supplies a transverse column proportional to the positive terminal X. Position rank, chart events, direction motion and full-frame motion have separate records.

The numerical replays at 360, 720 and 1,440 steps test the analytic lifts. The displayed design sections are finite samples at signed elevations. They do not establish claims between samples. A complete torus cover, including overlapping patches and free-angle strata, is still needed for general negative winding results. This representation supports further component work. A later joint-limit study would need lifted intervals and independent checks at contact, overlap and branch changes.

The exact target with links `(1,3,4)` at `(4−10⁻⁴⁰,0,0)` excludes the wrist pair `(π/2,π/2)`. Its wrist-yaw gap is too narrow for binary64 angular endpoints, so the atlas reports an open display there. Recovering its visible gap requires higher-precision endpoint enclosures. In separate near-fold and wrist-pole challenges the reconstructed poses remain pinned while some rounded source coordinates cannot be matched joint by joint.
