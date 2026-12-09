# SF4 results index

The current program status is `PARTIAL_WITH_BLOCKERS`. Continuation resolved 12 of 12 pilot cases across all six families. The global pilot certified 24 empty controls. Full-domain certification of regular specimens and verification of their connected components are still open. All 384 held-out geometries remain frozen and untested.

| Result | What it contains |
| --- | --- |
| [Family status](family_status.json) | Six-family and twelve-axis status, denominators, acceptance gates, and open obligations |
| [Equation audit](equation_audit.json) | All-six fast closure and independent body-equation checks |
| [Continuation pilot](continuation_pilot.json) · [Recovery](continuation_recovery.json) | Return evidence, reversal and reseed checks, step refinement, and S-chart recovery |
| [Global accounting pilot](global_pilot.json) · [Recovery](global_recovery.json) | Empty-domain certificates, unresolved regular domains, and checkpoint commands |
| [Two-axis behavior pilot](behavior_pilot.json) | Numerical A/B behavior from the same traces, with evidence scope and unknowns |
| [Analytical report](analytical_report.json) | Defining equations, length-only counterexamples, and open proof obligations |
| [Baseline validation](baseline.json) · [Protected evidence manifest](protected_manifest.json) | Starting test results and historical evidence checks |

## Motion gallery

Ground-fixed animations show one pilot specimen per family. Frame provenance and file hashes are in the continuation report.

[UUUR](figures/sf4_uuur_pilot_motion.gif) · [UURU](figures/sf4_uuru_pilot_motion.gif) · [URUU](figures/sf4_uruu_pilot_motion.gif) · [USRR](figures/sf4_usrr_pilot_motion.gif) · [URSR](figures/sf4_ursr_pilot_motion.gif) · [URRS](figures/sf4_urrs_pilot_motion.gif)

## Reproduction

- [Run log and reproduction commands](../../../docs/methods/SF4_RUN_LOG.md)
- [Frozen held-out corpus manifest](../../../configs/sf4/corpus_v1/heldout_manifest.json)
- [Execution plan](../../../docs/methods/SPATIAL_FOURBAR_FAMILY_SOLVER_EXECUTION.md) · [Work queue](../../../docs/methods/SF4_WORK_QUEUE.json)
