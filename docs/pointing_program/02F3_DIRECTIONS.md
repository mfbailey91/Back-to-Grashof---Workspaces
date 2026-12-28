# Requested directions under lifted stops

The direction request uses an exact oriented unit ray. A rational vector
specifies a direction through its positive normalization. The signed-square
record stores three signed rational squared components whose absolute values
sum exactly to one. A component with signed square (s) means
(operatorname{sgn}(s)sqrt{|s|}). For example the W5 reversal ray uses
((-9/64,0,55/64)). For a quadratic vector, each component may also be supplied as
\(a+b\sqrt{r}\) with one exact rational radicand. Algebraic unit
normalization is checked before evaluation. Binary64 vectors used to draw
the ray are carried separately.

## Inverse branches and membership

For (w=p-cd), write (h=pmsqrt{w_x^2+w_y^2}), (s=q_2) and
(e=q_3). The sign of (h) chooses one of the two opposite base bearings.
The cosine equation is
[
 cos e=(|w|^2-a^2-b^2)/(2ab).
]
There is one branch for each sign of the corresponding sine when it is
nonzero. The shoulder and forearm phase pairs follow from
[
 e^{is}=rac{(h-iw_z)(a+b e^{-ie})}{|w|^2},qquad
 e^{i(s+e)}=rac{(h-iw_z)(b+a e^{ie})}{|w|^2}.
]
These formulas allow directed algebra without constructing inverse
trigonometric angles. Rotate (d) into one forearm frame to obtain
((ell_x,ell_y,ell_z)). Write (H=sqrt{ell_x^2+ell_y^2}).
For each sign (sigma), the remaining oriented bearing pairs are
[
 (sigmaell_x,sigmaell_y),quad(sigma H,-ell_z).
]
Each pair is tested against the union of **literal** stop components
transformed into source coordinates. A phase with a given bearing is
admitted if at least one of its full-turn lifts lies in a component. For a
positive branch, all five phase votes must hold for the same bearing,
elbow and wrist form. A negative prefix removes all of its descendants.
The proof preserves the branch inventory and the actual failed axis and
bound at each excluded prefix.

The positive case can also certify a closed box of unit rays when the
same branch can be checked throughout. A box touching a possible wrist
pole retains the yaw fibre. At an exact pole the wrist yaw is free.
At an axial wrist center, a finite set of authored yaw locks can be
exhausted. A nonlocked axial yaw or the folded equal-link family at the
origin can retain OPEN if the other bounds do not settle it. On the exact
positive-length outer sphere, triangle equality requires the entire chain
to follow the outward tip ray. The existing independently checked calibrated
alignment proof handles the admitted outward pose. Those geometric
claims do not depend on selecting a pixel on the sphere.

## Readback and scope

The reader reconstructs branch bounds and rechecks both source and
independent FK products without rerunning the numerical inverse generator.
Each visible witness carries its elbow sign, chart site, lifted physical
joint values and the residual of both forward heading evaluations.
The legacy (V) assembly denotes wrist pitch and is kept separately from
the elbow sign. A named closed stop that the ordinary atan2 generator
misses can be realized using its admitted exact phase and the independent
literal joint and FK checks. If no numerical realization exists, the
strict certificate can still settle the ray. A supplemental numerical
probe may expose a tolerance witness in conflict with a strict exclusion.
Such a witness is quarantined and is not presented as a solution.
