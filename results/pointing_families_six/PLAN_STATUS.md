# PL-ABCDFG phase status

The attached PL-ABCDFG program supersedes the earlier A–D execution plan.
The packet named the V2 mockup at `43d6745`. The completed clean A–D
checkout at `37f2cca` contains that history and the later parity work.
The isolated six-family branch starts from this verified later snapshot.
See the [baseline](baseline.json) and [original Task 7 review](../pointing_families/REVIEW.md).

| Gate | Disposition | Evidence |
| --- | --- | --- |
| PL00 | Verified and recorded | `14b705d`, archive manifest, separate attachments, unchanged A regression, independent planning diagnostic |
| PL01 | Implemented | `14b705d`, ordered physical axes, tool frame and role-aware normalized descriptors |
| PL02–05 | Reused and regressed | A–D source and renderer baseline, plus archived six B–D traces and the existing scope matrix |
| PL05F/G | Implemented and tested | `f3ef6f8`, independently checked F and G analytical rules, degeneracies, physical inverses, ranks and Jacobians |
| PL06 | Implemented, with qualified numerical coverage | `8e66cc7`, three returned F/G leaf jobs, separate analytical G roll and direct-section comparison |
| PL07–08 | Integrated and tested | Six offline routes, F/G gallery and capture assets, focused checks and independent FK validation |
| PL09–10 | Reviewable implementation complete | [Review and limitations](REVIEW.md), [implementation index](../../docs/paper/interactive/pointing_lab/FAMILY_IMPLEMENTATION_INDEX.md) |

The planning checker is preserved byte-for-byte as
[reference source](CHECK_ANALYTICAL_CONTROLS.py.txt). Run it explicitly with
Python. Its diagnostic executes zero continuation jobs.

```sh
python results/pointing_families_six/CHECK_ANALYTICAL_CONTROLS.py.txt
```

The [new ledger](leaves/ledger.json) carries two previously spent attempts
each for B, C and D, and adds three first-attempt returns. The numerical
children support local control results. Their measured coverage stays
separate from the exact source-to-frozen-section relation. The retained
research standings remain L5 `parent_incomplete`, L6 `scaffold_only` and
the historical H13 and PA dispositions. Family E and off-axis RRS remain
separate future geometry studies.
