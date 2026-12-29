# 06K.0 · KUKA LWR source admission

The scoped model uses the static rigid KUKA chain of Zacharias Table
B.2, Figure B.2 and Equation B.5. The printed table's two left columns
put the degree-sized entries under the transverse-length label.
The frame drawing and millimetre link extents resolve those entries
as Craig twists, with zero transverse offsets. Home axes in base
coordinates are `+Z, −Y, +Z, +Y, +Z, −Y, +Z`. The upper and lower
axial links are 400 and 390 mm. The nominal tool adds 118 mm along
the final +Z. The resulting home TCP is `(0, 0, 908)` mm and its
rotation is identity. [Zacharias dissertation, Appendix B](https://mediatum.ub.tum.de/doc/1004822/1004822.pdf#page=140)

## Physical and numerical scope

The ordered signed stop intervals use literal degrees with motion
on closed bounds. Tool offsets 0, 40, 60, 61 and 118 mm have separate
identities. Coordinates are referred to the shoulder without a
pedestal. The two forward implementations use the corrected Craig
table and independently read screw lines respectively.

The marked direction and TCP stay fixed when J7 changes because the
inline tool axis is parallel to the rotation line and the TCP lies on
that line. This identity holds for every preceding configuration.
A lateral shift places the TCP off that line. A separately tilted
direction changes with J7 while the inline TCP stays on its line.
These two controls isolate position and direction. A single 340-degree
J7 interval covers every legal pointing pose for its upstream
configuration. In that same fixed upstream configuration, it covers a
340-degree roll arc.

J1 is a rigid rotation about the shoulder axis. Fixed nonzero J1 is
handled by rotating the queried tip and direction into the grounded
frame. Endpoints retain their signed physical identities.

The DLR/Justin source remains a separate case. The publisher describes
both pitch-pitch and pitch-roll wrist forms, and the dissertation's
terminal frame is different under the printed and figure-assisted
interpretations. Its source interpretation stays held pending a
physical frame reconciliation. [DLR LWR III platform](https://www.dlr.de/en/rm/research/robotic-systems/arms/lwr-iii)

The next stage may ground J1 on the admitted KUKA source card. A
source-admission result carries no claim about sampled or universal
workspace coverage.
