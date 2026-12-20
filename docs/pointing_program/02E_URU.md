# Work 02E · Joint-limited URU workspace section

This experiment follows Family A with physical axes Z–Y–Y–Z–Y and tool +X. It keeps the tip fixed in base XYZ with direction free for position. The model uses common length units and closed physical actuator intervals. The 02E entry is optional from the Pointing Lab. The 02C path remains the production default.

## Position at one pin

At each base yaw and shoulder pitch, rotate the pin into the shoulder plane. Planar closure and the link lengths determine the terminal components. The radicand gives two signed transverse terminal components. For each sign the wrist has two signed representations. The same reconstructed five-angle pose must pass every calibrated physical stop. The solver records literal lifted angles and their whole-turn ranges.

The implicit relation includes folds, a free elbow at distal collapse, wrist poles, and both free wrist coordinates when the terminal length is zero. At fixed yaw the endpoint and contact equations cut the pitch circle by lines. Isolated events, event neighborhoods and open arcs stay separate. Between yaw samples the decomposition retains open slabs.

A literal witness gives position YES under both forward calculations. A rejection requires proof over the complete permitted domain. A finite search can leave an OPEN remainder. The optional five-stop bound is inherited, and the independent rotated exclusion uses the restricted yaw and elbow signs. See [the chart derivation](02E_URU_CHART.md).

## Physical workspace

Arm 09 uses the plane through horizontal bearing (−3/5, −4/5), with cylindrical radius in [0,3] and height in [−3,3]. The unrestricted shell reaches these heights. With the first three stops, the wrist center stays too far from the entire certified gap for the terminal link to span. Both sides survive the five-stop profile. The upper comparison uses the alternate wrist near the shoulder stop.

Each inner tile fixes a yaw, pitch and signed assembly and encloses the derived distal angles for the entire tile. Spatial exclusion uses outward interval arithmetic. Every other tile stays open. The integer partition, plane transform and certificates allow independent reconstruction. The scorer checks shared edges, coverage, gap intersections and individual probes. See [the section derivation](02E_URU_SECTION.md).

The Lab draws the selected limited pose after browser stop and dual forward checks. At an excluded or unresolved point the limited model and its heading clear. The ideal ghost retains the same pin. The existing inverse checks requested heading on the same request. Full pointing and selected-start motion have separate decisions.

## Evidence boundaries

The rotated bank has separate chart-only and bound-assisted results. Preserve a literal position witness when the rounded requested heading has unresolved inverse identity. At a literal yaw stop the independently rounded direction can cross a numerical heading boundary. The separate diagnostic repeats a same-pin solve inside the stop and preserves the original direction receipts.

A sampled chart supports inspection of the mathematical relation. The eight phase exports test a meridian and retain open spatial bands. The evidence leaves whole-workspace topology, volume and transfer to other profiles outside scope.
