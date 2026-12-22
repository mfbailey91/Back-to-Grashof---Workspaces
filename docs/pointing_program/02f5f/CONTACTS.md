# Exact one-sided contact controls

The 76 registered controls are a targeted optional experiment. This cohort is separate from the unseen challenge and registered-grid score. The producer reads the frozen physical registry and the new continuous boundary functions. It writes all coordinates before the analytical and existing reference readers open the cohort.

| Physical feature | Exact tips | Analytical | Original bounded independent result | Supplemental verification |
| --- | ---: | --- | --- | --- |
| Three outer radial contacts | 36 | 18 YES, 18 NO | 18 YES, 18 NO | — |
| Arm 06 corrected inner radius | 12 | 3 YES, 9 NO | 3 YES, 6 NO, 3 OPEN | Three strict signed-heading NO |
| Arm 06 mixed upper contact | 24 | 18 YES, 6 NO | 18 YES, 6 NO | — |
| Arm 02 and 10 zero-width shoulder band | 4 | 4 YES | 4 YES | — |
| **Total** | **76** | **43 YES, 33 NO** | **43 YES, 30 NO, 3 OPEN** | **43 YES and 33 NO in combined verified evidence** |

No decisive reference disagreed with an analytical grade. The three original OPENs are retained. They are all Arm 06 on the negative-X sheet just above the corrected wrist radius. The outward-ray veto has ceased, and a different mixed exclusion still removes each point. The separately reopened supplemental ray certificates prove those three NO outcomes.

The radial tests use exact off-axis rational coordinates in both signed sectors. For each contact, the two probes sit strictly on either side of the certified enclosure at denominator 10³, 10⁵ and 10⁷. The rational direction parameterization fixes the exact physical radius. For the mixed upper contact the radius stays exactly 1331/1000 and the angle varies from both sides of its contact. The verified height lies in

    510713968074714015 / 576460752303423488
    through
    1021427936149428089 / 1152921504606846976.

The four X/Z sign combinations distinguish a negative-X mixed failure from the corresponding positive-X physical control. Neither lower-dimensional equality nor a sampled mesh is inferred from the brackets.

The three symbolic outer formulas have (M^2=52/25,271/100,877/400), none a rational square. A rational Cartesian tip cannot lie exactly at those outer contacts because ((M-c)^2) is irrational for rational (c>0). The boxed formulas remain exact and the replay uses strict one-sided rational probes. Exact representable tests include (z=0) with the identically zero-width open shoulder-exclusion band on Arms 02 and 10, and logical rational endpoint tests that distinguish equality in one band from strict membership in another. All 15 dedicated F4 tests passed, including tampered proof and budget controls.

## Replay

Set `registry` to the frozen 5E `prepared/registry.json` and `out` to a fresh existing directory. Use the project Python environment from the isolated 5F checkout.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
python scripts/check_uru_02f5f_contacts.py freeze --registry "$registry" --roster "$out/roster.json"
python scripts/check_uru_02f5f_contacts.py replay --registry "$registry" --roster "$out/roster.json" \
  --out "$out/results" --workers 2 --disk-budget 12000
python scripts/check_uru_02f5f_contacts.py supplement --registry "$registry" --roster "$out/roster.json" \
  --prior "$out/results/receipts.json" --out "$out/independent-mixed-addendum.json"
python -m pytest -p no:cacheprovider -o addopts='' -q tests/test_uru_02f5f_point.py
```

The roster seal is `d1df95c6894dfdfaf1b6e8aa94c9ab11b6a6fd4891a2680dcf7136841bd1db79`. The primary summary seal is `2d514a9b8ad751d6095ae678cfb8c87eda88149620d8ac4459cfb7618fc41ca9`. The independently regenerated addendum reproduced its bytes and seal `09a218f19a8d775d3fbcd328d82d26f41b15e7f9c158a5f08ef8d71c41c2162e`.
