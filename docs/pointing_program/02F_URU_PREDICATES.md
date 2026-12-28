# 02F · Independent position predicates

Each rule receives one geometry and calibrated stop profile. Symbolic source degrees are supplied separately when the request authorizes them. Otherwise the actual binary64 literal radians and calibration scalars are reduced as rational numbers. Trigonometric endpoint enclosures use rational π bounds, alternating Taylor tails and an outward fixed rational grid. Both signs of a stationary bearing are considered, using oriented endpoint tests. A failed enclosure returns an abstention. A numerical witness must independently pass the common physical profile and both FK routes.

## A · Yaw and elbow

Let (t) be squared proximal diagonal, (k=\rho^2-c^2), and (g^2=H^2+z^2). Projection of the shoulder-to-wrist vector onto the target requires ((t+k)^2\le4tg^2), including the degenerate (t=0). For every component pair, an outward H range and elbow cosine range give a larger admissible rectangle. The minimum of the quadratic over the t range is obtained by clamping (2g^2_{\max}-k); positivity eliminates the whole component pair while leaving the other stops relaxed.

## B · Distance between the wrist center and pin

The distance residual is affine in H. Its extreme over the outer yaw interval can be bounded by evaluating the two H endpoints. At each such endpoint, fix a shoulder or elbow endpoint and bound a linear sine/cosine combination over the other angle interval. Include the (e=0,\pi) strata. At stationary points off these strata, the planar Jacobian determinant (ab\sin e) is nonzero, so the residual gradient vanishes only at ordinary planar IK where the wrist coincides with the projected pin. Its residual is then (r^2-H^2-c^2). A conservative proximal radius check admits any possible interior stationary value. All candidates therefore enclose the full extrema, including constant and collapsed components. This is an outer range and does not use a numerical extremum as an exclusion.

For a positive construction, choose literal yaw endpoints or stationary bearings and physical shoulder/elbow candidates. Connect two bracketing states within their own connected product along three coordinate segments. A scalar sinusoid is bisected on the first bracketing segment. Recover both wrist forms and replay a common five-angle state. Components are handled separately.

## C · Base and wrist sectors

For each component triple bound the yaw-required signed lateral coordinate and the wrist's signed lateral image before considering the ellipse. A disjoint signed strip is decisive even when their squares coincide. An outward rectangle of the clipped wrist sector supplies a second conservative exclusion using ( (bX-C)^2+a^2J^2 ). For any candidate that survives these tests, exact geometry permits reconstructing both signed (H) and (T) branches with free shoulder and elbow. Positive candidates include the ellipse center, horizontal-boundary minimizers, edge endpoints, and the stationary points on each clipped radial line and circle, retaining both positive and negative radial representations. This candidate path seeks checked poses. A floating-point minimum without a strict enclosing proof leaves the sector open.

## D · Reductions and complete box receipts

A zero pitch lock leaves the signed distal longitudinal length (b+c\cos h). The feasibility discriminant factors into a quadratic in (\cos h) whose zeros follow from the two affine planar triangle contacts. Within each accepted piece, minimum lateral demand occurs at the endpoint of largest absolute cosine. The witness uses the exact factored discriminant before atan2, preserving the near-extension state on historical row 1587. A named ±90° pitch lock yields an effective distal length (\sqrt{b^2+c^2}) and a free wrist yaw. The symmetric wrist-pitch and coupled elbow/pitch tests use strict outer polynomial bounds and retain every leaf of a completed rejection.

The integer shoulder box variant reuses the known half-angle Bernstein formula, but has an independent gate for its first-three-joint enclosure. Wider or free wrists cannot invalidate a strict distance proof. For wrist leaves require (X<0), (J^2<X^2\tan^2(180^\circ-\beta_h)) for the positive wrist representation to fail, and (X^2+J^2>c^2\cos^2(180^\circ-\beta_v)) for the negative one to fail. The ±166° yaw and ±165° pitch case uses separate outward bounds for 14° and 15°. Every leaf records its path, rule, root enclosure and exact constants. The checker rebuilds the complete ledger from bare inputs before accepting a rejection.

These rules preserve the archived near-contact difference on mixed row 5575. Literal binary64 inputs place it just inside the ideal shell and admit a verified pose. Interpreting the displayed decimal digits as authored exact decimals puts the pin outside. The archive's generating provenance is needed to reconcile its original exclusion.

## Zero terminal · Isolated first-blind follow-up

For c=0, lateral closure requires J=0. A nonaxis pin therefore permits exactly two oriented base bearings with H=±r. The base is free on the axis. The proximal triangle gives exact elbow cosine ((\rho^2-a^2-b^2)/(2ab)), including coalesced folds. For each signed elbow use the conjugate product ((H-iz)(a+b\cos e-i b\sin e)) as the shoulder direction. At the fully collapsed origin, a=b and the shoulder is free. Both wrist coordinates are free for all of these positional cases.

Source-stop comparisons use outward radical and endpoint direction enclosures. For a closed arc of width at most π, the two oriented cross products have nonnegative sign exactly when the direction is admitted. Split larger arcs and evaluate disconnected components separately. For a lock require a zero cross product and positive dot product. An unresolved equality retains OPEN status. An exclusion checks every signed bearing and elbow combination; a witness additionally replays the actual lifted calibrated angles. The archived first blind bank is kept intact and the repaired solver requires a new independent bank.
