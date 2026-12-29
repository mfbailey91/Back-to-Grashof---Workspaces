# 06K.0 · Grounding and joint-line regrouping

Use the shoulder frame, millimetres, the seven signed KUKA motors and the
closed physical stops from Zacharias B.2 and B.5. The argument concerns this
chain with an inline probe. It makes no global workspace claim.

Let `S`, `E`, and `W` be the shoulder, elbow, and wrist. The positive J3
axis is the upper-link unit vector `e`, and its line contains both
`S` and `E = S + a e`. The positive J5 axis is the forearm unit vector
`f`, with both `E` and `W = E + b f` on its line. J4 pivots at `E`.
The wrist axes J5, J6, and J7 share `W`.

With J1 fixed, the physical grouping is initially U–R–S with `(2,3)`,
`(4)`, and `(5,6,7)`. The point `p = W + c d` and its marked direction
`d` are both invariant under J7. The two task derivatives vanish because
`d × (p−W) = 0` and `d × d = 0`. Choosing J7 = 0 is a legal physical
lift anywhere this reduction applies.

| Grouping | Ordered physical motors at S / E / W |
| --- | --- |
| URU | (2,3) / (4) / (5,6) |
| RUU | (2) / (3,4) / (5,6) |
| UUR | (2,3) / (4,5) / (6) |
| RSR | (2) / (3,4,5) / (6) |

For a signed unit axis `v` through `o`, changing its marker to
`o + tv` leaves the screw moment unchanged. Equivalently the action
`o + R_v(q)(p−o)` stays identical because `R_v(q)v = v`. Moving J3's
marker between `S` and `E`, or J5's between `E` and `W`, changes no
one-motor action. Induction over the unchanged physical order gives the
same finite transform. Adjacent axes in each two-motor group remain
orthogonal since the next local axis is orthogonal to the previous
motor's rotation direction. The RSR elbow axes share a center even
when two carriers coincide. Its three ordered stops continue to apply.

The first Craig transform is `Rz(q1)` alone. Given a rigid base with
rotation `B` and origin `o`, the exact maps from the J1 = 0 suffix are
`p_world = o + B Rz(q1) p_0` and `d_world = B Rz(q1) d_0`. The proof
applies at both literal endpoints ±170° as well as in the interior.
No change of frame authorizes an angle beyond the closed interval.

## Family A negative control

Align the Family A home +X tool axis to KUKA's +Z by the proper
rotation `Ry(−90°)`. With equal links and probe both home outputs agree.
Family A's effective second and third positive axes are parallel.
The corresponding grounded KUKA motors are J3 and J4, with orthogonal
axes. A common rigid transform preserves the absolute axis dot product.

In the aligned home frame the Family A effective second motor has
elbow derivative `(400,0,0)` mm/radian and tip derivative
`(908,0,0)` mm/radian. KUKA J3 rotates about the upper link, so its
elbow derivative is always zero and its home tip derivative is zero.
The imported Family A FK and task Jacobian reproduce the nonzero
column. Reversing a motor sign cannot turn a nonzero column into zero.
At KUKA's positive 90° elbow bend, J3 has tip derivative
`(0,508,0)` and marked-axis derivative `(0,1,0)` per radian, with the
elbow derivative still zero. Thus J3 remains an effective pointing
motor. It cannot be treated as Family A's second motor or eliminated
as terminal roll.

Use `scripts/uru_06k0_grouping.py build --output PATH` and
`verify --output PATH` in separate processes. Six exact rational
assemblies check the line actions and supplement the identities above.
Their independent modified-DH floating residuals are diagnostics.
