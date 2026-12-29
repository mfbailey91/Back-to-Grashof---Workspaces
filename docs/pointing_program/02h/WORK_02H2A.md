# 02H.2A · Reader, incidence scoring and refinement corrections

The corrective branch starts at `445d3962e6aff6b887afd190978e3f362ba0a950`.
Its exact Arm 02 boundary graph and B-rep section reader are inherited.
The 02H.0 section and point reader restoration is a separate provenance commit.

## Section and mesh evidence

The corrected line reader replays the 892 registered cases, 12 review
traversals, two limits, 144 frozen post-seal requests and two saved near-onset
failures. Physical request `e42544080679cbc863184637924ebe5ab3be5a316d295fafe7b9523d5788a298`
is the one changed packet. The older archive uses a different request ID for
the same physical cut. Both IDs are recorded by `uru_02h2a_readers.py`.
The independent B-rep replay preserves its original byte format for the old
archive and compares the corrected archive separately.

A line interval is a membership result. An internal YES–YES boundary
touch contributes incidence while leaving that interval connected. An
isolated point, endpoint touch, crossing and longer coincident segment
each retain their own representation. Decimal OBJ point tokens are exact
for an OBJ readback. A binary64 point records the corresponding binary
coordinate instead. `uru_02h2a_scores.py` emits versioned observations
and explains verdict changes while preserving the historical scores.

The local refinement veto removes every still-invalid incident split and
rechecks the surviving dependency groups before applying them on both
sides. The budget and seed lineage remain in force. Radial orientation
has a separate receipt for the seed, the source, the decoded JS and the
literal OBJ. A negative radial orientation blocks qualification of the
affected chart construction. A positive orientation result leaves any
unverified whole-pair geometry open.

`uru_02h2a_timings.py` reports shared frozen readback memory separately
from fresh construction and readback medians. It leaves unavailable
measurements blank and binds geometry grades to the actual archived
coordinates and authorized audit scopes.

## Handoff to boundary-driven meshing

The exact Arm 02 shell and its admitted trims are ready for 02H.3.
General oblique section loop incidence and the five coupled-profile
claims remain open. The 02H.3 mesh needs an independent geometry audit
in every reported wire scope, including source binary64 and literal
OBJ. Its trim selector consumes the analytical graph and physical
parameters. The independent comparison consumes the frozen challenge
rosters after the mesh inputs have been sealed.
