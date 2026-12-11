# PA-04 reciprocal development receipt

The four authorized h/2 jobs completed on the two confirmed training controls.
Both direct runs and both assisted runs returned physically. Each final aligned
axis-A winding agreed with its target's frozen reference. The assisted result
for the first target came from direct fallback.

| Target | Direct wall time | Assisted wall time | Assisted disposition |
| --- | ---: | ---: | --- |
| `uru-0.68-0.14-0` | 4.43 s | 8.14 s | Nonzero corrected seed and a returned cycle. No numerical encounter with the nominated anchor. Direct fallback returned A winding −1. |
| `uru-0.98-0.24-0` | 7.43 s | 7.55 s | Nonzero corrected seed, local numerical anchor encounter, and no fallback. Aligned A winding was 0. |

Both directions of the rejected provisional trace on the first target lacked
a local anchor bracket in the saved samples. Its closest saved point had a
distance of 1.36 in the solver's physical-state metric, which is the maximum
of normalized translation, rotation and U-cross rotation. The audit gives
individual terms and checks both rays. For the second target, the accepted
encounter lay in saved segment 74–75. Its localized physical distance to
the nominated state was 6.16e-16. The canonical traversal sign was −1 for
that ray. The zero winding label reflects net angular displacement.

The frozen solver settings and donor selection were used once per method.
Assisted overhead includes donor receipt validation and retrieval, one
correction, candidate tracing, and any fallback. The first case's repeated
continuation explains most of its added cost. The successful transfer on the
second case showed no measured speed benefit. The two counterbalanced pairs
constitute a development smoke comparison.

The run added four charges to the previous 18, with no retries or additional
solver jobs. Producer commit `1a5a816` and frozen run
`2e5fd8d0f910a2913850c9b1fd0da29226701062c3215dda3659a19cbb19b413`
identify the execution. The four receipts, failed candidate evidence and
worker observations are kept at `outputs/parameter_atlas/pa04-20261210/run/`.
The existing [confirmation receipt](PA_03B_CONFIRMED_CONTROLS.md) remains the
three-resolution reference.

The next experiment should test one target-state proximity diagnostic against
these two fixed outcomes before a larger study. Use their retained traces to
check whether a target-aware proposal policy can distinguish the far returned
cycle from the anchor-encountering cycle without choosing by winding label.
No additional execution is allocated here.

The result remains `mechanism_explorer_only`, with
`UNRESOLVED_SOURCE_COMPONENT` and `accepted_for_reconstruction=false`.
