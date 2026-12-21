"""Versioned domain envelope shared by the two independent geometry calculations."""
from fractions import Fraction as Q

METHOD="signed-narrow-domain.v1"
POLICY={"arithmetic":"rational-outward-64","decision":"closed-guards-strict-veto","diagnostic_pad":str(Q(1,2**50))}
WEDGE="signed-yaw"
INNER="inner-elbow"
OUTER="outer-elbow"
CORRECTION="outward-wrist"
GUARDS=(WEDGE,INNER,OUTER)
LEMMA="simultaneous-wrist-and-positive-shoulder-v1"
