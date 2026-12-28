# Work 02G.5 analytical sections

The analytical layer decides full pointing for the admitted Typical90
mechanism. Positional reach and selected tool direction have separate
readbacks. The primitive calculations use exact lengths, all six literal
stop intervals, the calibrated axis and flange convention and ordered
rational line endpoints in shoulder XYZ. A nonempty full-pointing shell
requires the underlying radial and azimuth guards to close.

## Primitive boundaries

Set $C=\cos 10^\circ$, $S=\sin 10^\circ$, $Y=|y|$, $Z=|z|$,
$h=-Cx+SY$, $d=Sx+CY$, $\rho^2=h^2+(Z-a)^2$, and
$u=(b^2+c^2-\rho^2-d^2)/(2b)$.

| Region | Clipping conditions in the radial shell | Closed full-pointing test |
| --- | --- | --- |
| Forward | $h\le 0$ | Covered |
| Rear cap | $h\ge 0,\ d\le 0$ | $x^2+y^2+(Z-a)^2\le(b-c)^2$ |
| Upper lateral | $h,d\ge 0,\ u\ge c$ | Covered |
| Middle lateral | $h,d\ge 0,\ 0\le u\le c$ | $d^2+u^2\ge c^2$ |
| Low lateral | $h,d\ge 0,\ u\le 0$ | $d\ge c$ |

The shell has inner radius
$\sqrt{a^2+b^2-\sqrt{2}ab}+c$ and outer radius $a+b-c$.
The middle-lateral residual $F=d^2+u^2-c^2$ has the form

$$
4b^2F=( (\rho-b)^2+d^2-c^2 )( (\rho+b)^2+d^2-c^2 ).
$$

The second factor is strictly positive for admitted $b>c>0$.
Use $\rho=b-c\cos\psi$, $d=c\sin\psi$, $h=\rho\cos\phi$ and
$Z=a+\rho\sin\phi$ with $0\le\psi\le\pi/2$. The shell, $h\ge0$,
$Z\ge0$ and $Y=Sh+Cd\ge0$ clip $\phi$ to the physical region.
The rear join is $d=0,u=c$. The low-lateral join is $d=c,u=0$.
Signs of $y,z$ reflect each admitted chart, with shared zero coordinates.

Along $Z=a$ the circular factor is
$(X-bC)^2+(Y-bS)^2-c^2$ for $X=-x$. Substitution of $X_*=bC-c$
reduces it to $(Y-bS)^2$, which vanishes at a single point inside a
connected feasible segment. For $X=X_*+\Delta$ with both roots on
the middle chart, the open excluded width is
$2\sqrt{2c\Delta-\Delta^2}$. Once $X>(b-c)C$, the lower circle
root can leave the chart, and the rear sphere sets the exit.
The two off-plane tests near $Z=a$ verify separate sphere and
clipped-torus roots.

## Directed readback

The writer expands the simultaneous middle constraint in $u$ and $d$.
The reader reconstructs the primitive root roster by signed orthant,
using the sphere and planes and the alternative meridian expansion
$(\rho^2+d^2+b^2-c^2)^2-4b^2\rho^2$. The equatorial reader can
separate the active quadratic. On the signed guard the other factor is
positive. Both routes use interval arithmetic and Bernstein subdivision
for directed root isolation. The readback uses the unsquared meridian
clearance to classify cells, independently reconstructs the stratum count
and checks enough information to bind each advertised enclosure to its
physical crossing. It verifies closed request endpoints, strict interval
width, negative intervening cells and dimension-zero singleton contacts.
Coincident or unseparated events can remain PARTIAL.

At $x=-0.99,z=1.6$, the exact gap is a loss of universal pointing.
The supplied $(99,-15,0)$ ray is excluded at $y=0.15$, within the
gap. At the rational center of the independently enclosed gap, that ray
has a legal configuration. At this center, the exact $+X$ ray is
excluded and the exact $-X$ ray gives a positional witness, with
independent FK for admitted poses. The observations and branch
checks appear in geometry.json.

## Evidence and replay

The prior reader matched 64 of 96 equatorial requests, left 16
unresolved and failed to reopen 16. It failed to reopen 32 of 36
separately typed fresh seam packets. The new stage reopens 396
registered cuts, 180 frozen holdouts, four exact rear contacts, 180
fresh oblique cuts, 36 fresh seam cuts and 96 equatorial controls.
The geometry record holds the exact contact derivation, signed
parameter and offset samples, off-plane and clipping controls and
independent direction and position witnesses.

The stage takes explicit 02G.2, 02G.3, 02G.4 and 02G.5 binding roots.
Its inputs.json binds expected experimental brackets and probes for
comparison. Candidate production uses only the packet's physical inputs
and endpoints. Read back boundary-cuts.jsonl and geometry.json with
the stage verifier. With the source roots present, the same replay
also binds every request to its original registration.

    PYTHONPATH=src:scripts PYTHONDONTWRITEBYTECODE=1 \
      python -m pytest -p no:cacheprovider -o addopts= -q tests/test_uru_02g5_boundary.py

These section results establish the listed physical cuts. The
triangulated wire measurements and any global topology or mesh
qualification have separate dispositions.
