# PA-03B-2 reference qualification receipt

The bounded run ended with insufficient evidence to qualify signed axis-A winding
for either training control. Axis A is the beta increment of
`fixed_lambda_extrinsic_zyz_v2`. The evidence applies to witness-conditioned
numerical traces in the mechanism explorer. Source component identity remains
unresolved.

| Training control | Candidate winding at h, h/2, h/4 | Disposition |
| --- | --- | --- |
| `uru-0.68-0.14-0` | −2, −1, −1 | The positive ray passed the physical-return check at every resolution. The signed winding changed with resolution. |
| `uru-0.98-0.24-0` | 0, 0, unavailable | Both h/4 rays exhausted the allowed continuation steps after rejecting a localized return. |

Re-evaluating the two saved h/4 return candidates for the second control gave
fast closure residuals of 3.12e-9 and 2.93e-9, above
the configured 1e-10 tolerance. The independent body audits passed at
both candidates. All 6,866 accepted ray samples across the four refinements,
including the ray seeds, passed source position, orientation, and pointing
checks. The accepted samples and the rejected return candidates are retained in
their respective trace records.

The source reporting repair records independent seed admission and continuation
disposition separately. An empty trace has zero evaluated samples and an
explicit unevaluated outcome. A failed source sample prevents verification.

## Outputs and budget

- Run `420b407d0634d76069ce965b8d717082f5acc1b772df4c5ff9deb1c41063f776`
  is stored in `outputs/parameter_atlas/uuru-reference-v1/`. Its `summary.json`
  binds both retained base receipts and all four charged attempt receipts,
  along with code, config, seed, and source identity.
- The run reused both stored h traces and charged four shared jobs for
  h/2 and h/4. One worker used 44.32 s total wall time. The longest
  job took 25.08 s and peak sampled RSS was 157.3 MiB. The cumulative ledger
  has eight initial and four shared jobs.
- Corpus expansion remains gated. Both controls retain unqualified winding.

From this worktree, `status` audits the retained traces and checksummed receipts
without launching a worker.

```bash
PYTHONPATH=src python -B -m grashof_workspace.parameter_atlas.uuru_reference status
```

## Checks

- 83 focused Parameter Atlas, SF4, and Markdown-link unit tests passed,
  including fixtures for singular and rejected seeds, empty traces, partial
  traces, and failed source verification.
- Read-only status reproduced the reference summary byte for byte. Auditing
  the initial allocation reproduced the archived eight-case summary byte for
  byte after the shared ledger advanced.
- Ruff, Markdown links, and diff whitespace checks passed.
