# 06K.0 source identity and terminal-axis controls

The study uses the KUKA LWR mechanism in the Zacharias dissertation.
The DLR/Justin arm is a separate source control. DLR describes the
LWR III hand as configurable in pitch–pitch and pitch–roll arrangements,
so the platform name alone does not identify the dissertation geometry.
[DLR LWR III](https://www.dlr.de/en/rm/research/robotic-systems/arms/lwr-iii)

## Source reading

The public TUM PDF is 154 pages and has SHA-256
`43dbd9334f6e321680a9a9ccb86a6893234861e1881c925b7947f682fc1417ee`.
PDF pages 139, 140, 141 and 143 correspond to printed pages 129, 130,
131 and 133. The local sprint reference directory retains the original
PDF, the rendered primary pages and the archived DLR page. The replay
verifies the raw bytes of each. [Zacharias dissertation, Appendix B](https://mediatum.ub.tum.de/doc/1004822/1004822.pdf#page=139)

Table B.2 places the ±90 values beneath the heading for the transverse
offset and zeros under the twist heading. This is visible in the printed
page. Interpreting those values in metres contradicts the units and the
drawn geometry. The dimensional reading assigns them to the twists
and sets transverse displacements to zero. Figure B.2 independently
shows consecutive home joint directions `+Z, −Y, +Z, +Y, +Z, −Y, +Z`
and shoulder-centered line anchors at heights
`0, 0, 0, 400, 400, 790, 790` mm. The signs match the Craig modified
product (R_x(\alpha)T_x(a)R_z(q+\theta)T_z(d)). The source table
starts at row zero, which is J1. [Tables B.1–B.2](https://mediatum.ub.tum.de/doc/1004822/1004822.pdf#page=140) · [Figures B.1–B.2](https://mediatum.ub.tum.de/doc/1004822/1004822.pdf#page=141)

The inline B.5 TCP adds 118 mm along terminal +Z and preserves the
terminal orientation. The home TCP is `(0, 0, 908)` mm with identity
orientation. The 118 mm value comes from the TCP equation. Figure B.2
locates the robot's joint frames and its 400 mm and 390 mm spans.
[Equation B.5](https://mediatum.ub.tum.de/doc/1004822/1004822.pdf#page=143)

## DLR axis and stop ambiguity

Applying the same dimensional reading to B.1 gives J6 travel
`[−45°, 80°]` and J7 `[−45°, 135°]`. The corresponding KUKA
intervals are `[−130°, 130°]` and `[−170°, 170°]`. B.4 adds a
terminal-frame twist and fixed rotation together with its 118 mm
translation. Figure B.1 and the text accompanying B.4–B.5 provide
separate checks on the resulting home axes and TCP.
[Table B.1](https://mediatum.ub.tum.de/doc/1004822/1004822.pdf#page=140) · [Figure B.1](https://mediatum.ub.tum.de/doc/1004822/1004822.pdf#page=141) · [Equations B.4–B.5](https://mediatum.ub.tum.de/doc/1004822/1004822.pdf#page=143)

| DLR reading | J7 twist and fixed rotation | J7 home axis | Home TCP and orientation |
| --- | --- | --- | --- |
| Printed signs with dimensionally corrected columns | −90°, +90° | −Y | `(0, 0, 672)` mm, diag`(1, −1, −1)` |
| Figure-assisted terminal frame with the same B.4 TCP | +90°, −90° | +Y | `(0, 0, 908)` mm, identity |

The printed J7 values produce local Y down and Z left. Figure B.1
shows local X into the page, Y up and Z right. The figure-assisted
pair of signed angles reproduces that complete frame and the
dissertation's stated shared TCP. Changing the twist alone leaves
the home tip at 672 mm. Changing only the B.4 TCP twist can recover
the common home frame while keeping the disagreeing J7 axis.

The alternative axes reverse the sense of this motor's coordinate.
A sign relabeling alone would carry the asymmetric interval to
`[−135°, 45°]`. Both retained source interpretations preserve the
published interval as written. An authoritative signed axis and
travel specification is needed to decide the physical DLR branch.

The exact quarter-turn replay differentiates the point and marked
direction using the terminal joint axis. Both DLR interpretations
have J7 tip derivative `(118, 0, 0)` mm/rad and direction derivative
`(1, 0, 0)` per radian at home. The independently reconstructed
KUKA control has both derivatives zero. Agreement of one pose is
insufficient to transfer the terminal reduction.

## Local replay

From the dedicated source checkout with project Python, run the following
against the preserved 06K.0 experiment directory.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1
python scripts/pointing_06k0_dlr.py verify \
  --references "$RUN/references" --output "$RUN/results/dlr-identity.json"
python -m pytest -p no:cacheprovider -o addopts= -q tests/test_pointing_06k0_dlr.py
```

The exact DLR replay evaluates quarter-turn controls on the source
readings. Wider KUKA kinematic validation has separate records.
