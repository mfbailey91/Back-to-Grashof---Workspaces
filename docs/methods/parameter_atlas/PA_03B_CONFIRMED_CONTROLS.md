# PA-03B confirmed UURU controls

The six fresh confirmations on `bce1a48` establish stable numerical signed
axis-A winding for two nominated returned traces. A is the beta increment
of the fixed-lambda ZYZ_WORLD source map.

| Control | Winding at h, h/2, h/4 | h/4 unwrapped A span |
| --- | --- | ---: |
| `uru-0.68-0.14-0` | −1, −1, −1 | 6.28 rad |
| `uru-0.98-0.24-0` | 0, 0, 0 | 4.61 rad |

Both rays returned physically in all six attempts. Source-output verification
passed on 5,694 stored samples. The six fresh charges and twelve historical
charges are separate and cumulative. The older
[qualification attempt](PA_03B_REFERENCE_QUALIFICATION_RECEIPT.md) and
[saved-return replay](PA_03B_REFERENCE_REPLAY_RECEIPT.md) retain their original
dispositions.

The frozen confirmation run is
`ea7b17e8d32c01b25216f8d8ea04cf98998f9868ffa06fe49ff9e927e7394cef`.
The worktree retains the complete checksummed receipts at
`outputs/parameter_atlas/pa-overnight-20261209/confirmation/`.
The review package also carries its read-only report and exact producer.
The later PA-04 preflight verified all 51 protected historical hashes, all
six individual producer observations, and portable recorded status.

For the spatial comparison figures, use both positive h/4 rays. The mechanism
panels have a shared metre scale, fixed cameras, and dashed virtual ground.
The animation selects actual saved accepted poses at the nearest normalized
trace phase. The pointing curves and moving markers use the corresponding
source-map samples. The source direction traces show sampled curves on the
unit sphere.

```bash
PYTHONPATH=src python -B scripts/render_pa04_confirmed_controls.py outputs/parameter_atlas/pa04-20261210/figures
```

The result is `mechanism_explorer_only`. Source component identity remains
`UNRESOLVED_SOURCE_COMPONENT` and `accepted_for_reconstruction=false`.
The broader corpus and source completeness remain open.
