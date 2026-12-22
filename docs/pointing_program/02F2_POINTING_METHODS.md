# Position, heading and full pointing

A static position receipt verifies whether a single physical configuration reaches the target. The heading check asks whether that same configuration also reaches the requested unit direction. The universal check is a separate statement about every direction at the same target.

For a prescribed direction \(d\), the wrist center is \(w=P-cd\). The shoulder yaw must be one of the two signed bearings of \(w_{xy}\). For the original calibrated elbow domains the radial interval follows from \(\|w\|^2=a^2+b^2+2ab\cos q_3\). A directed enclosure that rejects both signed bearings, or every elbow radius interval, certifies a missing direction. Direction normalization, trig endpoints and square roots are enclosed with rational arithmetic. Closed endpoints remain admissible.

The numerical heading search constructs elbow and shoulder solutions at the wrist center, using both signed bearings and both elbow signs. It rotates the desired direction into the wrist frame and checks both wrist representations. The original stop validator, source FK and separate rotation-product FK check the entire configuration. The example list carries witness IDs and separate errors. Singular cases without a checked construction stay open.

## W at (1, 0, 0)

With \(a=b=1\), \(c=1/4\), Q2, Q4 and Q5 free and Q3 in [80°,140°], every potential wrist radius lies in [3/4,5/4]. Directed endpoint bounds prove that the connected elbow interval spans that entire radius range. To prove that a yaw arc covers the projected wrist disk, test its two inward boundary normals. If their directed lower support at the disk center is at least the disk radius, the entire disk lies within the cone. At ±15° those bounds exceed 1/4, giving strict full coverage.

At ±14° take the tangent direction \(d=(1/4,-\sqrt{15}/4,0)\). Its projected wrist center has bearing \(\arcsin(1/4)\), about 14.4775°. A directed interval test excludes it and its reverse bearing. This certifies a missing direction. For a pointwise request that uses only rationals, \(d=(9/41,-40/41,0)\) also has both bearings excluded. The positive X heading remains feasible; the saved pose checks both forward position and direction under the narrowed profile.

The full coverage YES test is sufficient under free Q2, Q4 and Q5. A failed containment test leaves coverage open unless a missing direction has a separate proof. Section and lattice labels are static position results at exact sampled centers. Heading changes do not invalidate their physical identities.

