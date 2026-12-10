# PA-03B-2 reference resume and return replay

The reference runner now publishes immutable, content-addressed summaries
after each invocation. The interrupted-run fixture advanced from one to four
charged attempts, retained both summaries, and resumed without repeating
attempts. Recorded status uses the stored producer and frozen attempt
identities. It audits the eight initial receipts and four refinements in the
development ledger without starting a worker.

| Control | Result of replaying the saved returns |
| --- | --- |
| `uru-0.68-0.14-0` | At h, the positive ray's first near-seed return occurred at −1 signed A turn. Its fast closure residual was 7.79e-9, above the 1e-10 acceptance limit. It continued and accepted the return at −2 turns. At h/2 and h/4 it accepted the first return at −1 turn. The reverse h ray similarly rejected +1 and accepted +2. |
| `uru-0.98-0.24-0` | At h and h/2 the accepted returns had signed winding zero. At h/4 both rays localized a near-zero-turn crossing, then rejected it with fast residuals 3.12e-9 and 2.93e-9. Both subsequently reached their continuation step budget. |

All 14 saved events reproduced from their saved bracketing samples. The
four rejected candidates satisfied the 1e-8 augmented localization stopping
criterion, the physical-return distance criterion and the independent body
audit. Each failed the subsequent 1e-10 fast closure gate. The saved events
therefore distinguish a second coarse traversal in the first control from
a missed accepted return in the second. Both signed winding labels remain
unqualified under the existing policy.

## Reproduction

Run from the worktree with the archived development inputs and receipts in place.
The [replay script](../../../scripts/diagnose_parameter_atlas_references.py)
evaluates the saved brackets and localized candidates under their original
settings. It writes JSON to stdout.

```bash
PYTHONPATH=src python -B -m grashof_workspace.parameter_atlas.uuru_reference status --recorded
PYTHONPATH=src python -B scripts/diagnose_parameter_atlas_references.py
```

The replay export is `outputs/parameter_atlas/uuru-reference-diagnostics-v1/return-replay.json`.
The focused UURU and SF4 suite passed 57 tests. Ruff and the Markdown-link
check also passed.
Recorded status reproduced the completed qualifying-run summary byte for byte,
including from the portable snapshot without Git metadata or a lock file.
The 47 captured evidence files checked against the review manifest, including
all 12 receipts and their shared ledger, retained identical bytes. This step
spent zero continuation jobs and changed no solver criteria. Corpus expansion
remains gated.
