# Arm 02 and arm 10 · Independent check of the signed forearm projection

The [reach argument](REACH.md) asks whether a tip can be reached in at least one direction. Here we check the branch choice that allows the analytical positional reach formula to cover arm 02 as well as arm 10 under the calibrated Narrow stops. Neither this test nor the formula establishes full pointing.

For wrist radius $s$, write $u(s)=(s-(a^2-b^2)/s)/(2b)$. This is the forearm unit vector dotted with the radial unit vector. It is increasing when $a\ge b$. Resolve the tip into its projection of length $\rho$ onto the closest yaw plane and perpendicular distance $n$. Define $D=\sqrt{c^2-n^2}$. Both legal elbow assemblies have the same $u(s)$.

1. Prefer $s=\rho+D$ whenever it lies below or at the elbow ceiling $M$. The reach inequality puts this radius above or at $m$. The tool points back along the radial direction within this plane, so its forearm coordinate is $X=-(D/c)u(s)$. In particular $X\ge-\max(0,u(M))$.
2. If $\rho+D>M$, use $s=\rho-D$. The thickness guard guarantees $s>M-2D\ge M-2c\ge m$, and the reach inequality gives $s\le M$. The sign reverses and $X=(D/c)u(s)\ge-\max(0,-u(M-2c))$.

Simultaneous loss of both wrist representations requires $X<-\cos^2(15^\circ)$. The signed calculation therefore needs only $\max(0,u(M),-u(M-2c))<\cos^2(15^\circ)$. The separate shoulder separation bound guarantees a legal shoulder on at least one assembly. The wrist bound works on either assembly and zero tool roll is legal.

| Narrow arm | Earlier absolute margin | Signed margin | Lower bound for the second wrist choice |
|---|---:|---:|---:|
| 02 | −0.00966056 | 0.65566260 | 1.04222051 |
| 10 | 0.20346534 | 0.51091769 | 1.38070929 |

The margin is the wrist threshold minus the adverse projection bound. On arm 02, the large **forward** projection is physically legal. Taking the absolute value discards that fact.

## Finite check against joint stops and forward kinematics

`tests/test_uru_02g3_reach_projection.py` uses a fixed generator seed of 319247 and 300,000 positions per arm, including 10,000 on the vertical axis. For every decisive YES, the test reconstructs the nearest yaw plane using an independently clamped bearing, solves both elbows and both wrist charts, and checks the joint stops and forward tip coordinates. It requires at least one legal solution and a Cartesian residual below $3\times10^{-14}$ in model units for all evaluated branches. Arm 02 must also produce at least one positive $X$ above $\cos^2(15^\circ)$.

| Narrow arm | $\rho+D$ | $\rho-D$ | YES checked | No legal solution found |
|---|---:|---:|---:|---:|
| 02 | 36,217 | 26,208 | 62,425 | 0 |
| 10 | 31,345 | 5,168 | 36,513 | 0 |

The samples challenge the sufficient construction. The analytical lower-distance inequality supplies necessity. A finite test cannot prove completeness or certify a mesh.

```sh
PYTHONPATH=src:scripts python3 -m pytest -p no:cacheprovider -o addopts= -q tests/test_uru_02g3_reach_projection.py
```
